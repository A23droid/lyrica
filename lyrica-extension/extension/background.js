/* Lyrica Playback Bridge background relay with multi-tab arbitration. */

const STALE_TAB_MS = 10_000;

const tabStates = new Map();
let ownerTabId = null;

let activeConfig = LyricaConfig.resolveBackendConfig();
let bundledBackendUrl = null;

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
  try {
    const response = await fetch(activeConfig.playbackEndpoint, {
      method: "POST",
      headers: {
        "Content-Type": "text/plain;charset=UTF-8"
      },
      body: JSON.stringify(payload),
      cache: "no-store"
    });
    if (!response.ok) {
      return {
        ok: false,
        status: response.status
      };
    }
    return { ok: true };
  } catch (error) {
    return {
      ok: false,
      error: String(error)
    };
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

  const senderUrl = sender.url || "";

  // Reject inconsistent snapshots during YouTube Music watch-page navigation.
  try {
    const senderVideoId = new URL(senderUrl).searchParams.get("v");
    const payloadVideoId = payload.videoId || null;

    if (
      senderVideoId &&
      payloadVideoId &&
      senderVideoId !== payloadVideoId
    ) {
      return Promise.resolve({
        ok: true,
        ignored: "stale_navigation_snapshot"
      });
    }
  } catch {
    return Promise.resolve({
      ok: false,
      error: "invalid_sender_url"
    });
  }

  tabStates.set(tabId, {
    payload,
    tabActive: Boolean(sender.tab && sender.tab.active === true),
    tabAudible: sender.tab ? sender.tab.audible : undefined,
    senderUrl,
    updatedAt: Date.now()
  });

  const selectedTabId = selectOwnerTab();
  if (selectedTabId !== tabId) {
    return Promise.resolve({
      ok: true,
      ignored: "non_owner_tab"
    });
  }

  const forwardedPayload = {
    ...payload,
    tabId,
    tabActive: Boolean(sender.tab && sender.tab.active === true),
    tabUrl: senderUrl,
    receivedAt: Date.now()
  };

  return postPlayback(forwardedPayload);
});

browser.tabs.onRemoved.addListener(tabId => {
  const wasOwner = ownerTabId === tabId;
  tabStates.delete(tabId);

  if (!wasOwner) {
    return;
  }

  ownerTabId = null;
  const nextOwner = selectOwnerTab();
  if (nextOwner !== null) {
    const entry = tabStates.get(nextOwner);
    if (entry) {
      postPlayback({
        ...entry.payload,
        tabId: nextOwner,
        tabActive: entry.tabActive,
        tabUrl: entry.senderUrl,
        receivedAt: Date.now()
      });
      return;
    }
  }

  postPlayback({
    currentTime: 0,
    paused: true,
    ended: true,
    tabClosed: true,
    pageUrl: "",
    receivedAt: Date.now()
  });
});
