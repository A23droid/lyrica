import shutil
import subprocess
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EXTENSION_DIR = REPO_ROOT / "lyrica-extension" / "extension"


class ExtensionReliabilityTests(unittest.TestCase):
    def test_background_recovery_keepalive_and_spa_navigation(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node binary is required to verify extension JS")

        js_test = r"""
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const extDir = process.argv[1];
const cfg = require(path.join(extDir, "config.js"));

(async () => {
  let fakeNow = 100000;
  let nextTimerId = 1;
  const intervals = new Map();
  const timeouts = new Map();
  const posted = [];
  const injectedTabs = [];
  let receiverHealthy = true;
  let liveTabState = {
    source: "lyrica-webextension",
    hostname: "music.youtube.com",
    pageUrl: "https://music.youtube.com/watch?v=NEW_VID",
    videoId: "NEW_VID",
    mediaTitle: "Track Two",
    mediaArtist: ["Artist"],
    currentTime: 42.5,
    duration: 210,
    paused: true,
    ended: false,
    muted: false,
    adPlaying: false,
    playbackRate: 1,
    readyState: 4
  };

  let onMessageCb = null;
  let onRemovedCb = null;
  let onUpdatedCb = null;
  let tabsInBrowser = [
    { id: 10, url: "https://www.youtube.com/watch?v=PRELOAD", active: true, audible: false, discarded: false }
  ];

  class FakeDate {
    static now() { return fakeNow; }
  }

  class FakeAbortController {
    constructor() { this.signal = { aborted: false }; }
    abort() { this.signal.aborted = true; }
  }

  const sandbox = {
    LyricaConfig: cfg,
    URL,
    Map,
    Set,
    Promise,
    Date: FakeDate,
    Math,
    console,
    AbortController: FakeAbortController,
    setTimeout: (fn, ms) => {
      const id = nextTimerId++;
      timeouts.set(id, { fn, ms });
      return id;
    },
    clearTimeout: (id) => { timeouts.delete(id); },
    setInterval: (fn, ms) => {
      const id = nextTimerId++;
      intervals.set(id, { fn, ms });
      return id;
    },
    clearInterval: (id) => { intervals.delete(id); },
    fetch: async (url, opts) => {
      if (url === "moz-extension://test/config.json") {
        return { ok: true, json: async () => ({ backendUrl: "http://127.0.0.1:8765" }) };
      }
      if (!receiverHealthy) {
        throw new Error("Connection refused");
      }
      posted.push(JSON.parse(opts.body));
      return { ok: true, status: 200 };
    },
    browser: {
      runtime: {
        getURL: (rel) => `moz-extension://test/${rel}`,
        onMessage: { addListener: (cb) => { onMessageCb = cb; } },
        onInstalled: { addListener: () => {} },
        onStartup: { addListener: () => {} }
      },
      storage: {
        local: { get: async () => ({}) },
        onChanged: { addListener: () => {} }
      },
      tabs: {
        query: async () => tabsInBrowser,
        get: async (id) => {
          const found = tabsInBrowser.find((t) => t.id === id);
          if (!found) throw new Error("No tab");
          return found;
        },
        sendMessage: async (tabId, msg) => {
          if (tabId === 10) {
            throw new Error("Receiving end does not exist");
          }
          if (msg.type === "LYRICA_REQUEST_STATE" && tabId === 11) {
            return { ok: true, state: liveTabState };
          }
          return { ok: true, state: null };
        },
        executeScript: async (tabId, details) => {
          injectedTabs.push({ tabId, file: details.file });
        },
        onRemoved: { addListener: (cb) => { onRemovedCb = cb; } },
        onActivated: { addListener: () => {} },
        onUpdated: { addListener: (cb) => { onUpdatedCb = cb; } }
      }
    }
  };

  const bgCode = fs.readFileSync(path.join(extDir, "background.js"), "utf8");
  vm.runInNewContext(bgCode, sandbox);

  // Allow startup syncExistingYouTubeTabs to complete: tab 10 had no content script, so it gets injected.
  await new Promise((r) => setTimeout(r, 20));
  assert.deepStrictEqual(injectedTabs, [{ tabId: 10, file: "content.js" }]);
  assert.strictEqual(intervals.size, 0, "Idle browser with no active states must not keep intervals running");

  // 1. Lagging sender.url after history.pushState must NOT drop valid payload.pageUrl snapshot.
  const pushRes = await onMessageCb(
    {
      type: "LYRICA_PLAYBACK",
      payload: liveTabState
    },
    {
      tab: { id: 11, active: false, audible: false },
      url: "https://music.youtube.com/watch?v=OLD_VID"
    }
  );
  assert.strictEqual(pushRes.ok, true);
  assert.strictEqual(pushRes.ignored, undefined);
  assert.strictEqual(posted.length, 1);
  assert.strictEqual(posted[0].videoId, "NEW_VID");
  assert.strictEqual(intervals.size, 1, "Keepalive starts while tabStates is non-empty");

  // 2. Simulate receiver outage + recovery while tab is paused in background.
  tabsInBrowser.push({ id: 11, url: liveTabState.pageUrl, active: false, audible: false, discarded: false });
  receiverHealthy = false;
  fakeNow += 3000;
  const keepaliveEntry = Array.from(intervals.values())[0];
  keepaliveEntry.fn();
  await new Promise((r) => setTimeout(r, 20));
  assert.strictEqual(posted.length, 1);

  // Receiver comes back online; keepalive retries and restores state automatically.
  receiverHealthy = true;
  fakeNow += 2000;
  keepaliveEntry.fn();
  await new Promise((r) => setTimeout(r, 20));
  assert.strictEqual(posted.length, 2);
  assert.strictEqual(posted[1].videoId, "NEW_VID");

  // 3. Closing owner tab clears keepalive timer so idle CPU stays zero.
  tabsInBrowser = tabsInBrowser.filter((t) => t.id !== 11);
  await onRemovedCb(11);
  assert.strictEqual(intervals.size, 0, "Keepalive stops once no tabs are tracked");
  assert.strictEqual(posted[posted.length - 1].tabClosed, true);
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
        proc = subprocess.run(
            [node, "-e", js_test, str(EXTENSION_DIR)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)

    def test_content_script_detached_video_midnav_timeout_and_send_retry(self):
        node = shutil.which("node")
        self.assertIsNotNone(node, "node binary is required to verify extension JS")

        js_test = r"""
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const extDir = process.argv[1];

(async () => {
  let fakeNow = 50000;
  let currentHref = "https://www.youtube.com/watch?v=VID_A";
  let titleLinkHref = "/watch?v=VID_B"; // Mismatched stale link
  let shouldRejectMessage = true;
  const sentPayloads = [];
  const docListeners = {};
  const winListeners = {};
  let runtimeMsgListener = null;

  class FakeDate {
    static now() { return fakeNow; }
  }

  const video2Listeners = {};
  let video1 = {
    isConnected: true,
    currentTime: 5,
    duration: 120,
    paused: false,
    ended: false,
    muted: false,
    volume: 1,
    playbackRate: 1,
    readyState: 4,
    addEventListener: () => {}
  };
  let video2 = {
    isConnected: true,
    currentTime: 22,
    duration: 180,
    paused: false,
    ended: false,
    muted: false,
    volume: 1,
    playbackRate: 1,
    readyState: 4,
    addEventListener: (ev, fn) => { video2Listeners[ev] = fn; }
  };
  let activeVideo = video1;

  class FakeMutationObserver {
    observe() {}
    disconnect() {}
  }

  const sandbox = {
    URL,
    WeakSet,
    Set,
    Promise,
    Date: FakeDate,
    Math,
    Number,
    String,
    Boolean,
    console,
    MutationObserver: FakeMutationObserver,
    navigator: { mediaSession: null },
    location: {
      get href() { return currentHref; },
      origin: "https://www.youtube.com",
      hostname: "www.youtube.com"
    },
    document: {
      title: "Song A - YouTube",
      documentElement: {},
      querySelector: (sel) => {
        if (sel.includes("video.html5-main-video") || sel === "video") return activeVideo;
        if (sel === "a.ytp-title-link") {
          return titleLinkHref ? { getAttribute: () => titleLinkHref } : null;
        }
        if (sel === "ytd-watch-metadata h1 yt-formatted-string") {
          return { textContent: "Song A" };
        }
        return null;
      },
      querySelectorAll: () => []
    },
    window: {
      setTimeout: (fn) => 1,
      clearTimeout: () => {},
      addEventListener: (ev, fn) => { winListeners[ev] = fn; },
      removeEventListener: () => {}
    },
    browser: {
      runtime: {
        id: "lyrica-test",
        onMessage: { addListener: (cb) => { runtimeMsgListener = cb; }, removeListener: () => {} },
        sendMessage: (msg) => {
          if (shouldRejectMessage) {
            return Promise.reject(new Error("transient failure"));
          }
          sentPayloads.push(msg.payload);
          return Promise.resolve({ ok: true });
        }
      }
    }
  };
  sandbox.window.window = sandbox.window;

  const contentCode = fs.readFileSync(path.join(extDir, "content.js"), "utf8");
  vm.runInNewContext(contentCode, sandbox);
  await new Promise((r) => setTimeout(r, 10));

  // Initially suppressed because VID_A != VID_B (mid-navigation < 1500ms)
  assert.strictEqual(sentPayloads.length, 0);

  // After 1600ms, mid-navigation guard unblocks and sends despite stale link.
  // First attempt fails (shouldRejectMessage = true), so lastSignature is NOT locked.
  fakeNow += 1600;
  let resp = await runtimeMsgListener({ type: "LYRICA_REQUEST_STATE" });
  assert.strictEqual(resp.ok, true);
  assert.strictEqual(resp.state.videoId, "VID_A");

  // Trigger send via navigation/event while sendMessage rejects, then allow it to succeed with identical state!
  video1.isConnected = false;
  activeVideo = video2;
  winListeners["yt-navigate-finish"]();
  fakeNow += 1600;
  video2Listeners["playing"]();
  await new Promise((r) => setTimeout(r, 10));
  assert.strictEqual(sentPayloads.length, 0);

  shouldRejectMessage = false;
  video2Listeners["playing"]();
  await new Promise((r) => setTimeout(r, 10));
  assert.ok(sentPayloads.length >= 1);
  assert.strictEqual(sentPayloads[sentPayloads.length - 1].currentTime, 22);
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
        proc = subprocess.run(
            [node, "-e", js_test, str(EXTENSION_DIR)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr or proc.stdout)


if __name__ == "__main__":
    unittest.main()
