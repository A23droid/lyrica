# Lyrica Playback Bridge (prototype 0.1.0)

A small Firefox/Zen WebExtension for YouTube and YouTube Music. It reads the
HTML5 `<video>` element and sends playback state to a local Python receiver.
It does not fetch lyrics, access account credentials, or send data to a cloud
service.

## Contents

- `extension/manifest.json` — Firefox-compatible Manifest V2 extension manifest.
- `extension/content.js` — observes YouTube / YouTube Music video playback.
- `extension/background.js` — relays updates to localhost from extension context.
- `python/receiver.py` — local-only HTTP receiver exposing `GET /state`.

## 1. Start the receiver

From this extracted folder:

```bash
python3 python/receiver.py
```

It binds only to `127.0.0.1:8765`.

## 2. Load the extension in Zen

1. Open `about:debugging#/runtime/this-firefox` in Zen.
2. Choose **This Firefox**.
3. Choose **Load Temporary Add-on...**.
4. Select `extension/manifest.json` from this folder.
5. Open or reload `https://music.youtube.com` or `https://www.youtube.com`.
6. Start playback.

Temporary add-ons are removed when the browser closes; load it again after restarting Zen.

## 3. Verify playback state

In another terminal:

```bash
curl -s http://127.0.0.1:8765/state
```

Expected state includes `currentTime`, `duration`, `paused`, `playbackRate`, `videoId`, and `pageUrl`.

## Design notes

- The content script samples at up to 4 Hz and also responds to media events.
- The extension sends to `127.0.0.1` only. The background request uses `no-cors`
  and `text/plain` to avoid a cross-origin preflight; the receiver still parses
  the JSON request body.
- The receiver intentionally has no remote bind, no authentication token, and
  no external network access. Keep it bound to loopback as implemented.
- This is a prototype bridge, not yet wired into the existing `core/main.py`.
  Once the endpoint is verified, the next change is to have Lyrica prefer this
  playback position when the extension's state matches the MPRIS track URL.
