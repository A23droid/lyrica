# Development Worklog

> **Policy:** Append new entries in chronological order. Never erase or rewrite historical entries. Only record verified facts from repository history, existing docs, or executed commands.

---

## 2026-11-05 — Initial Repository & v1 Integration

- **Branch:** `main`
- **Commits:**
  - `fc5cf76` (`first commit`) — Initial `README.md`.
  - `8ce5d3a` (`feat: File structure + v1`) — Implemented initial `core/` package (`cache.py`, `lyrics.py`, `main.py`, `player.py`, `sync.py`), `lyrica-extension/` (`manifest.json`, `content.js`, `background.js`, `receiver.py`), `noctalia-plugin/` (`plugin.toml`, `service.luau`, `widget.luau`, `panel.luau`), `FIXES.md`, `requirements.txt`, and initial `tests/test_sync.py` + `tests/test_bidi.py`.
- **Summary (per `FIXES.md` and git history):**
  - Standardized package launch on `python -m core.main`, wired browser YouTube Music metadata + MPRIS video ID matching, standardized `current_lyric` and karaoke context, added `/control` right-click play/pause, and added initial sync/normalization and BiDi tests.

---

## 2026-11-27 — Reliability & Feature Improvements Checkpoint

- **Branch:** `fix/reliability-improvements` (pushed to `origin/fix/reliability-improvements`)
- **Commit:** `cb686ef` (`fix: improve lyrics detection, sync, and runtime reliability`)
- **Objective:** Stabilize extension playback/tab detection, clean noisy YouTube lyric-video metadata, make LRCLIB lookups non-blocking with duration sanity checks, improve sync drift/LRC parsing, add Malayalam/Hindi romanization, add receiver port overrides/`/health`, and harden Noctalia plugin rendering/recovery.
- **Files changed (per `git log --stat` and `FIXES.md`):**
  - Extension: `lyrica-extension/extension/content.js`, `lyrica-extension/extension/background.js` (mini-player `videoId` fallbacks, mid-navigation guard, `yt-navigate-finish`/`popstate`/`hashchange`, ad/mute detection, multi-tab scoring, `tabs.onRemoved` failover).
  - Receiver: `lyrica-extension/python/receiver.py` (`LYRICA_HOST`/`LYRICA_PORT`, `Content-Length` validation, `GET /health`).
  - Core engine: `core/metadata.py` (new), `core/transliterate.py` (new), `core/lyrics.py`, `core/cache.py`, `core/sync.py`, `core/player.py`, `core/main.py` (async cancelable lookup, drift compensation, `[offset:]` + enhanced LRC stripping, WAL + TTLs, persistent D-Bus connection).
  - Noctalia plugin: `noctalia-plugin/service.luau`, `noctalia-plugin/widget.luau`, `noctalia-plugin/panel.luau`.
  - Tests & docs: `tests/test_metadata.py`, `tests/test_lyrics_and_cache.py`, `tests/test_transliterate.py`, `tests/test_integration_pipeline.py`, `tests/test_sync.py`, `FIXES.md`, `requirements.txt`.
- **Verification recorded at checkpoint (from prior project context):**
  - Python unit tests passed `20/20`.
  - Live LRCLIB lookup and subprocess end-to-end tests passed.
  - Zen / `mcp-zen` browser automation was separately verified.
  - Permanent extension installation and Noctalia community-plugin preparation remained incomplete.

---

## 2026-12-11 — Persistent Project Documentation Foundation

- **Branch:** `feat/permanent-installation` (branched at `cb686ef`; `fix/reliability-improvements` left untouched)
- **Objective:** Establish persistent repository documentation (`AGENTS.md` and `docs/`) so future AGY sessions and coding agents have accurate architecture, developer setup, bug tracking, decision records, and worklog context without relying on chat history.
- **Investigation performed:**
  - Inspected `git status`, `git branch -a`, and `git log --stat -n 5`. Observed `feat/permanent-installation` at `cb686ef` with uncommitted modification to `lyrica.db` (preserved untouched).
  - Read `README.md`, `FIXES.md`, `lyrica-extension/README.md`, `requirements.txt`, all files in `core/`, `lyrica-extension/extension/`, `lyrica-extension/python/receiver.py`, `noctalia-plugin/`, and `tests/`.
  - Verified against source code that `LYRICA_HOST`/`LYRICA_PORT` are honored in `receiver.py` and `core/main.py`, while `127.0.0.1:8765` remains hardcoded in `manifest.json`, `background.js`, `service.luau`, and `widget.luau`.
  - Recorded initial code-level observations for `BUG-001`, `BUG-002`, and `BUG-003` without implementing fixes yet.
