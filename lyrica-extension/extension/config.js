/* Shared loopback backend URL normalization and config resolution for Lyrica extension. */
(function initLyricaConfig(root) {
  "use strict";

  const DEFAULT_PORT = 8765;
  const DEFAULT_BACKEND_URL = "http://127.0.0.1:8765";
  const ALLOWED_HOSTS = new Set(["127.0.0.1", "localhost"]);

  function normalizeBackendUrl(rawUrl) {
    if (typeof rawUrl !== "string") {
      return null;
    }
    const trimmed = rawUrl.trim();
    if (!trimmed) {
      return null;
    }

    let parsed;
    try {
      parsed = new URL(trimmed);
    } catch {
      return null;
    }

    if (parsed.protocol !== "http:") {
      return null;
    }
    if (parsed.username || parsed.password || parsed.search || parsed.hash) {
      return null;
    }
    if (parsed.pathname !== "" && parsed.pathname !== "/") {
      return null;
    }

    const host = (parsed.hostname || "").toLowerCase();
    if (!ALLOWED_HOSTS.has(host)) {
      return null;
    }

    let port = DEFAULT_PORT;
    if (parsed.port !== "") {
      if (!/^\d+$/.test(parsed.port)) {
        return null;
      }
      port = Number(parsed.port);
      if (!Number.isInteger(port) || port < 1 || port > 65535) {
        return null;
      }
    }

    return `http://${host}:${port}`;
  }

  function resolveBackendConfig({ storageUrl = null, bundledUrl = null } = {}) {
    const normalizedStorage = normalizeBackendUrl(storageUrl);
    if (normalizedStorage) {
      return buildEndpoints(normalizedStorage, "storage");
    }

    const normalizedBundled = normalizeBackendUrl(bundledUrl);
    if (normalizedBundled) {
      return buildEndpoints(normalizedBundled, "config.json");
    }

    return buildEndpoints(DEFAULT_BACKEND_URL, "default");
  }

  function buildEndpoints(backendUrl, source) {
    return {
      backendUrl,
      source,
      playbackEndpoint: `${backendUrl}/playback`,
      healthEndpoint: `${backendUrl}/health`
    };
  }

  const api = {
    DEFAULT_PORT,
    DEFAULT_BACKEND_URL,
    ALLOWED_HOSTS: Array.from(ALLOWED_HOSTS),
    normalizeBackendUrl,
    resolveBackendConfig
  };

  root.LyricaConfig = api;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : self);
