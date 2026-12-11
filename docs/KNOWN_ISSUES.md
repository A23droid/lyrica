# Known Issues

> **Policy:** Do **not** mark an issue `Resolved` until regression tests exist and the fix has been verified in the relevant live runtime. Do not introduce song-specific hardcoding or blind global sync offsets.

---

## Summary

| ID | Title | Priority | Status |
|---|---|---|---|
| `BUG-001` | Extension intermittently stops working | Critical | Resolved |
| `BUG-002` | Bhairava Anthem lyrics not in English script | High | Resolved |
| `BUG-003` | Echoes lyrics are not synchronized | High | Resolved |

---

## BUG-001: Extension intermittently stops working

- **ID:** `BUG-001`
- **Description:** The Firefox/Zen browser extension (`Lyrica Playback Bridge`) intermittently stops updating playback state, sometimes requiring manual extension reload/restart to resume working.
- **Expected behaviour:** Playback state continues streaming reliably across long sessions, pauses, tab switches, SPA navigations, and backend restarts without requiring manual extension reload.
- **Actual behaviour:** Updates stop arriving at the receiver/engine until the extension is manually restarted/reloaded.
- **Reproduction steps:**
  1. Load `lyrica-extension/extension/manifest.json` as a temporary add-on and play tracks on YouTube / YouTube Music.
  2. Observe extended usage across pauses, tab switches, SPA transitions, or receiver/backend restarts.
  3. Eventually `GET /state` stops updating and `core/main.py` falls back to `waiting_for_extension`.
- **Investigation findings:**
  - *Code inspection only (live reproduction pending):*
    - `lyrica-extension/extension/content.js` swallows `browser.runtime.sendMessage(...).catch(() => {})` errors silently and attaches video listeners only when `candidate !== video`; `readState()` returns `null` when `isMidNavigation` (`urlVideoId && linkVideoId && urlVideoId !== linkVideoId`) remains true or `!findVideo()`.
    - `lyrica-extension/extension/background.js` keeps `tabStates` in memory with `STALE_TAB_MS = 10_000` (while `core/main.py` enforces `EXTENSION_MAX_AGE = 8.0`). Background tab timer throttling while paused (`PAUSED_HEARTBEAT_MS = 2000`) or missed heartbeats could expire the tab or clear `ownerTabId`.
    - `background.js` `postPlayback()` returns `{ ok: false, error }` without logging, backoff, or recovery triggers when `receiver.py` restarts or temporarily fails.
    - Temporary add-on reloads or browser background lifecycle transitions may leave existing YouTube tabs without an active content-script/port connection.
- **Root cause:** Multiple lifecycle gaps combined to drop or wedge playback reporting:
  1. `background.js` had no startup/tab sync for already-open YouTube/YouTube Music tabs, no keepalive pull to wake background-throttled `content.js` tabs before `STALE_TAB_MS` (`10s`) / `EXTENSION_MAX_AGE` (`8s`), no `AbortController` timeout on `fetch`, and rejected messages when `sender.url` lagged behind `history.pushState` (`payload.pageUrl`).
  2. `content.js` did not check `video.isConnected` when `<video>` elements were detached, could wedge `isMidNavigation` indefinitely when `a.ytp-title-link` disagreed with `location.href`, and updated `lastSignature` before `sendMessage` succeeded (swallowing failures).
- **Files affected:**
  - `lyrica-extension/extension/content.js`
  - `lyrica-extension/extension/background.js`
  - `tests/test_extension_reliability.py`
- **Fix:**
  - `content.js`: Added idempotent re-injection cleanup (`window.__lyricaBridgeCleanup`), extension context invalidation cleanup, `video.isConnected` detachment recovery, bounded `MID_NAV_MAX_WAIT_MS` (`1500ms`) convergence window, adaptive polling (`150ms` playing / `1000ms` paused), `LYRICA_REQUEST_STATE` handler, and signature rollback on `sendMessage` rejection/ignore.
  - `background.js`: Added startup/install/tab-update/tab-activation YouTube tab sync (`pingOrInjectTab`), conditional keepalive (`KEEPALIVE_INTERVAL_MS = 2500ms`, stopped when `tabStates.size === 0`) to pull fresh state from paused/throttled tabs and recover after receiver restarts, `POST_TIMEOUT_MS = 2000ms` `AbortController` timeout + sequence tracking, and `payload.pageUrl`-based navigation consistency validation.