- **Files created:**
  - `AGENTS.md`
  - `docs/ARCHITECTURE.md`
  - `docs/DEVELOPMENT.md`
  - `docs/KNOWN_ISSUES.md`
  - `docs/DECISIONS.md`
  - `docs/WORKLOG.md`
- **Commands executed & test results:**
  - `.venv/bin/python --version` → `Python 3.14.7`
  - `.venv/bin/python -m unittest discover -s tests -v` → `Ran 20 tests in 0.523s — OK`
- **Live verification:** Not run in this session (documentation-only task; `zen-browser` MCP server was not connected in this session).
- **Remaining tasks:**
  - Investigate and fix `BUG-001` (Critical: extension intermittently stops working).
  - Investigate and fix `BUG-002` (High: Bhairava Anthem lyrics not in English/Latin transliterated script).
  - Investigate and fix `BUG-003` (High: Echoes lyrics not synchronized).
  - Complete permanent extension installation and community-plugin preparation on `feat/permanent-installation` when prioritized.
- **Next recommended action:** Reproduce and diagnose `BUG-001` in live Firefox/Zen + receiver/engine runtime, keeping `fix/reliability-improvements` (`cb686ef`) isolated.

---

## 2026-12-11 — Configurable Loopback Backend URL Across All Components

- **Branch:** `feat/permanent-installation` (commit `44fb84d` already included `AGENTS.md`, `docs/`, and `lyrica.db`; left untouched, `fix/reliability-improvements` left untouched)
- **Objective:** Eliminate the `127.0.0.1:8765` hardcoding mismatch across the browser extension, Noctalia plugin, HTTP receiver, and Python engine while preserving `http://127.0.0.1:8765` as default, keeping config portable with zero machine-specific paths or polling overhead, and verifying the full pipeline on port `18765` alongside `mcp-zen`.
- **Changes implemented:**
  - Python backend (`core/config.py`, `core/main.py`, `lyrica-extension/python/receiver.py`): Unified loopback URL validation and precedence (`LYRICA_URL` > `LYRICA_HOST`/`LYRICA_PORT` > `$LYRICA_CONFIG_FILE` / `$XDG_CONFIG_HOME/lyrica/config.json` > `http://127.0.0.1:8765`); `GET /health` now returns `{"ok": true, "service": "lyrica", "host": ..., "port": ...}` using the bound socket address.
  - Browser extension (`lyrica-extension/extension/manifest.json`, `config.json`, `config.js`, `background.js`, `options.html`, `options.js`): Replaced hardcoded `:8765` host permission with `"storage"`, `"http://127.0.0.1/*"`, and `"http://localhost/*"`; added shared `LyricaConfig` normalization, startup resolution (`browser.storage.local` > bundled `config.json` > default) awaited before `POST /playback`, `browser.storage.onChanged` live updates, and an `options.html` Preferences UI with on-demand `/health` connection testing.
  - Noctalia plugin (`noctalia-plugin/plugin.toml`, `translations/en.json`, `service.luau`, `widget.luau`): Added plugin-level `[[setting]]` `backend_url` (default `"http://127.0.0.1:8765"`), env/config resolution (`noctalia.getenv` > `noctalia.getConfig("backend_url")` > default), and shared `lyrica_backend_url` state so `service.luau` (`/lyrics-state`) and `widget.luau` (`/control`) always target the same endpoint.
  - Tests & docs: Added `tests/test_config.py`; updated `docs/ARCHITECTURE.md`, `docs/DEVELOPMENT.md`, `docs/DECISIONS.md` (`ADR-008`), and `docs/WORKLOG.md`.
