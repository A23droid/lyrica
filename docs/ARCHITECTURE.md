# Technical Architecture

This document describes Lyrica's **actual implementation** as verified against the source code at checkpoint `cb686ef`.

---

## 1. High-Level Component & Data Flow

```mermaid
flowchart LR
    YT["YouTube / YouTube Music (video, DOM, MediaSession)"]
    CS["content.js (DOM + media event sampler)"]
    BG["background.js (multi-tab arbitration)"]
    RX["receiver.py (HTTP IPC + /control MPRIS, default 127.0.0.1:8765)"]
    ENG["core/main.py (20 Hz loop, drift comp, state)"]
    META["core/metadata.py (title/artist parser)"]
    LYR["core/lyrics.py (LRCLIB search + ranking)"]
    DB[("lyrica.db (SQLite WAL cache)")]
    TR["core/transliterate.py (Manglish / Hinglish)"]
    SYNC["core/sync.py (LRC parser + bisect_right)"]
    MPRIS["core/player.py (D-Bus MPRIS metadata)"]
    NOC_S["noctalia-plugin/service.luau (100ms poller)"]
    NOC_UI["widget.luau and panel.luau (desktop bar + karaoke)"]

    YT --> CS --> BG -->|"POST /playback"| RX
    RX -->|"GET /state"| ENG
    MPRIS <-->|"Session D-Bus"| ENG
    ENG --> META --> LYR
    LYR <--> DB
    LYR -->|"HTTPS GET"| LRCLIB["lrclib.net/api/search"]
    ENG --> SYNC
    ENG --> TR
    ENG -->|"POST /lyrics"| RX
    RX -->|"GET /lyrics-state"| NOC_S --> NOC_UI
    NOC_UI -->|"POST /control (right-click)"| RX
```

---

## 2. Components

### 2.1 Browser Extension (`lyrica-extension/extension/`)

- **Manifest (`manifest.json`)**: Firefox/Zen Manifest V2 (`gecko.id = "lyrica-playback-bridge@local"`, version `0.1.0`) with `"persistent": true` background script and permissions for `http://127.0.0.1:8765/*`, `https://www.youtube.com/*`, and `https://music.youtube.com/*`.
- **Content script (`content.js`)**:
  - Injected at `document_idle` (`all_frames: false`) on YouTube and YouTube Music.
  - Locates `video.html5-main-video` (fallback `video`) and attaches passive listeners (`loadedmetadata`, `loadeddata`, `play`, `playing`, `pause`, `seeking`, `seeked`, `ratechange`, `durationchange`, `volumechange`, `ended`, `emptied`, and `timeupdate`).
  - Polls every `100 ms` (`SEND_INTERVAL_MS`), observes DOM mutations with an `80 ms` debounce, and hooks SPA navigation events (`yt-navigate-finish`, `popstate`, `hashchange` with follow-up checks at `250 ms` and `800 ms`).
  - Resolves `videoId` from `location.href` (`?v=`, `/shorts/`, `/embed/`, `/live/`), falling back to `a.ytp-title-link`, `ytd-watch-flexy[video-id]`, and `<link rel="canonical">` so YouTube Music's mini-player retains its `videoId`. Suppresses snapshots mid-navigation when `urlVideoId !== linkVideoId`.
  - Extracts `mediaTitle` (YouTube Music player bar → YouTube watch heading → `navigator.mediaSession` → `document.title`, stripping branding and generic strings), `mediaArtist` (channel/artist links → byline first segment → watch owner channel → `mediaSession`), `mediaAlbum`, `adPlaying` (`.ad-showing` / `.ad-interrupting`), `muted`, `volume`, `playbackRate`, and `readyState`.
  - Deduplicates unchanged coarse-bucket payloads up to `400 ms` while playing (`PLAYING_HEARTBEAT_MS`) and `2000 ms` while paused (`PAUSED_HEARTBEAT_MS`), sending `LYRICA_PLAYBACK` messages via `browser.runtime.sendMessage(...).catch(() => {})`.
