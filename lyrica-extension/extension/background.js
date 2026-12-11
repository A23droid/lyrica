/* Lyrica Playback Bridge background relay with multi-tab arbitration and recovery. */

const STALE_TAB_MS = 15_000;
const KEEPALIVE_INTERVAL_MS = 2_500;
const POST_TIMEOUT_MS = 2_000;
const YOUTUBE_URL_PATTERNS = [
  "https://www.youtube.com/*",
  "https://music.youtube.com/*"
];

const tabStates = new Map();
let ownerTabId = null;
let keepaliveTimer = null;
let lastPostAt = 0;
let lastPostOk = false;
let postSeq = 0;
let latestCompletedPostSeq = 0;

let activeConfig = LyricaConfig.resolveBackendConfig();
let bundledBackendUrl = null;

function isYouTubeUrl(rawUrl) {
  if (!rawUrl || typeof rawUrl !== "string") return false;
  try {
    const parsed = new URL(rawUrl);
    return (
      parsed.protocol === "https:" &&
      (parsed.hostname === "www.youtube.com" || parsed.hostname === "music.youtube.com")
    );
  } catch {
    return false;
  }
}

function extractVideoId(rawUrl) {
  if (!rawUrl || typeof rawUrl !== "string") return null;
  try {
    const parsed = new URL(rawUrl);
    const v = parsed.searchParams.get("v");
    if (v) return v;
    const match = parsed.pathname.match(/^\/(?:shorts|embed|live)\/([^/?#]+)/);
    return match ? match[1] : null;
  } catch {
    return null;
  }
}

async function readBundledBackendUrl() {
  try {
    const response = await fetch(browser.runtime.getURL("config.json"), {
      cache: "no-store"
    });
    if (!response.ok) return null;
    const data = await response.json();
    return data && typeof data.backendUrl === "string" ? data.backendUrl : null;
  } catch {
    return null;
  }
}

async function initConfig() {
  let storageUrl = null;
  const [bundled, stored] = await Promise.all([
    readBundledBackendUrl(),
    browser.storage.local.get("backendUrl").catch(() => ({}))
  ]);
  bundledBackendUrl = bundled;
  if (stored && typeof stored.backendUrl === "string") {
    storageUrl = stored.backendUrl;
  }
  activeConfig = LyricaConfig.resolveBackendConfig({
    storageUrl,
    bundledUrl: bundledBackendUrl
  });
  return activeConfig;
}

const configReady = initConfig();

if (browser.storage && browser.storage.onChanged) {
  browser.storage.onChanged.addListener((changes, areaName) => {
    if (areaName !== "local" || !changes.backendUrl) {
      return;
    }
    activeConfig = LyricaConfig.resolveBackendConfig({
      storageUrl: changes.backendUrl.newValue,
      bundledUrl: bundledBackendUrl
    });
  });
}

function isPlaying(state) {
  return Boolean(
    state &&
    !state.paused &&
    !state.ended &&
    state.readyState > 0
  );
}

function isAudiblePlaying(state) {
  return isPlaying(state) && !state.muted && !state.adPlaying;
}

function isMusicOrigin(state) {
  return state && state.hostname === "music.youtube.com";
}

function scoreTab(tabId, entry) {
  const { payload, tabActive, tabAudible, updatedAt } = entry;
  let score = 0;

  if (isAudiblePlaying(payload)) score += 10_000;
  else if (isPlaying(payload)) score += 5_000;
  else if (payload && payload.mediaTitle && !payload.ended) score += 1_000;

  if (tabAudible === true) score += 2_000;
  if (isMusicOrigin(payload)) score += 500;
  if (tabId === ownerTabId) score += 300;
  if (tabActive) score += 100;
  if (payload && payload.adPlaying) score -= 4_000;

  // Tie-break gently toward fresher updates.
  score += Math.max(0, 10 - Math.floor((Date.now() - updatedAt) / 1000));
  return score;
}

function pruneStaleTabs(now) {
  for (const [tabId, entry] of tabStates.entries()) {
    if (now - entry.updatedAt > STALE_TAB_MS) {
      tabStates.delete(tabId);
      if (ownerTabId === tabId) {
        ownerTabId = null;
      }
    }
  }
  if (tabStates.size === 0) {
    stopKeepalive();
  }
}

function selectOwnerTab() {
  const now = Date.now();
  pruneStaleTabs(now);

  let bestTabId = null;
  let bestScore = -Infinity;

  for (const [tabId, entry] of tabStates.entries()) {
    const score = scoreTab(tabId, entry);
    if (score > bestScore) {
      bestScore = score;
      bestTabId = tabId;
    }
  }

  ownerTabId = bestTabId;
  return ownerTabId;
}

async function postPlayback(payload) {
  await configReady;
  const mySeq = ++postSeq;
  const controller = typeof AbortController === "function" ? new AbortController() : null;
  const timer =
    controller && typeof setTimeout === "function"
      ? setTimeout(() => controller.abort(), POST_TIMEOUT_MS)
      : null;

  try {
    const fetchOptions = {
      method: "POST",
      headers: {
        "Content-Type": "text/plain;charset=UTF-8"
      },
      body: JSON.stringify(payload),
      cache: "no-store"
    };
    if (controller) {
      fetchOptions.signal = controller.signal;
    }

    const response = await fetch(activeConfig.playbackEndpoint, fetchOptions);
    if (mySeq >= latestCompletedPostSeq) {
      latestCompletedPostSeq = mySeq;
      lastPostAt = Date.now();
      lastPostOk = Boolean(response && response.ok);
    }
    if (!response.ok) {
      return {
        ok: false,
        status: response.status
      };
    }
    return { ok: true };
  } catch (error) {
    if (mySeq >= latestCompletedPostSeq) {
      latestCompletedPostSeq = mySeq;
      lastPostAt = Date.now();
      lastPostOk = false;
    }
    return {
      ok: false,
      error: String(error)
    };
  } finally {
    if (timer !== null && typeof clearTimeout === "function") {
      clearTimeout(timer);
    }
  }
}

function buildForwardedPayload(tabId, entry) {
  return {
    ...entry.payload,
    tabId,
    tabActive: entry.tabActive,
    tabUrl: entry.senderUrl,
    receivedAt: Date.now()
  };
}

function recordAndForwardTabState(tabId, tabMeta, senderUrl, payload) {
  const payloadUrl = payload.pageUrl || senderUrl || "";
  const pageVideoId = extractVideoId(payloadUrl);
  const payloadVideoId = payload.videoId || null;

  if (pageVideoId && payloadVideoId && pageVideoId !== payloadVideoId) {
    return Promise.resolve({
      ok: true,
      ignored: "stale_navigation_snapshot"
    });
  }

  const entry = {
    payload,
    tabActive: Boolean(tabMeta && tabMeta.active === true),
    tabAudible: tabMeta ? tabMeta.audible : undefined,
    senderUrl: payloadUrl,
    updatedAt: Date.now()
  };
  tabStates.set(tabId, entry);
  ensureKeepalive();

  const selectedTabId = selectOwnerTab();
  if (selectedTabId !== tabId) {
    return Promise.resolve({
      ok: true,
      ignored: "non_owner_tab"
    });
  }

  return postPlayback(buildForwardedPayload(tabId, entry));
}

async function pingOrInjectTab(tab) {
  if (!tab || typeof tab.id !== "number" || tab.discarded || !isYouTubeUrl(tab.url)) {
    return;
  }
  if (!browser.tabs || typeof browser.tabs.sendMessage !== "function") {
    return;
  }

  try {
    const response = await browser.tabs.sendMessage(tab.id, {
      type: "LYRICA_REQUEST_STATE"
    });
    if (response && response.ok && response.state) {
      await recordAndForwardTabState(
        tab.id,
        tab,
        response.state.pageUrl || tab.url,
        response.state
      );
      return;
    }
  } catch {
    // Content script not injected or context lost; attempt safe re-injection below.
  }

  if (typeof browser.tabs.executeScript === "function") {
    try {
      await browser.tabs.executeScript(tab.id, { file: "content.js" });
    } catch {
      // Tab may have navigated or closed before injection completed.
    }
  }
}

async function syncExistingYouTubeTabs() {
  if (!browser.tabs || typeof browser.tabs.query !== "function") {
    return;
  }
  try {
    const tabs = await browser.tabs.query({ url: YOUTUBE_URL_PATTERNS });
    for (const tab of tabs) {
      await pingOrInjectTab(tab);
    }
  } catch {
    // Ignore if tabs API is unavailable during teardown.
  }
}

async function handleTabRemovedOrLeftYouTube(tabId) {
  const wasOwner = ownerTabId === tabId;
  tabStates.delete(tabId);

  if (tabStates.size === 0) {
    stopKeepalive();
  }

  if (!wasOwner) {
    return;
  }

  ownerTabId = null;
  const nextOwner = selectOwnerTab();
  if (nextOwner !== null) {
    const entry = tabStates.get(nextOwner);
    if (entry) {
      await postPlayback(buildForwardedPayload(nextOwner, entry));
      return;
    }
  }

  await postPlayback({
    currentTime: 0,
    paused: true,
    ended: true,
    tabClosed: true,
    pageUrl: "",
    receivedAt: Date.now()
  });
}

async function keepaliveTick() {
  if (tabStates.size === 0) {
    stopKeepalive();
    return;
  }

  const now = Date.now();
  const entries = Array.from(tabStates.entries());

  for (const [tabId, entry] of entries) {
    const needsRefresh =
      now - entry.updatedAt >= KEEPALIVE_INTERVAL_MS ||
      (tabId === ownerTabId && !lastPostOk && now - lastPostAt >= 1_500);

    if (!needsRefresh) {
      continue;
    }

    if (browser.tabs && typeof browser.tabs.sendMessage === "function") {
      try {
        const response = await browser.tabs.sendMessage(tabId, {
          type: "LYRICA_REQUEST_STATE"
        });
        if (response && response.ok && response.state) {
          let tabInfo = { active: entry.tabActive, audible: entry.tabAudible };
          if (typeof browser.tabs.get === "function") {
            try {
              const liveTab = await browser.tabs.get(tabId);
              tabInfo = liveTab;
            } catch {
              await handleTabRemovedOrLeftYouTube(tabId);
              continue;
            }
          }
          await recordAndForwardTabState(
            tabId,
            tabInfo,
            response.state.pageUrl || entry.senderUrl,
            response.state
          );
          continue;
        }
      } catch {
        if (typeof browser.tabs.get === "function") {
          try {
            const liveTab = await browser.tabs.get(tabId);
            if (!liveTab || !isYouTubeUrl(liveTab.url)) {
              await handleTabRemovedOrLeftYouTube(tabId);
            } else if (!liveTab.discarded && typeof browser.tabs.executeScript === "function") {
              await browser.tabs.executeScript(tabId, { file: "content.js" }).catch(() => {});
            }
          } catch {
            await handleTabRemovedOrLeftYouTube(tabId);
          }
        }
      }
    }
  }

  selectOwnerTab();
}

function ensureKeepalive() {
  if (keepaliveTimer !== null || typeof setInterval !== "function") {
    return;
  }
  keepaliveTimer = setInterval(() => {
    keepaliveTick().catch(() => {});
  }, KEEPALIVE_INTERVAL_MS);
}

function stopKeepalive() {
  if (keepaliveTimer !== null && typeof clearInterval === "function") {
    clearInterval(keepaliveTimer);
    keepaliveTimer = null;
  }
}

browser.runtime.onMessage.addListener((message, sender) => {
  if (!message) {
    return undefined;
  }

  if (message.type === "LYRICA_GET_CONFIG" && !sender.tab) {
    return configReady.then(() => ({ ok: true, ...activeConfig }));
  }

  if (message.type !== "LYRICA_PLAYBACK") {
    return undefined;
  }

  const payload = message.payload || {};
  const tabId = sender.tab ? sender.tab.id : null;

  if (tabId === null) {
    return Promise.resolve({ ok: false, error: "missing_tab" });
  }

  const senderUrl = sender.url || (sender.tab && sender.tab.url) || "";
  return recordAndForwardTabState(tabId, sender.tab, senderUrl, payload);
});

browser.tabs.onRemoved.addListener(tabId => {
  handleTabRemovedOrLeftYouTube(tabId).catch(() => {});
});

if (browser.tabs && browser.tabs.onActivated) {
  browser.tabs.onActivated.addListener(({ tabId }) => {
    for (const [id, entry] of tabStates.entries()) {
      entry.tabActive = id === tabId;
    }
    if (typeof browser.tabs.get === "function") {
      browser.tabs.get(tabId).then(pingOrInjectTab).catch(() => {});
    }
  });
}

if (browser.tabs && browser.tabs.onUpdated) {
  browser.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
    if (changeInfo.url && !isYouTubeUrl(changeInfo.url)) {
      if (tabStates.has(tabId)) {
        handleTabRemovedOrLeftYouTube(tabId).catch(() => {});
      }
      return;
    }

    if (tabStates.has(tabId) && typeof changeInfo.audible === "boolean") {
      const entry = tabStates.get(tabId);
      if (entry) {
        entry.tabAudible = changeInfo.audible;
        const selected = selectOwnerTab();
        if (selected === tabId) {
          postPlayback(buildForwardedPayload(tabId, entry)).catch(() => {});
        }
      }
    }

    if (
      (changeInfo.status === "complete" || changeInfo.url) &&
      tab &&
      isYouTubeUrl(tab.url)
    ) {
      pingOrInjectTab(tab).catch(() => {});
    }
  });
}

if (browser.runtime && browser.runtime.onInstalled) {
  browser.runtime.onInstalled.addListener(() => {
    configReady.then(syncExistingYouTubeTabs).catch(() => {});
  });
}

if (browser.runtime && browser.runtime.onStartup) {
  browser.runtime.onStartup.addListener(() => {
    configReady.then(syncExistingYouTubeTabs).catch(() => {});
  });
}

configReady.then(syncExistingYouTubeTabs).catch(() => {});
