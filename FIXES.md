# Integration fixes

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