- **Background relay (`background.js`)**:
  - Maintains an in-memory `tabStates` map keyed by `tabId` and an `ownerTabId`.
  - Rejects stale navigation snapshots where `sender.url` has `?v=` differing from `payload.videoId`.
  - Prunes entries older than `10_000 ms` (`STALE_TAB_MS`) and scores candidate tabs to pick a single owner:
    - Audible non-ad playback: `+10000`
    - Non-audible playback: `+5000`
    - Loaded non-ended media: `+1000`
    - Browser `tab.audible`: `+2000`
    - `music.youtube.com` origin: `+500`
    - Current `ownerTabId` hysteresis: `+300`
    - Active tab: `+100`
    - Ad playing penalty: `-4000`
    - Freshness tie-breaker: `0..10`
  - Forwards only the selected owner tab's state to `http://127.0.0.1:8765/playback` using `Content-Type: text/plain;charset=UTF-8` and `cache: "no-store"`.
  - Listens to `browser.tabs.onRemoved`; if the owner tab closes, immediately fails over to the next highest-scoring tab or posts `{ currentTime: 0, paused: true, ended: true, tabClosed: true, pageUrl: "" }`.

### 2.2 Local HTTP Receiver (`lyrica-extension/python/receiver.py`)

- Runs `ThreadingHTTPServer` bound to `(HOST, PORT)` from `LYRICA_HOST` (default `127.0.0.1`) and `LYRICA_PORT` (default `8765`).
- Stores `_latest_state` (playback) and `_latest_lyrics_state` (processed lyrics) in memory guarded by `_state_lock`, stamping `serverReceivedAt = time.time()` on `POST /playback` and `POST /lyrics`.
- Validates `Content-Length` as a positive integer `<= 256_000` bytes and requires `dict` JSON bodies.
- Restricts `Access-Control-Allow-Origin` to origins starting with `moz-extension://`.
- Handles `POST /control` (`{"action": "play_pause", "video_id": ...}`) by invoking `asyncio.run(toggle_play_pause(video_id))`, which queries session D-Bus `org.mpris.MediaPlayer2.*` players, matches by `xesam:url` video ID (or falls back to the sole active player), and calls `PlayPause()`.

### 2.3 Python Core Engine (`core/main.py`)

- Launched via `python -m core.main`.
- Polls `GET /state` every `0.05 s` (`POLL_INTERVAL = 0.05`). Considers extension state stale/absent if missing, `tabClosed` is truthy, or `time.time() - serverReceivedAt > 8.0` (`EXTENSION_MAX_AGE`).
- Refreshes MPRIS players via `core/player.py` every `1.0 s` (`METADATA_INTERVAL`) or immediately when `videoId` changes.
- `match_player()` matches an MPRIS entry by `video_id`, or allows a single-player fallback only when both the extension state and sole MPRIS player lack a `video_id` (e.g., YouTube Music home mini-player).
- `resolve_metadata()` prioritizes cleaned browser DOM title/artists, falling back to MPRIS metadata and `mpris:length`, then runs `parse_track_metadata()`.
- Track changes (`(video_id, title, tuple(artists))`) cancel any in-flight `lookup_task` via both `asyncio.Task.cancel()` and a `threading.Event`, increment `lookup_generation`, and spawn an async background `asyncio.to_thread(get_lyrics, ...)` lookup so position polling and pause/seek updates never block.
- `compute_effective_position()` compensates for IPC delay when playing (not paused, not ended, not `adPlaying`):
  ```text
  effective_pos = min(duration, currentTime + min(max(0.0, now - serverReceivedAt), 1.5) * playbackRate)
  ```
- Emits deduped JSON state to stdout (on summary key change) and `POST /lyrics` (on any serialized change) across statuses: `waiting_for_extension`, `playback_ended`, `metadata_unavailable`, `ad_playing`, `loading_lyrics`, `lyrics_not_found`, `instrumental`, `plain_lyrics_only`, `success`, and `error`.

### 2.4 Metadata Processing (`core/metadata.py`)

