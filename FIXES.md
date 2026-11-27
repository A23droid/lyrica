# Integration & Reliability Fixes

## v1 Integration Fixes
- Standardized Python imports on the `core` package; launch with `python -m core.main`.
- Removed the hardcoded Avicii demonstration from the lyrics module CLI.
- Added browser-captured YouTube Music title and artist metadata.
- Added MPRIS matching by video ID with a safe single-player fallback.
- Let the engine use browser metadata when MPRIS metadata is absent.
- Standardized the lyrics state key to `current_lyric` across Python and Noctalia.
- Added previous/current/next lyric context for the karaoke panel.
- Implemented delayed single-click handling so double-click takes priority.
- Implemented Noctalia right-click play/pause through a loopback control endpoint and MPRIS.
- Added setup instructions and synchronization / Unicode normalization tests.

## Reliability & Feature Improvements (`fix/reliability-improvements`)
- **Extension track-change & multi-tab fixes** (`lyrica-extension/extension/content.js`, `background.js`):
  - Extract `videoId` from `a.ytp-title-link`, `ytd-watch-flexy[video-id]`, `<link rel="canonical">`, and `location.href` (`?v=`, `/shorts/`, `/embed/`, `/live/`) so YouTube Music mini-player playback on `https://music.youtube.com/` retains its `videoId`.
  - Detect mid-navigation SPA mismatches (`urlVideoId !== linkVideoId`), listen to `yt-navigate-finish`/`popstate`/`hashchange`, debounce `MutationObserver`, and read `navigator.mediaSession` + YouTube channel selectors as fallbacks.
  - Detect YouTube ads (`adPlaying`) and mute/volume state.
  - Keep paused owner tabs alive in `background.js` (so pausing no longer wipes lyrics after 5 seconds), arbitrate multiple tabs by audible playback > playback > YouTube Music origin > active tab, and notify immediately on `tabs.onRemoved`.
- **Lyric-video metadata parser** (`core/metadata.py`):
  - Strip noise tags (`(Lyrics Video)`, `(Official Audio)`, `(Animation)`, etc.) and `- Topic` suffixes, detect upload/lyric channels (`DREAM LYRICS`, `Lyrixa`, etc.), split `Artist - Title` / `feat.` credits, and generate ordered LRCLIB fallback queries.
- **LRCLIB matching, duration sanity, instrumental & non-blocking recovery** (`core/lyrics.py`, `core/cache.py`, `core/main.py`):
  - Clamp `rank_candidate` to `[0.0, 1.0]`, enforce minimum match quality, and reject severe duration mismatches (e.g. 2s snippets vs full tracks), automatically bypassing stale bad cache entries.
  - Support LRCLIB `instrumental: true` tracks and instrumental break markers (`lyric_status = "instrumental"`).
  - Run LRCLIB lookups asynchronously with generation cancellation so `current_time`, `paused`, and track skips never freeze during retries or 429 rate-limit cooldowns.
  - Add SQLite WAL mode and TTL metadata for plain-only, instrumental, and negative-cache entries.
- **Synchronization drift & LRC parsing** (`core/sync.py`, `core/main.py`, `core/player.py`):
  - Compensate playback position using `(time.time() - serverReceivedAt) * playbackRate` while playing.
  - Support LRC `[offset:+/-ms]` headers and strip inline `<mm:ss.xx>` enhanced-LRC tags.
  - Reuse persistent D-Bus session bus connection in `core/player.py` and expand URL video ID extraction.
- **Multilingual romanization** (`core/transliterate.py`, `core/main.py`):
  - Pure-Python Malayalam → Manglish and Hindi/Devanagari → Hinglish transliteration, exposed via `script`, `romanized_previous_lyric`, `romanized_current_lyric`, `romanized_next_lyric`, and `romanized_lyrics`.
- **Receiver & Noctalia plugin reliability** (`lyrica-extension/python/receiver.py`, `noctalia-plugin/`):
  - Make host/port configurable via `LYRICA_HOST` / `LYRICA_PORT` (default `127.0.0.1:8765`), validate `Content-Length`, add `GET /health`.
  - Update `service.luau`, `widget.luau`, and `panel.luau` with request-timeout recovery, stale-state clearing, Manglish/Hinglish toggle, instrumental/unsynced/paused rendering, and right-click `/control` play/pause.
