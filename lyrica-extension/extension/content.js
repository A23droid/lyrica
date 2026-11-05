/* Lyrica playback bridge: capture YouTube / YouTube Music metadata and position. */
(() => {
  "use strict";

  const SEND_INTERVAL_MS = 100;
  const HEARTBEAT_MS = 500;
  let video = null;
  let lastSentAt = 0;
  let lastSignature = "";
  let observer = null;

  function firstText(selectors) {
    for (const selector of selectors) {
      const element = document.querySelector(selector);
      const value = element && element.textContent
        ? element.textContent.trim()
        : "";
      if (value) return value;
    }
    return "";
  }

  

function readArtists() {
  const links = Array.from(
    document.querySelectorAll("ytmusic-player-bar .byline a")
  );

  const artists = links
    .filter((element) => {
      const href = element.getAttribute("href") || "";
      return /^\/?channel\//.test(href);
    })
    .map((element) => element.textContent.trim())
    .filter(Boolean);

  return [...new Set(artists)];
}

  function findVideo() {
    const candidate =
      document.querySelector("video.html5-main-video") ||
      document.querySelector("video");

    if (candidate && candidate !== video) {
      video = candidate;
      lastSignature = "";
      attachVideoEvents(video);
    }

    return video;
  }

  function readState() {
    const element = findVideo();
    if (!element) return null;

    const currentTime = Number(element.currentTime);
    const duration = Number(element.duration);
    if (!Number.isFinite(currentTime)) return null;

    const musicTitle = firstText([
      "ytmusic-player-bar .title",
      "ytmusic-player-bar .content-info-wrapper .title",
      "ytmusic-player-bar yt-formatted-string.title"
    ]);

    const youtubeTitle = firstText([
      "h1.ytd-video-primary-info-renderer",
      "ytd-watch-metadata h1",
      "h1 yt-formatted-string"
    ]);

    let mediaTitle = musicTitle || youtubeTitle || document.title;
    mediaTitle = mediaTitle
      // Remove browser branding appended by document.title / player metadata.
      .replace(/\s*[|–—-]\s*(?:YouTube Music|YouTube)\s*$/i, "")
      .trim();

    return {
      source: "lyrica-webextension",
      hostname: location.hostname,
      pageUrl: location.href,
      pageTitle: document.title,
      videoId: new URL(location.href).searchParams.get("v") || null,
      mediaTitle,
      mediaArtist: readArtists(),
      currentTime,
      duration: Number.isFinite(duration) ? duration : null,
      paused: Boolean(element.paused),
      ended: Boolean(element.ended),
      playbackRate: Number(element.playbackRate) || 1,
      readyState: element.readyState,
      capturedAt: Date.now()
    };
  }

  function sendState(force = false) {
    const now = Date.now();
    if (!force && now - lastSentAt < SEND_INTERVAL_MS) return;

    const state = readState();
    if (!state) return;

    const signature = [
      state.videoId,
      state.pageUrl,
      state.mediaTitle,
      state.mediaArtist.join(","),
      state.paused,
      state.ended,
      Math.floor(state.currentTime * 2),
      state.duration,
      state.playbackRate
    ].join("|");

    if (
      !force &&
      signature === lastSignature &&
      now - lastSentAt < HEARTBEAT_MS
    ) {
      return;
    }

    lastSignature = signature;
    lastSentAt = now;

    browser.runtime.sendMessage({
      type: "LYRICA_PLAYBACK",
      payload: state
    }).catch(() => {});
  }

  function attachVideoEvents(element) {
    [
      "loadedmetadata", "play", "playing", "pause", "seeking",
      "seeked", "ratechange", "durationchange", "timeupdate", "ended"
    ].forEach((eventName) => {
      element.addEventListener(
        eventName,
        () => sendState(true),
        { passive: true }
      );
    });
  }

  observer = new MutationObserver(() => {
    findVideo();
    sendState(true);
  });
  observer.observe(document.documentElement, {
    childList: true,
    subtree: true
  });

  findVideo();
  window.setInterval(() => {
    findVideo();
    sendState(false);
  }, 100);

  window.addEventListener("beforeunload", () => {
    if (observer) observer.disconnect();
  });
})();