- `clean_track_title()` / `clean_artist_name()`: Strips `| YouTube`, `- YouTube Music`, and `- Topic` suffixes.
- `strip_noise_tags()`: Iteratively strips bracketed/trailing noise (`(Lyrics Video)`, `(Official Audio)`, `(Animation)`, `(4K Remastered)`, `(From "...")`, `| Official Music Video`, etc.).
- `is_noise_artist()`: Flags lyric/upload/label channels (e.g., `DREAM LYRICS`, `Lyrixa`, `Vevo`, `T-Series`, `Sony Music`, `Official`, etc.) so `Artist - Title` parsing extracts the real performer instead of keeping the channel name.
- `extract_featured_artists()`: Extracts `feat.` / `ft.` / `featuring` credits.
- `build_search_candidates()`: Generates deduplicated `(title, artists)` query pairs in priority order, including `Song - Movie/Subtitle` splits, stripped parentheticals, and artist-less fallbacks.

### 2.5 Lyrics Retrieval & LRCLIB Integration (`core/lyrics.py`)

- Queries `https://lrclib.net/api/search` with `User-Agent: Lyrica/0.2.0 (Noctalia Lyrics Plugin)` and a `6 s` timeout.
- Retries transient HTTP errors (`429, 500, 502, 503, 504`) and network/timeout errors up to `MAX_RETRIES = 3` using cancelable backoff (`_sleep_cancelable`). Respects `Retry-After` and enforces a module-level `_rate_limit_until` cooldown (capped at `60 s`) on `429`.
- Runs up to `MAX_SEARCH_QUERIES = 4` HTTP requests per lookup: structured `track_name` (+ `artist_name`), a broad `q` search on the first query, and subsequent fallback candidates until a synced or instrumental match reaches score `>= 0.70`.
- `_duration_is_plausible()` rejects `< 15 s` candidates when track duration `>= 30 s`, and requires `abs(track_dur - cand_dur) <= max(45.0, 0.40 * track_dur)`.
- `is_candidate_acceptable()` checks duration plausibility, title similarity (`>= 0.48` or substring containment for queries `>= 4` chars), and artist similarity (`>= 0.32` unless title similarity `>= 0.85` or artist is flagged as noise).
- `rank_candidate()` computes a clamped score in `[0.0, 1.0]`:
  `0.45 * title_score + 0.35 * artist_score + 0.20 * duration_score + 0.10 (if synced) - 0.55 (if implausible duration)`.
- Also provides a standalone CLI (`python -m core.lyrics "<title>" [--artist ...] [--duration ...]`).

### 2.6 SQLite Caching (`core/cache.py` & `core/lyrics.py`)

- Database file: `<repo_root>/lyrica.db` (`DB_PATH`).
- Enables `PRAGMA journal_mode=WAL` once per resolved path and stores JSON blobs in `lyrics(cache_key TEXT PRIMARY KEY, data TEXT NOT NULL)`.
- Cache keys are SHA-256 hashes of `"{normalized_title}|{normalized_artists}"`, checked across primary parsed, raw, and fallback search keys.
- TTL policy enforced on read (`cachedAt` + `ttlSeconds`):
  - Synced lyrics: no TTL (persisted indefinitely unless duration check rejects a stale bad entry).
  - Instrumental tracks: `7 days` (`INSTRUMENTAL_TTL_SECONDS`).
  - Plain-only lyrics: `24 hours` (`PLAIN_RETRY_TTL_SECONDS`, returned only as fallback if live search finds nothing better).
  - Negative cache (`{"notFound": true}`): `30 minutes` (`NOT_FOUND_TTL_SECONDS`, only saved when API calls did not fail and were not canceled).

### 2.7 Transliteration (`core/transliterate.py`)

- Pure-Python regex + rule-based transliterator with zero external dependencies.
- `detect_script()` checks Unicode blocks:
  - Malayalam (`\u0D00`–`\u0D7F`) → `"malayalam"`
  - Devanagari (`\u0900`–`\u097F`) → `"hindi"`
  - Both → `"mixed"`
  - Neither → `"latin"`
- `romanize_text()` converts Malayalam tokens to phonetic Manglish (handling chillu letters, conjunct clusters, contextual intervocalic/final `ട` → `d`, and word-final chandrakkala → `u`) and Devanagari tokens to Hinglish (handling nukta consonants, conjuncts, medial/final Hindi schwa deletion, and natural final `ा`/`ी` vowels). Other scripts and Latin text are passed through unchanged.
- `core/main.py` only invokes `romanize_text()` when `script in ("malayalam", "hindi", "mixed")`.

