# Architecture Decision Record (ADR)

Only verified decisions backed by existing repository files and documented project context are recorded here.

---

## ADR-001: Local-First Loopback Architecture

- **Decision:** Run all playback capture, IPC, lyrics matching, caching, and UI polling locally on `127.0.0.1` with no cloud relay, remote server, or authentication layer.
- **Context:** Lyrica connects a browser session on a user's Linux desktop to a local desktop bar plugin (`noctalia-plugin`). Remote servers would introduce latency, privacy exposure of browsing/playback history, and unnecessary infrastructure.
- **Alternatives considered:** Remote companion service or native browser messaging host with custom daemon auth.
- **Reason for selection:** Loopback HTTP with `moz-extension://` CORS restriction (`receiver.py`) keeps setup simple, preserves user privacy, and requires zero external services beyond LRCLIB queries.
- **Consequences:** All components must run on the same host; remote control/display across machines is out of scope; local port collisions (e.g., with `mcp-zen`) must be handled via local port configuration.
- **Date:** 2026-11-05 (v1 `8ce5d3a`), reinforced 2026-11-27 (`cb686ef`)
- **Status:** Accepted

---

## ADR-002: Browser Extension → Local Receiver → Python Engine → Noctalia Pipeline

- **Decision:** Split Lyrica into four decoupled stages: WebExtension (`content.js` + `background.js`) → HTTP IPC receiver (`receiver.py`) → Python lyrics/sync engine (`core/main.py`) → Noctalia Luau plugin (`service.luau`, `widget.luau`, `panel.luau`).
- **Context:** Firefox/Zen WebExtensions cannot directly drive Noctalia Luau state or run Python D-Bus/SQLite logic, while MPRIS alone lacks reliable YouTube Music mini-player metadata and fine-grained `<video>` playback position.
- **Alternatives considered:** MPRIS-only polling (insufficient metadata/position accuracy on YouTube/YouTube Music) or embedding HTTP/LRCLIB/sync logic directly inside the browser extension or Noctalia Luau scripts.
- **Reason for selection:** Decouples browser DOM quirks from lyrics/cache/sync logic and lets Noctalia remain a thin polling/rendering client while `receiver.py` acts as a stateless-per-restart local state broker.
- **Consequences:** Requires running two Python processes (`receiver.py` and `core.main`) plus the browser extension; introduces an IPC hop whose latency is compensated in `core/main.py` (`compute_effective_position`).
- **Date:** 2026-11-05 (`8ce5d3a`)
- **Status:** Accepted

---

## ADR-003: LRCLIB as the Lyrics Provider

- **Decision:** Fetch plain, synchronized (LRC), and instrumental track metadata from `https://lrclib.net/api/search`.
- **Context:** Lyrica needs timestamped LRC lyrics without requiring commercial API keys or scraping fragile HTML lyric sites.
- **Alternatives considered:** Scraping lyrics websites or requiring proprietary API credentials.
- **Reason for selection:** LRCLIB provides a clean, keyless JSON search API returning `syncedLyrics`, `plainLyrics`, `instrumental`, and `duration` fields suitable for automated candidate ranking.
- **Consequences:** Subject to LRCLIB catalog coverage, occasional rate limiting (`429` handled with cooldown/backoff in `core/lyrics.py`), and recording-version mismatches that require careful duration/title/artist scoring.
- **Date:** 2026-11-05 (`8ce5d3a`), expanded 2026-11-27 (`cb686ef`)
- **Status:** Accepted

---

## ADR-004: SQLite Local Caching (`lyrica.db`)

- **Decision:** Cache LRCLIB lookup results locally in `<repo_root>/lyrica.db` using Python's built-in `sqlite3` in WAL mode with category-specific TTLs.
- **Context:** Repeatedly querying LRCLIB on replays, pauses, or track switches wastes network calls and triggers `429` rate limits.
- **Alternatives considered:** In-memory cache only (lost on restart) or external database/Redis (too heavy).
- **Reason for selection:** Built-in SQLite requires zero extra dependencies, survives restarts, supports concurrent reader/writer access via `PRAGMA journal_mode=WAL`, and enables TTL expiry for negative/plain-only/instrumental entries.
- **Consequences:** Stale or low-quality synced cache hits persist across restarts unless rejected at read time (e.g., `_duration_is_plausible`) or manually cleared.
- **Date:** 2026-11-05 (`8ce5d3a`), WAL & TTLs added 2026-11-27 (`cb686ef`)
- **Status:** Accepted

---

## ADR-005: Transliteration Rather Than Translation

- **Decision:** Provide phonetic script transliteration into Latin script (e.g., Malayalam → Manglish, Hindi/Devanagari → Hinglish) alongside original lyrics, rather than translating lyrics into English.
- **Context:** Users listening to non-Latin songs often want to read and sing along with the original words in Latin characters rather than read semantic English translations that do not match timing or phrasing.
- **Alternatives considered:** Machine translation via external APIs or displaying only original non-Latin script.
- **Reason for selection:** Transliteration preserves line-by-line timing, phonetic sing-along readability, and offline zero-dependency speed via pure-Python rules (`core/transliterate.py`).
- **Consequences:** Each non-Latin script family requires explicit transliteration support (`BUG-002` highlights missing script coverage beyond Malayalam and Devanagari).
- **Date:** 2026-11-27 (`cb686ef`)
- **Status:** Accepted (scope expansion needed for additional scripts under `BUG-002`)

