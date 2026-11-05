
/* Lyrica Playback Bridge background relay. */

const ENDPOINT = "http://127.0.0.1:8765/playback";

let playingTabId = null;

browser.runtime.onMessage.addListener((message, sender) => {
  if (!message || message.type !== "LYRICA_PLAYBACK") {
    return undefined;
  }

  const payload = message.payload || {};
  const tabId = sender.tab ? sender.tab.id : null;

  if (tabId === null) {
    return Promise.resolve({ ok: false, error: "missing_tab" });
  }

  const senderUrl = sender.url || "";

  // Reject inconsistent snapshots during YouTube Music navigation.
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

  // Paused or ended tabs must never replace an actively playing song.
  if (payload.paused || payload.ended) {
    if (playingTabId !== tabId) {
      return Promise.resolve({
        ok: true,
        ignored: "paused_non_owner"
      });
    }

    playingTabId = null;

    return fetch(ENDPOINT, {
      method: "POST",
      headers: {
        "Content-Type": "text/plain;charset=UTF-8"
      },
      body: JSON.stringify({
        ...payload,
        tabId,
        tabUrl: senderUrl,
        paused: true,
        ended: Boolean(payload.ended),
        receivedAt: Date.now()
      }),
      cache: "no-store"
    })
      .then(() => ({ ok: true }))
      .catch(error => ({
        ok: false,
        error: String(error)
      }));
  }

  // Allow background YouTube Music playback.
  playingTabId = tabId;

  const forwardedPayload = {
    ...payload,
    tabId,
    tabActive: sender.tab.active === true,
    tabUrl: senderUrl,
    receivedAt: Date.now()
  };

  return fetch(ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "text/plain;charset=UTF-8"
    },
    body: JSON.stringify(forwardedPayload),
    cache: "no-store"
  })
    .then(() => ({ ok: true }))
    .catch(error => ({
      ok: false,
      error: String(error)
    }));
});

browser.tabs.onRemoved.addListener(tabId => {
  if (playingTabId === tabId) {
    playingTabId = null;
  }
});