### 2.8 Synchronization Engine (`core/sync.py`)

- `parse_lrc_offset_ms()` reads `[offset:+/-ms]` headers; positive offsets shift timestamps earlier (`max(0.0, raw_time - offset_seconds)`).
- `parse_synced_lyrics()` parses `[mm:ss.xx]` / `[mm:ss,xxx]` tags (including multi-timestamp lines), strips inline enhanced-LRC `<mm:ss.xx>` word tags, and sorts lines by time.
- `is_instrumental_line()` identifies empty/symbol-only lines (`♪`, `♫`, `-`, etc.) and `[Instrumental]` / `(Instrumental Break)` markers.
- `get_current_index()` uses `bisect_right` for `O(log N)` active-line lookup; `get_lyric_context()` returns `previous_lyric`, `current_lyric`, and `next_lyric`.

### 2.9 Playback / MPRIS Integration (`core/player.py`)

- Uses `dbus_next.aio.MessageBus(BusType.SESSION)` with a persistent module-level `_bus` protected by `_bus_lock` and one automatic reconnect retry on failure.
- Enumerates `org.mpris.MediaPlayer2.*` names whose `PlaybackStatus` is `"Playing"` or `"Paused"`, extracting `xesam:title`, `xesam:artist`, `xesam:album`, `xesam:url`, `mpris:length` (`duration_us`), and parsed `video_id`.

### 2.10 Noctalia Plugin (`noctalia-plugin/`)

- **`plugin.toml`**: `id = "lyrica-dev/lyrica"`, `plugin_api = 14`, defines `service` (`service.luau`), `karaoke` panel (`panel.luau`, `520x420`, attached, `open_near_click = true`), and `widget` (`widget.luau`).
- **`service.luau`**: Polls `http://127.0.0.1:8765/lyrics-state` every `100 ms` with in-flight guard (`REQUEST_TIMEOUT_SEC = 3`). Clears `lyrica_state` after `5` consecutive HTTP failures and writes diagnostic strings to `lyrica_debug`.
- **`widget.luau`**: Watches `lyrica_state`. Displays `romanized_current_lyric` (default `"romanized"` mode when available), original `current_lyric`, or track title; handles `paused` (`⏸ `), `instrumental` (`♪ Instrumental · ...`), `before_first_lyric`, `ad_playing`, `loading_lyrics`, `plain_lyrics_only`, and `lyrics_not_found`. Left-click (`onClick`) cycles `romanized` → `original` → `title`. Right-click (`onRightClick`) sends `POST http://127.0.0.1:8765/control` with `{"action": "play_pause", "video_id": ...}`.
- **`panel.luau`**: Renders `LYRICA` header, track, artist, `previous_lyric`, `current_lyric`, `romanized_current_lyric` (when non-empty and distinct), `next_lyric`, and `Status: <status> [(paused)] [· <script>]`, plus up to 10 lines for `plain_lyrics_only` (preferring `romanized_lyrics`).

---

## 3. HTTP Endpoints & Payload Structures

All endpoints are served by `lyrica-extension/python/receiver.py` on `http://<LYRICA_HOST>:<LYRICA_PORT>` (default `http://127.0.0.1:8765`).

| Method | Path | Caller | Purpose |
|---|---|---|---|
| `GET` | `/health` | Diagnostics / scripts | Returns `{"ok": true, "port": <int>}` |
| `POST` | `/playback` | `background.js` | Stores latest browser playback snapshot + `serverReceivedAt` |
| `GET` | `/state` | `core/main.py`, `curl` | Returns `{"state": <playback_dict \| null>}` |
| `POST` | `/lyrics` | `core/main.py` | Stores latest processed lyrics state + `serverReceivedAt` |
| `GET` | `/lyrics-state` | `noctalia-plugin/service.luau` | Returns `{"state": <lyrics_dict \| null>}` |
| `POST` | `/control` | `noctalia-plugin/widget.luau` | Triggers MPRIS `PlayPause()` (`{"action": "play_pause", "video_id": ...}`) |
| `OPTIONS` | `*` | Browser preflight | Returns `204` with `moz-extension://` CORS headers |