---

## ADR-006: `LYRICA_HOST` and `LYRICA_PORT` Overrides

- **Decision:** Allow configuring the local receiver bind address and `core/main.py` target URL via `LYRICA_HOST` (default `127.0.0.1`) and `LYRICA_PORT` (default `8765`), using `LYRICA_PORT=18765` when running alongside `mcp-zen`.
- **Context:** `mcp-zen` browser automation uses WebSocket port `8765` and HTTP port `8791`, colliding with Lyrica's default port `8765`.
- **Alternatives considered:** Permanently changing Lyrica's default port or failing when `8765` is busy.
- **Reason for selection:** Environment variable overrides keep default `8765` compatibility for existing extension/Noctalia configs while allowing isolated Python backend testing on `18765`.
- **Consequences:** Initially only `receiver.py` and `core/main.py` honored `LYRICA_HOST`/`LYRICA_PORT`; superseded and completed across all four runtime components in `ADR-008`.
- **Date:** 2026-11-27 (`cb686ef`)
- **Status:** Accepted (expanded in `ADR-008`)

---

## ADR-007: Lightweight Operation and Resource Efficiency

- **Decision:** Minimize external dependencies (`requirements.txt` contains only `dbus-next>=0.2.3`), use pure-Python rule-based transliteration, deduplicate IPC/stdout emissions, reuse a persistent D-Bus session connection (`core/player.py`), and run LRCLIB lookups off the main polling loop (`asyncio.to_thread` with cancellation).
- **Context:** Lyrica runs continuously in the background alongside a browser and desktop shell.
- **Alternatives considered:** Heavy NLP/transliteration packages, external HTTP frameworks (`fastapi`/`aiohttp`), or synchronous blocking lookups inside the poll loop.
- **Reason for selection:** Keeps installation tiny, avoids UI freezes during track skips or LRCLIB retries, and minimizes idle CPU/IPC churn.
- **Consequences:** Custom pure-Python logic (e.g., `core/transliterate.py`, `receiver.py`) must be carefully unit-tested as features expand.
- **Date:** 2026-11-27 (`cb686ef`)
- **Status:** Accepted

---

## ADR-008: Portable Configurable Loopback Backend URL Across All Components

- **Decision:** Standardize backend endpoint configuration across Python (`receiver.py`, `core/main.py`), the browser extension (`manifest.json`, `config.json`, `config.js`, `background.js`, `options.html`/`options.js`), and the Noctalia plugin (`plugin.toml`, `service.luau`, `widget.luau`) with `http://127.0.0.1:8765` as the default and strict loopback-only HTTP validation (`127.0.0.1`, `localhost`, and `::1` in Python).
- **Context:** Hardcoded `127.0.0.1:8765` URLs in the extension and Noctalia plugin prevented running the full end-to-end pipeline on an alternate port (e.g., `18765` alongside `mcp-zen` on `8765`).
- **Alternatives considered:**
  - *Native messaging host manifest*: Rejected because Firefox native messaging manifests require machine-specific absolute paths in user directories.
  - *Automatic port scanning / probing*: Rejected to avoid periodic polling overhead and accidental requests to unrelated local services (`mcp-zen` on `8765`).
  - *Single repo-relative config file*: Rejected because WebExtensions cannot read arbitrary filesystem paths and Noctalia materializes plugins outside the source tree.
- **Reason for selection:**
  - Python uses `LYRICA_URL` > `LYRICA_HOST`/`LYRICA_PORT` > portable XDG JSON (`$XDG_CONFIG_HOME/lyrica/config.json`) > `127.0.0.1:8765`.
  - The extension uses port-agnostic loopback permissions (`http://127.0.0.1/*`, `http://localhost/*`, `storage`) and loads `browser.storage.local` (editable via `options.html`) over bundled `config.json` once on startup with `browser.storage.onChanged` reactivity (zero polling).
  - Noctalia reads `LYRICA_URL` / `LYRICA_HOST`+`LYRICA_PORT` (`noctalia.getenv`) > `plugin.toml` `[[setting]]` `backend_url` (`noctalia.getConfig`) > `http://127.0.0.1:8765`, and `service.luau` publishes `lyrica_backend_url` via `noctalia.state` so `widget.luau` always uses the identical endpoint.
  - `GET /health` includes `"service": "lyrica"` and the bound `host`/`port` so clients can verify they are talking to Lyrica on demand.
- **Consequences:** Changing from the default `8765` to `18765` requires configuring the backend (`LYRICA_PORT=18765`) and setting the same URL in the extension Preferences / Noctalia plugin setting (or `noctalia.getenv`). No machine-specific paths or polling loops are introduced.
- **Date:** 2026-12-11 (`feat/permanent-installation`)
- **Status:** Accepted
