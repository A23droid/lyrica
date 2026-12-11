# Developer Handbook

This guide covers setting up, running, testing, and debugging Lyrica on Linux (with **Fish shell** syntax where shell-specific syntax applies).

Commands are marked as:
- **[Verified]**: Executed and confirmed in this repository/environment.
- **[Runtime-only / Needs verification]**: Documented from source/README; requires an active browser, D-Bus session, Noctalia shell, or network runtime to verify.

---

## 1. Prerequisites

- Linux desktop with session D-Bus (`org.freedesktop.DBus` / MPRIS2).
- Python `3.11+` (currently `.venv` uses Python `3.14.7` — **[Verified]**).
- Git.
- Firefox or Zen Browser (for loading the WebExtension).
- Noctalia desktop shell (optional, for desktop bar widget and karaoke panel).

---

## 2. Repository Setup & Virtual Environment

Clone and enter the repository **[Needs verification if cloning fresh]**:

```fish
git clone https://github.com/a23droid/lyrica.git
cd lyrica
```

Create and activate `.venv` in Fish shell:

```fish
python -m venv .venv
source .venv/bin/activate.fish
pip install -r requirements.txt
```

> Note: Currently `.venv` already exists in the workspace with `dbus-next` installed **[Verified]**. Always run Python commands via `.venv/bin/python` or an activated `.venv`.

---

## 3. Running Backend Components

Run the receiver and core engine in **two separate terminals** from the repository root.

### Terminal 1 — HTTP Receiver

Default port (`127.0.0.1:8765`) **[Needs live runtime verification in current session]**:

```fish
.venv/bin/python lyrica-extension/python/receiver.py
```

### Terminal 2 — Lyrics & Sync Engine

```fish
.venv/bin/python -m core.main
```

> Always launch `core.main` as a module (`-m core.main`), not `python core/main.py`, so relative package imports resolve properly.

### Running Alongside `mcp-zen` (Port Conflict Avoidance)

`mcp-zen` binds WebSocket port `8765` and HTTP port `8791`, which collides with Lyrica's default `8765`. Configure all Lyrica components to use `18765` (while leaving `127.0.0.1:8765` as the default):

1. **Python receiver and engine** (in Fish):
   ```fish
   set -x LYRICA_PORT 18765
   ```
   Or per command:
   ```fish
   env LYRICA_PORT=18765 .venv/bin/python lyrica-extension/python/receiver.py
   env LYRICA_PORT=18765 .venv/bin/python -m core.main
   ```
   (Alternatively, set `LYRICA_URL=http://127.0.0.1:18765` or store `{"backendUrl": "http://127.0.0.1:18765"}` in `$XDG_CONFIG_HOME/lyrica/config.json` / `~/.config/lyrica/config.json`.)

2. **Browser extension**:
   Open `about:addons` → **Lyrica Playback Bridge** → **Preferences** (`options.html`), enter `http://127.0.0.1:18765`, and click **Save** (or **Test Connection** to verify `/health` reports `"service": "lyrica"` and `port: 18765`).

3. **Noctalia plugin**:
   Set **Backend URL** (`backend_url`) to `http://127.0.0.1:18765` in Noctalia's plugin settings UI, or start Noctalia with `LYRICA_PORT=18765` / `LYRICA_URL=http://127.0.0.1:18765`. Both `service.luau` and `widget.luau` synchronize via `lyrica_backend_url` state so `/lyrics-state` and `/control` always target the same endpoint.

---

## 4. Loading the Browser Extension

Temporary WebExtension loading (Firefox / Zen Browser) **[Runtime-only / Needs verification]**:

1. Open `about:debugging#/runtime/this-firefox`.
2. Select **This Firefox**.
3. Click **Load Temporary Add-on...**.
4. Select `lyrica-extension/extension/manifest.json`.
5. Open or reload `https://music.youtube.com` or `https://www.youtube.com` and start playback.

> Temporary add-ons are unloaded when the browser exits and must be reloaded on restart. Permanent/signed installation is planned on `feat/permanent-installation` and is not yet complete.

---

## 5. Installing the Noctalia Plugin

From `README.md` and `noctalia-plugin/plugin.toml` **[Runtime-only / Needs verification]**:

1. Register `/home/victor/Documents/Projects/lyrica/noctalia-plugin` as a local plugin source in Noctalia's plugin source management.
2. Enable `lyrica-dev/lyrica`.
3. Add the `widget` to the Noctalia bar (`karaoke` panel opens via the widget/panel attachment).

---

## 6. Running Tests

### Unit & Pipeline Tests **[Verified]**

```fish
.venv/bin/python -m unittest discover -s tests -v
```

Currently executes 27 tests across:
- `tests/test_config.py` (Python/receiver `resolve_backend_config` precedence, loopback validation, `/health` service/port, extension `config.js` + `background.js` storage/onChanged relay via Node, Noctalia `plugin.toml`/`service.luau`/`widget.luau` checks + `noctalia plugins lint`)
- `tests/test_integration_pipeline.py` (receiver `/health`, `/playback`, `/state`, latency drift compensation, `/lyrics`, `/lyrics-state`, `match_player`)
- `tests/test_lyrics_and_cache.py` (ranking bounds, duration plausibility, mocked LRCLIB instrumental caching + TTL, cancelable sleep)
- `tests/test_metadata.py` (lyric video noise stripping, `- Topic` cleanup, `feat.` extraction, search candidate generation)
- `tests/test_sync.py` (LRC timestamps, `[offset:]`, enhanced `<mm:ss.xx>` stripping, instrumental lines, Unicode normalization)
- `tests/test_transliterate.py` (script detection, Malayalam → Manglish, Hindi → Hinglish)

