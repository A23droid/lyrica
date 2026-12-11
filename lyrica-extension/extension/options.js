/* Options UI for Lyrica Playback Bridge. */
(() => {
  "use strict";

  const input = document.getElementById("backend-url");
  const form = document.getElementById("settings-form");
  const testBtn = document.getElementById("test-btn");
  const resetBtn = document.getElementById("reset-btn");
  const statusEl = document.getElementById("status");

  function setStatus(message, kind = "") {
    statusEl.textContent = message;
    statusEl.className = kind;
  }

  async function checkHealth(backendUrl) {
    const healthUrl = `${backendUrl}/health`;
    try {
      const response = await fetch(healthUrl, { cache: "no-store" });
      if (!response.ok) {
        setStatus(`Saved ${backendUrl}, but ${healthUrl} returned HTTP ${response.status}.`, "err");
        return false;
      }
      const data = await response.json();
      if (!data || data.ok !== true || (data.service && data.service !== "lyrica")) {
        setStatus(`Endpoint ${healthUrl} responded, but is not a Lyrica receiver.`, "err");
        return false;
      }
      setStatus(`Connected to Lyrica receiver at ${backendUrl} (port ${data.port}).`, "ok");
      return true;
    } catch (error) {
      setStatus(`Receiver unreachable at ${healthUrl} (${String(error)}).`, "err");
      return false;
    }
  }

  async function loadCurrent() {
    try {
      const info = await browser.runtime.sendMessage({ type: "LYRICA_GET_CONFIG" });
      const url = (info && info.backendUrl) || LyricaConfig.DEFAULT_BACKEND_URL;
      input.value = url;
      setStatus(`Active backend URL: ${url} (source: ${(info && info.source) || "default"})`);
    } catch {
      const stored = await browser.storage.local.get("backendUrl").catch(() => ({}));
      const url = LyricaConfig.normalizeBackendUrl(stored.backendUrl) || LyricaConfig.DEFAULT_BACKEND_URL;
      input.value = url;
      setStatus(`Active backend URL: ${url}`);
    }
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const normalized = LyricaConfig.normalizeBackendUrl(input.value);
    if (!normalized) {
      setStatus("Invalid URL. Use http://127.0.0.1:<port> or http://localhost:<port>.", "err");
      return;
    }
    input.value = normalized;
    await browser.storage.local.set({ backendUrl: normalized });
    await checkHealth(normalized);
  });

  testBtn.addEventListener("click", async () => {
    const normalized = LyricaConfig.normalizeBackendUrl(input.value);
    if (!normalized) {
      setStatus("Invalid URL. Use http://127.0.0.1:<port> or http://localhost:<port>.", "err");
      return;
    }
    input.value = normalized;
    await checkHealth(normalized);
  });

  resetBtn.addEventListener("click", async () => {
    await browser.storage.local.remove("backendUrl");
    const info = await browser.runtime.sendMessage({ type: "LYRICA_GET_CONFIG" }).catch(() => null);
    const url = (info && info.backendUrl) || LyricaConfig.DEFAULT_BACKEND_URL;
    input.value = url;
    setStatus(`Reset to default: ${url}`, "ok");
  });

  loadCurrent();
})();