### `POST /playback` Payload (Extension → Receiver)

Required fields enforced by `receiver.py`: `currentTime` (number), `paused` (bool), `pageUrl` (string). Typical payload sent by `content.js` + `background.js`:

```json
{
  "source": "lyrica-webextension",
  "hostname": "music.youtube.com",
  "pageUrl": "https://music.youtube.com/watch?v=...",
  "pageTitle": "Track - YouTube Music",
  "videoId": "dQw4w9WgXcQ",
  "mediaTitle": "Track Name",
  "mediaArtist": ["Artist Name"],
  "mediaAlbum": "Album Name",
  "currentTime": 42.15,
  "duration": 212.0,
  "paused": false,
  "ended": false,
  "muted": false,
  "volume": 1.0,
  "adPlaying": false,
  "playbackRate": 1.0,
  "readyState": 4,
  "capturedAt": 1700000000000,
  "tabId": 12,
  "tabActive": true,
  "tabUrl": "https://music.youtube.com/watch?v=...",
  "receivedAt": 1700000000005
}
```
On owner tab close without replacement, `background.js` sends `{ "currentTime": 0, "paused": true, "ended": true, "tabClosed": true, "pageUrl": "", "receivedAt": ... }`.

### `POST /lyrics` & `GET /lyrics-state` Payload (Engine → Receiver → Noctalia)

When `status == "success"`:

```json
{
  "status": "success",
  "lyric_status": "singing",
  "previous_lyric": "...",
  "current_lyric": "...",
  "next_lyric": "...",
  "romanized_previous_lyric": null,
  "romanized_current_lyric": null,
  "romanized_next_lyric": null,
  "track": "Track Name",
  "artist": ["Artist Name"],
  "video_id": "dQw4w9WgXcQ",
  "paused": false,
  "current_time": 42.185,
  "duration": 212.0,
  "script": "latin",
  "serverReceivedAt": 1700000000.123
}
```
Other `status` values include `"waiting_for_extension"`, `"playback_ended"`, `"metadata_unavailable"`, `"ad_playing"`, `"loading_lyrics"`, `"lyrics_not_found"`, `"instrumental"` (`lyric_status: "instrumental"`), `"plain_lyrics_only"` (includes `lyrics` and `romanized_lyrics`), and `"error"` (includes `error`).

---

## 4. Ports, Environment Variables, and Dependencies

| Variable / Port | Default / Value | Scope & Notes |
|---|---|---|
| `LYRICA_HOST` | `127.0.0.1` | Read by `receiver.py` and `core/main.py` |
| `LYRICA_PORT` | `8765` | Read by `receiver.py` and `core/main.py` |
| `mcp-zen` WebSocket | `8765` | External browser-automation MCP server |
| `mcp-zen` HTTP | `8791` | External browser-automation MCP server |
| Alternate Lyrica port | `18765` | Use `LYRICA_PORT=18765` when running Lyrica alongside `mcp-zen` |

> [!WARNING]
> **Hardcoded `8765` in Extension and Noctalia Clients:** While `receiver.py` and `core/main.py` honor `LYRICA_HOST` and `LYRICA_PORT`, the browser extension (`lyrica-extension/extension/manifest.json`, `background.js`) and Noctalia plugin (`noctalia-plugin/service.luau`, `widget.luau`) currently hardcode `http://127.0.0.1:8765`. Overriding `LYRICA_PORT=18765` isolates the Python receiver + engine from `mcp-zen`, but the extension and Noctalia plugin will not reach port `18765` unless updated or proxied.

### Dependencies
- **Python packages (`requirements.txt`)**: `dbus-next>=0.2.3` (runtime Python environment verified with Python `3.14.7`; `README.md` specifies Python 3.11+).
- **Optional manual script dependency**: `websockets` is imported by `tests/test_bidi.py` (standalone manual BiDi smoke script, not part of `requirements.txt` or `unittest discover`).
- **External service**: `https://lrclib.net/api/search` over HTTPS.
- **Desktop runtime**: Linux session D-Bus (`org.freedesktop.DBus`, `org.mpris.MediaPlayer2.*`), Firefox or Zen Browser (WebExtensions MV2), Noctalia (`plugin_api = 14`).
