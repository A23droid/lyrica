# Lyrica

**Real-time synchronized lyrics for your Linux desktop.**

Lyrica is a lightweight lyrics engine that captures playback information from YouTube and YouTube Music, retrieves synchronized lyrics, and displays the currently playing line directly in the Noctalia desktop bar.

Built for Linux desktops, with a focus on low latency, multilingual lyrics, and extensibility.

> **Status:** Early development (Alpha). Features and APIs are subject to change.

## Features

- **Real-time playback detection** — Captures track metadata and playback position through a browser extension.
- **Synchronized lyrics** — Retrieves timestamped lyrics and determines the currently active line.
- **Noctalia integration** — Displays lyrics directly in the desktop bar.
- **Karaoke panel** — Dedicated interface for displaying lyrics.
- **Local processing** — A Python backend handles playback state and lyric synchronization.
- **Caching** — Avoids unnecessary repeated lyric lookups.
- **YouTube Music support** — Designed to work with background playback.
- **Multilingual foundations** — Designed for future transliteration and multilingual lyric support.

## Architecture

Lyrica consists of three primary components:

| Component | Responsibility |
|---|---|
| Browser Extension | Captures playback metadata and position |
| Python Engine | Retrieves lyrics, processes timestamps and calculates lyric context |
| Noctalia Plugin | Displays synchronized lyrics in the desktop bar |

### Data flow

```text
YouTube / YouTube Music
          |
          v
   Firefox Extension
          |
          v
    Python Receiver
      localhost:8765
          |
          v
     Lyrics Engine
          |
          v
       LRCLIB
          |
          v
    Synchronization
          |
          v
    Noctalia Plugin
          |
          v
      Desktop Bar
```

## Tech Stack

- **Backend:** Python, asyncio
- **Browser integration:** JavaScript, WebExtensions API
- **Desktop integration:** Luau, Noctalia Plugin API
- **Lyrics provider:** LRCLIB
- **Local storage:** SQLite

## Requirements

- Linux
- Python 3.11 or newer
- Firefox
- YouTube or YouTube Music
- Noctalia (for desktop bar integration)
- Git

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/a23droid/lyrica.git
cd lyrica
```

### 2. Set up the Python environment

```bash
python -m venv .venv
```

Activate the environment:

**Linux (Bash/Zsh):**

```bash
source .venv/bin/activate
```

**Fish:**

```fish
source .venv/bin/activate.fish
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### 3. Start the Python receiver

The receiver accepts playback information from the browser extension.

```bash
python lyrica-extension/python/receiver.py
```

The receiver listens on:

```text
http://127.0.0.1:8765
```

### 4. Start the lyrics engine

Open another terminal, activate the virtual environment, and run:

```bash
python -m core.main
```

The engine retrieves lyrics, processes timestamps, and publishes the current lyric state to the receiver.

### 5. Install the Firefox extension

1. Open Firefox.
2. Navigate to `about:debugging#/runtime/this-firefox`.
3. Select **Load Temporary Add-on**.
4. Navigate to the cloned repository.
5. Select:

```text
lyrica-extension/extension/manifest.json
```

6. Open YouTube Music and start playing a song.

The extension communicates with the local Python receiver.

**Note:** Temporary Firefox extensions need to be loaded again after restarting Firefox.

### 6. Install the Noctalia plugin (optional)

Lyrica includes a Noctalia plugin under:

```text
noctalia-plugin/
```

Register the local plugin directory as a plugin source using Noctalia's plugin source management.

Plugin directory:

```text
/path/to/lyrica/noctalia-plugin
```

Enable `lyrica-dev/lyrica` and add its widget to your Noctalia bar.

The plugin communicates with the local receiver at:

```text
http://127.0.0.1:8765/lyrics-state
```

## API Endpoints

The local receiver exposes the following endpoints:

| Method | Endpoint | Description |
|---|---|---|
| GET | `/state` | Latest browser playback state |
| POST | `/playback` | Receives browser playback information |
| GET | `/lyrics-state` | Latest processed lyrics state |
| POST | `/lyrics` | Receives processed lyrics |
| POST | `/control` | Playback control requests |

All endpoints are intended for local communication.

## Project Structure

```text
lyrica/
├── core/
│   ├── cache.py
│   ├── lyrics.py
│   ├── main.py
│   ├── player.py
│   └── sync.py
│
├── lyrica-extension/
│   ├── extension/
│   │   ├── background.js
│   │   ├── content.js
│   │   ├── manifest.json
│   │   └── python/
│   └── python/
│       └── receiver.py
│
├── noctalia-plugin/
│   ├── plugin.toml
│   ├── service.luau
│   ├── widget.luau
│   └── panel.luau
│
├── tests/
├── requirements.txt
├── lyrica.db
└── README.md
```

## Current Limitations

Lyrica is actively being developed. Some areas still need improvement:

- Automatic song-change detection during YouTube Music navigation.
- Accurate extraction of artist and track metadata from lyrics videos.
- Better matching when video titles differ from official song metadata.
- Synchronization accuracy and playback latency.
- Improved handling of instrumental tracks and unavailable lyrics.
- Multilingual lyrics and romanization.
- More robust handling of multiple browser tabs.

## Roadmap

- [ ] Reliable automatic song-change detection.
- [ ] Improved YouTube Music metadata extraction.
- [ ] More accurate lyric matching.
- [ ] Lower synchronization latency.
- [ ] Malayalam-to-Manglish and Hindi-to-Hinglish transliteration.
- [ ] Expanded multilingual support.
- [ ] Improved karaoke interface.
- [ ] Better caching and offline handling.
- [ ] Automated integration tests.

## Contributing

Contributions, bug reports, and suggestions are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Make your changes.
4. Test your changes locally.
5. Open a pull request.

## License

MIT License. See [LICENSE](LICENSE) for details.
# lyrica