- **Regression tests:** `tests/test_extension_reliability.py` (`test_background_recovery_keepalive_and_spa_navigation`, `test_content_script_detached_video_midnav_timeout_and_send_retry`).
- **Live verification:** Verified on `LYRICA_PORT=18765` in headless Firefox via WebDriver BiDi: auto-injected into an already-open YouTube tab, automatically recovered `GET /state` after terminating and restarting `receiver.py` without reloading the extension, and updated `videoId` across navigation.
- **Remaining limitations:** Temporary Firefox/Zen add-ons still unload on browser restart until permanent/signed installation is implemented.
- **Status:** `Resolved`

---

## BUG-002: Bhairava Anthem lyrics not in English script

- **ID:** `BUG-002`
- **Description:** When playing *Bhairava Anthem*, lyrics display in non-Latin script instead of readable Latin/English script transliteration.
- **Expected behaviour:** Original-language lyrics are transliterated into readable Latin script (romanized pronunciation — **not** translated into English).
- **Actual behaviour:** Non-Latin script lyrics are displayed without Latin transliteration.
- **Reproduction steps:**
  1. Play *Bhairava Anthem* on YouTube / YouTube Music with Lyrica running.
  2. Observe lyrics output in `GET /lyrics-state` and Noctalia widget/panel.
- **Investigation findings:**
  - *Code inspection only (live LRCLIB / playback check pending):*
    - `core/transliterate.py` currently implements `detect_script()` and `romanize_text()` **only** for Malayalam (`\u0D00-\u0D7F`) and Hindi/Devanagari (`\u0900-\u097F`).
    - Any other non-Latin script (for example Telugu `\u0C00-\u0C7F`, Kannada, Tamil, Gurmukhi/Punjabi, etc.) causes `detect_script()` to return `"latin"`, so `core/main.py` (`_prepare_romanization()` and plain-lyrics handling) skips transliteration and emits `romanized_* = null`.
    - Need to inspect actual LRCLIB metadata/lyrics returned for *Bhairava Anthem*, script(s) present, `lyrica.db` cache behavior, and Noctalia `widget.luau` / `panel.luau` rendering without hardcoding any song-specific rule.
- **Root cause:** Live inspection of `lyrica.db` and LRCLIB showed *Bhairava Anthem* entries contain mixed Indic scripts—Tamil (`\u0B80-\u0BFF`), Gurmukhi/Punjabi (`\u0A00-\u0A7F`), Telugu (`\u0C00-\u0C7F`), and Devanagari (`\u0900-\u097F`)—whereas `core/transliterate.py` only implemented Malayalam and Devanagari, and `core/main.py` only triggered transliteration when `script in ("malayalam", "hindi", "mixed")`.
- **Files affected:**
  - `core/transliterate.py`
  - `core/main.py`
  - `tests/test_transliterate.py`
- **Fix:**
  - `core/transliterate.py`: Added pure-Python phonetic Latin transliteration for Tamil (contextual stop voicing, pulli, nasal-stop clusters), Gurmukhi/Punjabi (addak gemination, schwa deletion, `iy` glide), and a shared table-driven Indic abugida transliterator for Telugu, Kannada, Bengali, Gujarati, and Oriya; updated `detect_script()` and `romanize_text()` to handle single and mixed scripts cleanly without translating.
  - `core/main.py`: Triggered romanization whenever `script != "latin"` for both synced and plain lyrics.
- **Regression tests:** `tests/test_transliterate.py` (`test_detect_script`, `test_tamil_punjabi_telugu_and_mixed_transliteration`).
- **Live verification:** Verified via live `receiver.py` + `core.main` + LRCLIB on port `18765` for *Bhairava Anthem* (`Diljit Dosanjh`, `178s`): `GET /lyrics-state` emitted `script: "mixed"`, `current_lyric: "ਮੇਰੀ ਮਿਜਾਜਣ ਅੱਖੀਆਂ"`, `romanized_current_lyric: "meri mijaajan akkhiyaan"`.
- **Remaining limitations:** Non-Indic non-Latin scripts (e.g., Japanese, Korean, Cyrillic, Arabic) remain untransliterated unless added later.
- **Status:** `Resolved`

---