- **Commands executed & verification results:**
  - `.venv/bin/python -m unittest discover -s tests -v` → `Ran 27 tests — OK` (includes Node VM verification of `config.js` and `background.js` plus `noctalia plugins lint`).
  - `noctalia plugins lint ./noctalia-plugin` → `lyrica-dev/lyrica ok — 0 errors, 0 warnings`.
  - Live port `18765` pipeline verification while `mcp-zen` listened on `127.0.0.1:8765` / `8791`:
    - Started `LYRICA_PORT=18765` `receiver.py` and `core.main`.
    - Installed `lyrica-extension/extension` (configured to `http://127.0.0.1:18765` in an isolated temp copy/profile) into headless Firefox via WebDriver BiDi and navigated to `https://www.youtube.com/watch?v=dQw4w9WgXcQ`.
    - Verified `GET http://127.0.0.1:18765/state` received live extension `lyrica-webextension` snapshots (`videoId: "dQw4w9WgXcQ"`), `core.main` matched LRCLIB synced lyrics and published `status: "success"`, `lyric_status: "singing"` to `GET http://127.0.0.1:18765/lyrics-state`, `GET /health` returned `{"ok": true, "service": "lyrica", "host": "127.0.0.1", "port": 18765}`, and `POST /control` returned `200 {"ok": true, "error": null}` via D-Bus MPRIS.
- **Remaining tasks:**
  - Investigate and fix `BUG-001`, `BUG-002`, and `BUG-003` in priority order (`docs/KNOWN_ISSUES.md`).

---

## 2026-12-11 — Fix BUG-001, BUG-002, and BUG-003

- **Branch:** `feat/permanent-installation` (committed configurable backend implementation in `622a19d`, preserving `lyrica.db` and leaving `fix/reliability-improvements` untouched)
- **Objective:** Resolve `BUG-001` (extension stops updating / requires manual reload), `BUG-002` (Bhairava Anthem lyrics not transliterated to Latin script), and `BUG-003` (Echoes lyrics out of sync), with regression tests and live verification.
- **Changes implemented:**
  - `BUG-001` (`lyrica-extension/extension/content.js`, `lyrica-extension/extension/background.js`): Added idempotent re-injection cleanup, extension context invalidation cleanup, `video.isConnected` detachment recovery, bounded `1500ms` mid-navigation guard, adaptive polling (`150ms` playing / `1000ms` paused), `LYRICA_REQUEST_STATE` pull support, `sendMessage` failure retry, startup/tab-event YouTube tab sync (`pingOrInjectTab`), conditional keepalive (`2500ms` while tracked tabs exist, stopped when idle), `2000ms` `AbortController` post timeout, and `payload.pageUrl`-based navigation check.
  - `BUG-002` (`core/transliterate.py`, `core/main.py`): Added pure-Python phonetic transliteration for Tamil, Gurmukhi/Punjabi, Telugu, Kannada, Bengali, Gujarati, and Oriya alongside Malayalam and Devanagari; updated `detect_script()` and `core/main.py` to romanize all `script != "latin"` lyrics.
  - `BUG-003` (`core/lyrics.py`, `core/main.py`): Tightened `_duration_is_plausible()` (`max(30s, min(90s, 15%))`), added duration-bucketed cache keys + `CACHE_SCHEMA_VERSION = 2`, normalized `rank_candidate()` weights with `raw_title_fidelity`, album matching (`mediaAlbum` / MPRIS `album`), synced-span overrun penalty, and majority timestamp-span consensus (`_consensus_candidate_ids`).
  - Regression tests added: `tests/test_extension_reliability.py`, plus new cases in `tests/test_transliterate.py` and `tests/test_lyrics_and_cache.py`.
- **Commands executed & verification results:**
  - `.venv/bin/python -m unittest discover -s tests -v` → `Ran 31 tests — OK`.
  - Live port `18765` verification (`receiver.py` + `core.main` + live LRCLIB + headless Firefox WebDriver BiDi):
    - `BUG-001`: Extension auto-injected into an already-open YouTube tab (`dQw4w9WgXcQ`), auto-recovered `GET /state` after restarting `receiver.py`, and tracked navigation (`y1-w1kUGuz8`).
    - `BUG-002`: *Bhairava Anthem* (`Diljit Dosanjh`, `178s`) emitted `script: "mixed"`, `current_lyric: "ਮੇਰੀ ਮਿਜਾਜਣ ਅੱਖੀਆਂ"`, `romanized_current_lyric: "meri mijaajan akkhiyaan"`.
    - `BUG-003`: *Echoes* (`Pink Floyd`, `Meddle`, `1412s`) emitted `"Overhead the albatross"` at `180.0s`, `instrumental` at `600.0s`, and `"Callin' you across the sky"` at `1193.0s`.
- **Remaining tasks:**
  - Permanent/signed browser extension packaging and Noctalia community-plugin preparation when scheduled.