### Noctalia Plugin Lint **[Verified]**

```fish
noctalia plugins lint ./noctalia-plugin
```

### Standalone Module CLIs

- **LRCLIB lookup CLI** (hits `lrclib.net` over HTTPS and reads/writes `lyrica.db`) **[Needs network verification]**:
  ```fish
  .venv/bin/python -m core.lyrics "Track Title" --artist "Artist Name" --duration 210
  ```
- **MPRIS player probe** **[Needs active D-Bus player verification]**:
  ```fish
  .venv/bin/python -m core.player
  ```
- **Sync smoke demo** **[Verified]**:
  ```fish
  .venv/bin/python -m core.sync
  ```
- **WebDriver BiDi smoke script** (`tests/test_bidi.py` — connects to `ws://127.0.0.1:9222/session`; requires `websockets` package, which is not in `requirements.txt`) **[Needs verification]**:
  ```fish
  .venv/bin/python tests/test_bidi.py
  ```

---

## 7. Live Testing & Inspection Endpoints

With `receiver.py` running (adjust port if using `LYRICA_PORT=18765`) **[Runtime-only / Needs verification]**:

```fish
curl -s http://127.0.0.1:8765/health
curl -s http://127.0.0.1:8765/state
curl -s http://127.0.0.1:8765/lyrics-state
```

Trigger MPRIS play/pause test via `/control`:

```fish
curl -s -X POST http://127.0.0.1:8765/control \
  -H "Content-Type: application/json" \
  -d '{"action":"play_pause"}'
```

---

## 8. Debugging & Logs

- **Receiver (`receiver.py`)**: Suppresses per-request HTTP access logs (`log_message` is a no-op). Prints startup banner and bound `http://HOST:PORT` to stdout.
- **Core engine (`core/main.py`)**: Prints `[Lyrica] Track detected: ...`, `[Lyrica] Lyrics lookup failed: ...`, `[Lyrica] MPRIS lookup failed: ...`, and deduped JSON state summaries to stdout.
- **Browser extension**: Inspect `content.js` via Page DevTools Console on the YouTube/YouTube Music tab, and `background.js` via `about:debugging#/runtime/this-firefox` → **Inspect** on `Lyrica Playback Bridge`.
- **Noctalia plugin**: Inspect `noctalia.state.get("lyrica_debug")` (reports `"HTTP: no response"`, `"HTTP error: <code>"`, `"JSON decode failed"`, `"Waiting for Lyrica backend"`, or `"Received: <status> | <current_lyric>"`).
- **SQLite cache (`lyrica.db`)**: Stored in the repository root in WAL mode (`lyrica.db-wal` / `lyrica.db-shm` may appear while open). Note that stale or wrong cached matches persist for synced entries unless invalidated or bypassed by duration checks.

---

## 9. Environment Variables & Configuration

| Variable / Setting | Default | Used By | Purpose |
|---|---|---|---|
| `LYRICA_URL` | unset | `receiver.py`, `core/main.py`, Noctalia | Highest-precedence loopback HTTP URL (`http://127.0.0.1:<port>` or `http://localhost:<port>`) |
| `LYRICA_HOST` | `127.0.0.1` | `receiver.py`, `core/main.py`, Noctalia | Bind/target loopback host |
| `LYRICA_PORT` | `8765` | `receiver.py`, `core/main.py`, Noctalia | Bind/target loopback port (`1–65535`) |
| `LYRICA_CONFIG_FILE` | `$XDG_CONFIG_HOME/lyrica/config.json` | `receiver.py`, `core/main.py` | Optional portable JSON config path (`{"backendUrl": "..."}`) |
| Extension `backendUrl` | `http://127.0.0.1:8765` | `background.js`, `options.html` | Stored in `browser.storage.local`, falling back to bundled `config.json` |
| Noctalia `backend_url` | `http://127.0.0.1:8765` | `service.luau`, `widget.luau` | Declared in `plugin.toml` `[[setting]]`, synced via `lyrica_backend_url` state |

---

## 10. Common Troubleshooting

| Symptom | Likely Cause | Check / Action |
|---|---|---|
| `Address already in use` on port `8765` | `mcp-zen` WebSocket (`8765`) or stale `receiver.py` running | Check listening process (`ss -tulpn \| grep 8765`); stop duplicate receiver or use `LYRICA_PORT=18765` for backend-only tests |
| `waiting_for_extension` when music is playing | Extension not loaded, tab open before temporary load, or extension stopped sending (see `BUG-001`) | Check `curl -s http://127.0.0.1:8765/state`, reload YouTube tab, or inspect extension console |
| `No unambiguous active MPRIS player` on right-click `/control` | Multiple browsers/players active without matching `xesam:url` `video_id`, or `dbus_next` session bus unavailable | Check `.venv/bin/python -m core.player` |
| Wrong or stale lyrics returned immediately | Cached match in `lyrica.db` | Test `.venv/bin/python -m core.lyrics ...` or inspect cached rows in `lyrica.db` |
