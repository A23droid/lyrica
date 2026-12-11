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
