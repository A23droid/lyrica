import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from importlib import import_module
from pathlib import Path
from unittest import mock

from core import config as core_config
from core import main as core_main

REPO_ROOT = Path(__file__).resolve().parent.parent
EXTENSION_DIR = REPO_ROOT / "lyrica-extension" / "extension"
NOCTALIA_DIR = REPO_ROOT / "noctalia-plugin"


class BackendConfigTests(unittest.TestCase):
    def test_defaults_preserve_127_0_0_1_8765(self):
        receiver = import_module("lyrica-extension.python.receiver")
        missing_cfg = Path("/nonexistent-lyrica-test-dir/config.json")

        self.assertEqual(
            core_config.resolve_backend_config(environ={}, config_path=missing_cfg),
            ("127.0.0.1", 8765, "http://127.0.0.1:8765"),
        )
        self.assertEqual(
            receiver.resolve_backend_config(environ={}, config_path=missing_cfg),
            ("127.0.0.1", 8765, "http://127.0.0.1:8765"),
        )

    def test_env_overrides_and_precedence(self):
        receiver = import_module("lyrica-extension.python.receiver")
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = Path(tmpdir) / "config.json"
            cfg_path.write_text(json.dumps({"backendUrl": "http://localhost:19000/"}), encoding="utf-8")

            # Config file used when env vars unset
            self.assertEqual(
                core_config.resolve_backend_config(environ={}, config_path=cfg_path),
                ("localhost", 19000, "http://localhost:19000"),
            )
            self.assertEqual(
                receiver.resolve_backend_config(environ={}, config_path=cfg_path),
                ("localhost", 19000, "http://localhost:19000"),
            )

            # LYRICA_PORT overrides file port
            env_port = {"LYRICA_PORT": "18765"}
            self.assertEqual(
                core_config.resolve_backend_config(environ=env_port, config_path=cfg_path),
                ("localhost", 18765, "http://localhost:18765"),
            )

            # LYRICA_URL overrides everything
            env_url = {
                "LYRICA_URL": "http://127.0.0.1:18765/",
                "LYRICA_HOST": "localhost",
                "LYRICA_PORT": "9999",
            }
            self.assertEqual(
                core_config.resolve_backend_config(environ=env_url, config_path=cfg_path),
                ("127.0.0.1", 18765, "http://127.0.0.1:18765"),
            )
            self.assertEqual(
                receiver.resolve_backend_config(environ=env_url, config_path=cfg_path),
                ("127.0.0.1", 18765, "http://127.0.0.1:18765"),
            )

    def test_core_main_get_receiver_base_url_reads_env(self):
        with mock.patch.dict(
            os.environ,
            {"LYRICA_HOST": "127.0.0.1", "LYRICA_PORT": "18765"},
            clear=False,
        ):
            self.assertEqual(core_main.get_receiver_base_url(), "http://127.0.0.1:18765")

        with mock.patch.dict(
            os.environ,
            {"LYRICA_URL": "http://localhost:18888/"},
            clear=False,
        ):
            self.assertEqual(core_main.get_receiver_base_url(), "http://localhost:18888")

    def test_rejects_non_loopback_and_invalid_urls(self):
        receiver = import_module("lyrica-extension.python.receiver")
        bad_urls = [
            "",
            "https://127.0.0.1:8765",
            "http://0.0.0.0:8765",
            "http://example.com:8765",
            "http://127.0.0.1:8765/playback",
            "http://127.0.0.1:70000",
            "http://user:pass@127.0.0.1:8765",
        ]
        for bad in bad_urls:
            with self.assertRaises(ValueError, msg=f"Should reject {bad!r}"):
                core_config.normalize_backend_url(bad)
            with self.assertRaises(ValueError, msg=f"Receiver should reject {bad!r}"):
                receiver._normalize_backend_url(bad)

    def test_receiver_health_reports_service_and_bound_port(self):
        receiver = import_module("lyrica-extension.python.receiver")
        server = ThreadingHTTPServer(("127.0.0.1", 0), receiver.Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["ok"])
                self.assertEqual(data["service"], "lyrica")
                self.assertEqual(data["host"], "127.0.0.1")
                self.assertEqual(data["port"], port)
        finally:
            server.shutdown()
            server.server_close()

    def test_extension_manifest_and_config_js_and_background_relay(self):
        manifest = json.loads((EXTENSION_DIR / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn("storage", manifest["permissions"])
        self.assertIn("http://127.0.0.1/*", manifest["permissions"])
        self.assertIn("http://localhost/*", manifest["permissions"])
        self.assertEqual(manifest["background"]["scripts"], ["config.js", "background.js"])
        self.assertEqual(manifest["options_ui"]["page"], "options.html")

        bundled = json.loads((EXTENSION_DIR / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(bundled["backendUrl"], "http://127.0.0.1:8765")

        node = shutil.which("node")
        self.assertIsNotNone(node, "node binary is required to verify extension JS")

        js_test = r"""
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const extDir = process.argv[1];
const cfg = require(path.join(extDir, "config.js"));

assert.strictEqual(cfg.DEFAULT_BACKEND_URL, "http://127.0.0.1:8765");
assert.strictEqual(cfg.normalizeBackendUrl("http://127.0.0.1:18765/"), "http://127.0.0.1:18765");
assert.strictEqual(cfg.normalizeBackendUrl("http://localhost"), "http://localhost:8765");
assert.strictEqual(cfg.normalizeBackendUrl("https://127.0.0.1:8765"), null);
assert.strictEqual(cfg.normalizeBackendUrl("http://example.com:8765"), null);
assert.strictEqual(cfg.normalizeBackendUrl("http://127.0.0.1:8765/path"), null);
assert.strictEqual(cfg.normalizeBackendUrl("http://127.0.0.1:99999"), null);

assert.deepStrictEqual(cfg.resolveBackendConfig({}), {
  backendUrl: "http://127.0.0.1:8765",
  source: "default",
  playbackEndpoint: "http://127.0.0.1:8765/playback",
  healthEndpoint: "http://127.0.0.1:8765/health"
});
assert.deepStrictEqual(
  cfg.resolveBackendConfig({ storageUrl: "http://127.0.0.1:18765/", bundledUrl: "http://127.0.0.1:8765" }),
  {
    backendUrl: "http://127.0.0.1:18765",
    source: "storage",
    playbackEndpoint: "http://127.0.0.1:18765/playback",
    healthEndpoint: "http://127.0.0.1:18765/health"
  }
);

(async () => {
  const postedUrls = [];
  let onMessageCb = null;
  let onStorageChangedCb = null;

  const sandbox = {
    LyricaConfig: cfg,
    URL,
    Map,
    Set,
    Promise,
    Date,
    Math,
    console,
    fetch: async (url) => {
      if (url === "moz-extension://test/config.json") {
        return { ok: true, json: async () => ({ backendUrl: "http://127.0.0.1:8765" }) };
      }
      postedUrls.push(url);
      return { ok: true, status: 200 };
    },
    browser: {
      runtime: {
        getURL: (rel) => `moz-extension://test/${rel}`,
        onMessage: { addListener: (cb) => { onMessageCb = cb; } }
      },
      storage: {
        local: {
          get: async () => ({ backendUrl: "http://127.0.0.1:18765" })
        },
        onChanged: { addListener: (cb) => { onStorageChangedCb = cb; } }
      },
      tabs: {
        onRemoved: { addListener: () => {} }
      }
    }
  };

  const bgCode = fs.readFileSync(path.join(extDir, "background.js"), "utf8");
  vm.runInNewContext(bgCode, sandbox);

  const res1 = await onMessageCb(
    {
      type: "LYRICA_PLAYBACK",
      payload: { currentTime: 1.0, paused: false, ended: false, readyState: 4, pageUrl: "https://music.youtube.com/" }
    },
    { tab: { id: 1, active: true, audible: true }, url: "https://music.youtube.com/" }
  );
  assert.strictEqual(res1.ok, true);
  assert.strictEqual(postedUrls[0], "http://127.0.0.1:18765/playback");

  onStorageChangedCb({ backendUrl: { newValue: "http://localhost:18766" } }, "local");
  const res2 = await onMessageCb(
    {
      type: "LYRICA_PLAYBACK",
      payload: { currentTime: 2.0, paused: false, ended: false, readyState: 4, pageUrl: "https://music.youtube.com/" }
    },
    { tab: { id: 1, active: true, audible: true }, url: "https://music.youtube.com/" }
  );
  assert.strictEqual(res2.ok, true);
  assert.strictEqual(postedUrls[1], "http://localhost:18766/playback");
})().catch(err => {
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

    def test_noctalia_plugin_config_and_lint(self):
        plugin_toml = (NOCTALIA_DIR / "plugin.toml").read_text(encoding="utf-8")
        self.assertIn('key = "backend_url"', plugin_toml)
        self.assertIn('default = "http://127.0.0.1:8765"', plugin_toml)

        en_json = json.loads((NOCTALIA_DIR / "translations" / "en.json").read_text(encoding="utf-8"))
        self.assertIn("backend_url", en_json["settings"])

        service_luau = (NOCTALIA_DIR / "service.luau").read_text(encoding="utf-8")
        widget_luau = (NOCTALIA_DIR / "widget.luau").read_text(encoding="utf-8")
        self.assertIn('noctalia.state.set("lyrica_backend_url"', service_luau)
        self.assertIn('noctalia.state.watch("lyrica_backend_url"', widget_luau)
        self.assertIn('noctalia.getConfig("backend_url")', service_luau)
        self.assertIn('noctalia.getConfig("backend_url")', widget_luau)

        noctalia_bin = shutil.which("noctalia")
        if noctalia_bin:
            proc = subprocess.run(
                [noctalia_bin, "plugins", "lint", str(NOCTALIA_DIR)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
            self.assertIn("0 errors, 0 warnings", proc.stdout)


if __name__ == "__main__":
    unittest.main()
