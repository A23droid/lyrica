# AGENTS.md — Mandatory Instructions for Coding Agents

> **Read this file first before inspecting or modifying any code in this repository.**

---

## 1. Project Purpose and Objectives

**Lyrica** is a lightweight, local-first, real-time synchronized lyrics engine for Linux desktops. It captures playback state and metadata from YouTube and YouTube Music in Firefox/Zen via a WebExtension, relays state through a loopback HTTP receiver, matches and fetches synchronized lyrics from LRCLIB with SQLite caching, performs script transliteration (e.g., Malayalam → Manglish, Hindi → Hinglish) without translating lyrics, and renders the active lyric context in the Noctalia desktop bar and karaoke panel.

Core objectives:
- Low-latency lyric synchronization with minimal CPU, memory, and dependency footprint.
- Reliable playback tracking across YouTube / YouTube Music navigation, mini-player, and multi-tab states.
- Clean separation between browser capture, local IPC receiver, Python lyrics/sync engine, and Noctalia UI.

---

## 2. Mandatory Documentation Reading Order

Every future AGY session or coding agent **must** follow this sequence before editing code:

1. Read [`AGENTS.md`](AGENTS.md) (this file).
2. Read [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).
3. Read [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md).
4. Read relevant sections of [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) and [`docs/DECISIONS.md`](docs/DECISIONS.md).
5. Read the latest entries in [`docs/WORKLOG.md`](docs/WORKLOG.md).
6. Inspect Git status and current branch (`git status`, `git branch -a`, `git log -n 5 --oneline`).
7. Reconcile the documentation against the actual source code before making changes.

---

## 3. Git Branch and Checkpoint Conventions

- **`main`** (`8ce5d3a`): Initial v1 baseline.
- **`fix/reliability-improvements`** (`cb686ef`, pushed to `origin/fix/reliability-improvements`): Stable reliability checkpoint. **Keep this checkpoint clean and isolated**—do not rewrite, reset, or mix unverified work onto it.
- **Active feature/documentation branches** (e.g., `feat/permanent-installation`): Branch from the stable checkpoint (`cb686ef`) for documentation, bug fixes, and new features.
- Preserve existing working-tree changes unless explicitly instructed otherwise (for example, do not blindly discard modifications to `lyrica.db` or existing user edits).

---

## 4. Development and Testing Expectations

- Use the project virtual environment (`.venv`) and run the Python module entrypoint from the repository root:
  ```fish
  .venv/bin/python -m unittest discover -s tests -v
  ```
- Launch the engine as a package module (`python -m core.main`), never by executing files inside `core/` directly.
- Never claim a test, command, or runtime behavior passed unless you actually executed it after your final edit and observed the output.
- Separate offline unit-test verification from live runtime verification (receiver, engine, browser extension, LRCLIB, MPRIS, Noctalia).

---

## 5. Coding Principles

- **Keep changes grounded in reality**: Inspect actual files before documenting or modifying behavior.
- **No hacks or narrow workarounds**:
  - Do **not** hardcode song-specific workarounds (e.g., special-casing individual track titles for transliteration or matching).
  - Do **not** introduce blind global sync offsets to mask synchronization bugs.
- **Preserve modularity and lightweight design**: Prefer Python standard library solutions where practical, keep `requirements.txt` minimal, and avoid heavy runtime dependencies.
- **Protect existing functionality**: Do not break YouTube/YouTube Music detection, multi-tab arbitration, MPRIS matching/fallback, SQLite WAL caching, or the receiver/Noctalia HTTP payload contract.
- **Maintain documentation integrity**: Preserve existing comments, docstrings, and `FIXES.md` / `README.md` history unless specifically updating stale facts.

---

## 6. Safety and Scope Constraints

- **Loopback-only IPC**: The local receiver must remain bound to loopback (`127.0.0.1` by default) with extension-origin CORS restrictions (`moz-extension://`) and payload size limits. Do not expose unauthenticated remote endpoints.
- **Browser privacy**: When testing with browser automation (e.g., `zen-browser` / `mcp-zen`), **never** access, inspect, or close the user's existing personal tabs; operate only in agent-owned tabs.
- **Port conflict awareness**: `mcp-zen` uses WebSocket port `8765` and HTTP port `8791`, colliding with Lyrica's default port `8765`. Use `LYRICA_PORT=18765` when running Lyrica's receiver/engine alongside `mcp-zen` (see [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md) for current hardcoded client caveats).
- **Do not publish, merge, or release without explicit user approval**: Never push branches, merge into `main` or `fix/reliability-improvements`, create tags/releases, or publish browser/Noctalia plugins without explicit approval from the user.

---

## 7. Verification and Documentation Maintenance Rules

- **Verify before resolving**: Do **not** mark any issue in [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md) as `Resolved` until the fix has been tested in the relevant live runtime in addition to passing automated regression tests.
- **Update docs after meaningful work**:
  - Update affected sections in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) or [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md).
  - Update issue investigation findings, root cause, fix details, test results, and status in [`docs/KNOWN_ISSUES.md`](docs/KNOWN_ISSUES.md).
  - Record significant architectural choices in [`docs/DECISIONS.md`](docs/DECISIONS.md).
  - Append a chronological entry to [`docs/WORKLOG.md`](docs/WORKLOG.md) (never erase or rewrite historical entries to make history look cleaner).
- **Avoid duplication**: Link between documents rather than copying long specifications into multiple files.