## BUG-003: Echoes lyrics are not synchronized

- **ID:** `BUG-003`
- **Description:** When playing *Echoes*, lyrics appear in Lyrica but do not stay synchronized with audio playback.
- **Expected behaviour:** Displayed lyrics align accurately with the active audio position across playback, seeks, and rate changes, using the matching recording/version timestamps.
- **Actual behaviour:** Lyrics appear out of sync with playback.
- **Reproduction steps:**
  1. Play *Echoes* on YouTube / YouTube Music with Lyrica running.
  2. Compare active `current_lyric` in Noctalia / `/lyrics-state` against actual sung vocals during playback and after seeking.
- **Investigation findings:**
  - *Code inspection only (live LRCLIB / playback check pending):*
    - Candidate selection in `core/lyrics.py`: `_duration_is_plausible()` allows `max(45.0, 0.40 * duration_seconds)` difference. For a long track (~23 minutes / ~1400s for Pink Floyd's *Echoes*), a `40%` tolerance exceeds `9 minutes`, meaning shortened edits, live recordings, or remasters with different intros/durations can still pass acceptance and ranking.
    - Cached entries in `lyrica.db` for synced tracks currently have no TTL and are reused as long as `_duration_is_plausible()` passes.
    - Also need to check: LRC source timestamps on LRCLIB, `[offset:+/-ms]` handling in `core/sync.py` (currently subtracts `offset_seconds` from `raw_time`), `compute_effective_position()` drift compensation in `core/main.py`, `content.js` `timeBucket` throttling vs `seeking`/`seeked` events, and `playbackRate` handling.
    - Do **not** apply a blind global offset.
- **Root cause:** Live inspection of `lyrica.db` and LRCLIB revealed three compounding issues for multi-version long tracks like Pink Floyd's *Echoes*:
  1. LRCLIB returns corrupted compilation entries at index 0 (`Echoes (Echoes)`, `2008 Greatest Hits`, `dur=1412.0`) carrying the shortened `16:31` edit's timestamps (`[01:59.96]..[14:23.10]`) instead of the `23:32` *Meddle* timestamps (`[02:57.66]..[19:52.17]`). Because `similarity()` stripped `(Echoes)` and `rank_candidate()` saturated at `1.0` (`0.45 + 0.35 + 0.20 + 0.10 = 1.10 -> 1.0`), the first corrupted entry tied at `1.0` and beat all clean `Meddle` entries.
  2. `_duration_is_plausible()` allowed `max(45.0, 0.40 * duration_seconds)` (~`565s` on a `1412s` track), failing to separate the `991s` compilation edit from the `1412s` album version, and `make_cache_key()` ignored duration buckets.
  3. `core/main.py` did not pass available `mediaAlbum` / MPRIS `album` metadata to `get_lyrics()`.
- **Files affected:**
  - `core/lyrics.py`
  - `core/main.py`
  - `tests/test_lyrics_and_cache.py`
- **Fix:**
  - `core/lyrics.py`: Normalized `rank_candidate()` weights so scores do not saturate prematurely, added `raw_title_fidelity`, smooth duration scoring, optional `album` matching, synced-span overrun penalty, and majority timestamp-span consensus (`_consensus_candidate_ids`); tightened `_duration_is_plausible()` to `max(30.0, min(90.0, 0.15 * duration_seconds))`; added duration-bucketed cache keys (`make_cache_key(..., duration_seconds=...)`) and `CACHE_SCHEMA_VERSION = 2` so stale v1 cache entries refresh automatically.
  - `core/main.py`: Passed `mediaAlbum` / MPRIS `album` to `get_lyrics()`.
- **Regression tests:** `tests/test_lyrics_and_cache.py` (`test_consensus_and_clean_title_beat_mismatched_first_candidate`).
- **Live verification:** Verified against live LRCLIB (`1412s` *Meddle* and `991s` compilation edit) and via live `receiver.py` + `core.main` on port `18765`: at `180.0s` emitted `"Overhead the albatross"` (`singing`), at `600.0s` emitted `instrumental`, and at `1193.0s` emitted `"Callin' you across the sky"` (`singing`).
- **Remaining limitations:** If LRCLIB only has one mismatched LRC entry with no consensus alternative for a given duration, synchronization still depends on upstream LRCLIB timing quality.
- **Status:** `Resolved`
