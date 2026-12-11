# Known Issues

> **Policy:** Do **not** mark an issue `Resolved` until regression tests exist and the fix has been verified in the relevant live runtime. Do not introduce song-specific hardcoding or blind global sync offsets.

---

## Summary

| ID | Title | Priority | Status |
|---|---|---|---|
| `BUG-001` | Extension intermittently stops working | Critical | Open |
| `BUG-002` | Bhairava Anthem lyrics not in English script | High | Open |
| `BUG-003` | Echoes lyrics are not synchronized | High | Open |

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
- **Root cause:** Under investigation.
- **Files affected:**
  - `lyrica-extension/extension/manifest.json`
  - `lyrica-extension/extension/content.js`
  - `lyrica-extension/extension/background.js`
  - `lyrica-extension/python/receiver.py` (if reconnection/health interaction is involved)
  - `core/main.py` (stale state timeout interaction)
- **Fix:** Not yet implemented.
- **Regression tests:** Pending.
- **Live verification:** Pending.
- **Remaining limitations:** Temporary Firefox/Zen add-ons still unload on browser restart until permanent/signed installation is implemented.
- **Status:** `Open`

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
- **Root cause:** Under investigation (observed gap: `core/transliterate.py` only covers Malayalam and Devanagari).
- **Files affected:**
  - `core/transliterate.py`
  - `core/main.py`
  - `core/lyrics.py` / `core/metadata.py` / `core/cache.py` (depending on matched LRCLIB entry)
  - `noctalia-plugin/widget.luau` / `noctalia-plugin/panel.luau` (if rendering/toggle behavior is affected)
- **Fix:** Not yet implemented.
- **Regression tests:** Pending.
- **Live verification:** Pending.
- **Remaining limitations:** TBD after generalized script transliteration support is designed and tested.
- **Status:** `Open`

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
- **Root cause:** Under investigation.
- **Files affected:**
  - `core/lyrics.py`
  - `core/cache.py`
  - `core/sync.py`
  - `core/main.py`
  - `lyrica-extension/extension/content.js` (if position reporting/seek handling contributes)
- **Fix:** Not yet implemented.
- **Regression tests:** Pending.
- **Live verification:** Pending.
- **Remaining limitations:** TBD after diagnosing recording mismatch vs timestamp/offset/playback handling.
- **Status:** `Open`
