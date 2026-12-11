/* Lyrica playback bridge: capture YouTube / YouTube Music metadata and position. */
(() => {
  "use strict";

  if (typeof window.__lyricaBridgeCleanup === "function") {
    try {
      window.__lyricaBridgeCleanup();
    } catch {}
  }

  const PLAYING_POLL_MS = 150;
  const PAUSED_POLL_MS = 1000;
  const SEND_MIN_INTERVAL_MS = 100;
  const PLAYING_HEARTBEAT_MS = 400;
  const PAUSED_HEARTBEAT_MS = 2000;
  const MUTATION_DEBOUNCE_MS = 80;
  const MID_NAV_MAX_WAIT_MS = 1500;

  let video = null;
  const attachedVideos = new WeakSet();
  let lastSentAt = 0;
  let lastSignature = "";
  let observer = null;
  let mutationTimer = null;
  let pollTimer = null;
  let destroyed = false;
  let midNavKey = "";
  let midNavSince = 0;
  const navTimers = new Set();

  function isExtensionContextValid() {
    try {
      return Boolean(
        typeof browser !== "undefined" &&
        browser &&
        browser.runtime &&
        browser.runtime.id &&
        typeof browser.runtime.sendMessage === "function"
      );
    } catch {
      return false;
    }
  }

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

  function extractVideoIdFromUrl(rawUrl) {
    if (!rawUrl) return null;
    try {
      const parsed = new URL(rawUrl, location.origin);
      const v = parsed.searchParams.get("v");
      if (v) return v;

      const match = parsed.pathname.match(/^\/(?:shorts|embed|live)\/([^/?#]+)/);
      return match ? match[1] : null;
    } catch {
      return null;
    }
  }

  function resolveVideoId() {
    const urlVideoId = extractVideoIdFromUrl(location.href);

    // On YouTube Music home/library/explore mini-player, location.href has no ?v=,
    // but the player's title link and flexy player element still carry the active video ID.
    const titleLink = document.querySelector("a.ytp-title-link");
    const linkVideoId = extractVideoIdFromUrl(
      titleLink ? titleLink.getAttribute("href") : ""
    );

    const flexy = document.querySelector("ytd-watch-flexy[video-id]");
    const flexyVideoId = flexy ? flexy.getAttribute("video-id") : null;

    const canonical = document.querySelector('link[rel="canonical"]');
    const canonicalVideoId = extractVideoIdFromUrl(
      canonical ? canonical.getAttribute("href") : ""
    );

    let isMidNavigation = false;
    if (urlVideoId && linkVideoId && urlVideoId !== linkVideoId) {
      const key = `${urlVideoId}|${linkVideoId}`;
      const now = Date.now();
      if (midNavKey !== key) {
        midNavKey = key;
        midNavSince = now;
      }
      // Never wedge indefinitely if a hidden/stale ytp-title-link disagrees with URL.
      isMidNavigation = now - midNavSince < MID_NAV_MAX_WAIT_MS;
    } else {
      midNavKey = "";
      midNavSince = 0;
    }

    return {
      videoId: urlVideoId || linkVideoId || flexyVideoId || canonicalVideoId || null,
      isMidNavigation
    };
  }

  function cleanMediaTitle(rawTitle) {
    return String(rawTitle || "")
      .replace(/\s*[|–—-]\s*(?:YouTube Music|YouTube)\s*$/i, "")
      .trim();
  }

  function isGenericTitle(title) {
    const lower = String(title || "").trim().toLowerCase();
    return (
      !lower ||
      lower === "youtube" ||
      lower === "youtube music" ||
      lower === "home"
    );
  }

  function readArtists() {
    const ytMusicLinks = Array.from(
      document.querySelectorAll("ytmusic-player-bar .byline a")
    );

    const artistLinks = ytMusicLinks
      .filter((element) => {
        const href = element.getAttribute("href") || "";
        return /^\/?(?:channel\/|browse\/UC|@)/.test(href);
      })
      .map((element) => (element.textContent || "").trim())
      .filter(Boolean);

    if (artistLinks.length > 0) {
      return [...new Set(artistLinks)];
    }

    // Fallback: first segment of YouTube Music byline before "•", excluding stats/years.
    const bylineEl = document.querySelector("ytmusic-player-bar .byline");
    if (bylineEl && bylineEl.textContent) {
      const firstSegment = bylineEl.textContent.split("•")[0].trim();
      if (
        firstSegment &&
        !/^\d{4}$/.test(firstSegment) &&
        !/\b(?:views?|likes?)\b/i.test(firstSegment)
      ) {
        return [firstSegment];
      }
    }

    // Fallback for www.youtube.com watch pages: channel / uploader name.
    const ytChannel = firstText([
      "ytd-watch-metadata #owner ytd-channel-name a",
      "#upload-info ytd-channel-name a",
      "ytd-video-owner-renderer ytd-channel-name a"
    ]);
    if (ytChannel) {
      return [ytChannel];
    }

    const msArtist = navigator.mediaSession && navigator.mediaSession.metadata
      ? String(navigator.mediaSession.metadata.artist || "").trim()
      : "";
    return msArtist ? [msArtist] : [];
  }

  function readAlbum() {
    const albumLink = document.querySelector(
      'ytmusic-player-bar .byline a[href*="browse/MPRE"]'
    );
    if (albumLink && albumLink.textContent) {
      const text = albumLink.textContent.trim();
      if (text) return text;
    }

    const msAlbum = navigator.mediaSession && navigator.mediaSession.metadata
      ? String(navigator.mediaSession.metadata.album || "").trim()
      : "";
    return msAlbum || null;
  }

  function isAdPlaying() {
    return Boolean(
      document.querySelector(
        ".html5-video-player.ad-showing, .html5-video-player.ad-interrupting"
      )
    );
  }

  function findVideo() {
    if (video && !video.isConnected) {
      video = null;
      lastSignature = "";
    }

    const candidate =
      document.querySelector("#movie_player video.html5-main-video") ||
      document.querySelector("ytmusic-player video.html5-main-video") ||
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

    const { videoId, isMidNavigation } = resolveVideoId();
    if (isMidNavigation) {
      // Wait briefly for player bar DOM and URL to converge during SPA transitions.
      return null;
    }

    const musicTitle = firstText([
      "ytmusic-player-bar .title",
      "ytmusic-player-bar .content-info-wrapper .title",
      "ytmusic-player-bar yt-formatted-string.title"
    ]);

    const youtubeTitle = firstText([
      "ytd-watch-metadata h1 yt-formatted-string",
      "ytd-watch-metadata h1",
      "h1.ytd-video-primary-info-renderer",
      "h1 yt-formatted-string"
    ]);

    const msTitle = navigator.mediaSession && navigator.mediaSession.metadata
      ? String(navigator.mediaSession.metadata.title || "").trim()
      : "";

    let mediaTitle = cleanMediaTitle(
      musicTitle || youtubeTitle || msTitle || document.title
    );
    if (isGenericTitle(mediaTitle)) {
      mediaTitle = "";
    }

    return {
      source: "lyrica-webextension",
      hostname: location.hostname,
      pageUrl: location.href,
      pageTitle: document.title,
      videoId,
      mediaTitle,
      mediaArtist: readArtists(),
      mediaAlbum: readAlbum(),
      currentTime,
      duration: Number.isFinite(duration) && duration > 0 ? duration : null,
      paused: Boolean(element.paused),
      ended: Boolean(element.ended),
      muted: Boolean(element.muted) || Number(element.volume) === 0,
      volume: Number.isFinite(Number(element.volume)) ? Number(element.volume) : 1,
      adPlaying: isAdPlaying(),
      playbackRate: Number(element.playbackRate) || 1,
      readyState: element.readyState,
      capturedAt: Date.now()
    };
  }

  function sendState(force = false) {
    if (destroyed) return;
    if (!isExtensionContextValid()) {
      cleanup();
      return;
    }

    const now = Date.now();
    if (!force && now - lastSentAt < SEND_MIN_INTERVAL_MS) return;

    const state = readState();
    if (!state) return;

    // Avoid sending empty initial shell before any track is loaded.
    if (!state.videoId && !state.mediaTitle && state.readyState === 0) {
      return;
    }

    // Coarse time bucket only used to suppress redundant heartbeats;
    // actual payload always carries exact currentTime.
    const timeBucket = state.paused
      ? Math.round(state.currentTime * 10)
      : Math.floor(state.currentTime * 4);

    const signature = [
      state.videoId,
      state.mediaTitle,
      state.mediaArtist.join(","),
      state.paused,
      state.ended,
      state.muted,
      state.adPlaying,
      timeBucket,
      state.duration,
      state.playbackRate
    ].join("|");

    const heartbeatMs = state.paused ? PAUSED_HEARTBEAT_MS : PLAYING_HEARTBEAT_MS;

    if (
      !force &&
      signature === lastSignature &&
      now - lastSentAt < heartbeatMs
    ) {
      return;
    }

    const prevSignature = lastSignature;
    lastSignature = signature;
    lastSentAt = now;

    try {
      Promise.resolve(
        browser.runtime.sendMessage({
          type: "LYRICA_PLAYBACK",
          payload: state
        })
      ).then((response) => {
        if (!response || response.ok !== true || response.ignored) {
          if (lastSignature === signature) {
            lastSignature = prevSignature === signature ? "" : prevSignature;
          }
        }
      }).catch(() => {
        if (!isExtensionContextValid()) {
          cleanup();
          return;
        }
        if (lastSignature === signature) {
          lastSignature = "";
        }
      });
    } catch {
      if (!isExtensionContextValid()) {
        cleanup();
      } else {
        lastSignature = "";
      }
    }
  }

  function scheduleMutationCheck() {
    if (destroyed || mutationTimer !== null) return;
    mutationTimer = window.setTimeout(() => {
      mutationTimer = null;
      findVideo();
      sendState(false);
    }, MUTATION_DEBOUNCE_MS);
  }

  function attachVideoEvents(element) {
    if (!element || attachedVideos.has(element)) return;
    attachedVideos.add(element);

    [
      "loadedmetadata", "loadeddata", "play", "playing", "pause",
      "seeking", "seeked", "ratechange", "durationchange",
      "volumechange", "ended", "emptied"
    ].forEach((eventName) => {
      element.addEventListener(
        eventName,
        () => sendState(true),
        { passive: true }
      );
    });

    element.addEventListener(
      "timeupdate",
      () => sendState(false),
      { passive: true }
    );
  }

  function handleNavigation() {
    if (destroyed) return;
    lastSignature = "";
    midNavKey = "";
    midNavSince = 0;
    findVideo();
    sendState(true);
    for (const delay of [250, 800]) {
      const id = window.setTimeout(() => {
        navTimers.delete(id);
        sendState(true);
      }, delay);
      navTimers.add(id);
    }
  }

  function scheduleNextPoll() {
    if (destroyed) return;
    const isPlaying = Boolean(video && video.isConnected && !video.paused && !video.ended);
    const delay = isPlaying ? PLAYING_POLL_MS : PAUSED_POLL_MS;
    pollTimer = window.setTimeout(() => {
      pollTimer = null;
      if (destroyed) return;
      findVideo();
      sendState(false);
      scheduleNextPoll();
    }, delay);
  }

  function handleRuntimeMessage(message) {
    if (destroyed || !message) return undefined;
    if (message.type === "LYRICA_REQUEST_STATE") {
      findVideo();
      const state = readState();
      return Promise.resolve({ ok: true, state });
    }
    return undefined;
  }

  function cleanup() {
    if (destroyed) return;
    destroyed = true;
    if (observer) {
      observer.disconnect();
      observer = null;
    }
    if (mutationTimer !== null) {
      window.clearTimeout(mutationTimer);
      mutationTimer = null;
    }
    if (pollTimer !== null) {
      window.clearTimeout(pollTimer);
      pollTimer = null;
    }
    for (const id of navTimers) {
      window.clearTimeout(id);
    }
    navTimers.clear();
    window.removeEventListener("yt-navigate-finish", handleNavigation);
    window.removeEventListener("popstate", handleNavigation);
    window.removeEventListener("hashchange", handleNavigation);
    window.removeEventListener("beforeunload", cleanup);
    try {
      if (browser && browser.runtime && browser.runtime.onMessage) {
        browser.runtime.onMessage.removeListener(handleRuntimeMessage);
      }
    } catch {}
    if (window.__lyricaBridgeCleanup === cleanup) {
      delete window.__lyricaBridgeCleanup;
    }
  }

  window.__lyricaBridgeCleanup = cleanup;

  observer = new MutationObserver(scheduleMutationCheck);
  observer.observe(document.documentElement, {
    childList: true,
    subtree: true
  });

  window.addEventListener("yt-navigate-finish", handleNavigation, { passive: true });
  window.addEventListener("popstate", handleNavigation, { passive: true });
  window.addEventListener("hashchange", handleNavigation, { passive: true });
  window.addEventListener("beforeunload", cleanup);

  if (isExtensionContextValid() && browser.runtime.onMessage) {
    browser.runtime.onMessage.addListener(handleRuntimeMessage);
  }

  findVideo();
  sendState(true);
  scheduleNextPoll();
})();
