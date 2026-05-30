# YT Downloader

A desktop YouTube downloader with a dark-themed GUI. Supports all resolutions (144p – 4K), audio-only MP3, and playlists.

## Requirements

- **Python 3.8+** — [python.org](https://www.python.org/downloads/)
- **Node.js** (any version) — [nodejs.org](https://nodejs.org/) — needed to unlock 1080p+ resolutions
- **ffmpeg** — needed for merging video+audio and MP3 conversion
  - Windows: [ffmpeg.org](https://ffmpeg.org/download.html) or `winget install ffmpeg`
  - macOS: `brew install ffmpeg`
  - Linux: `sudo apt install ffmpeg`

## Quick Start

### Windows
Double-click `run_downloader.bat`  
The script creates a virtual environment and installs dependencies automatically on first run.

### macOS / Linux
```bash
chmod +x run_downloader.sh
./run_downloader.sh
```

## Manual Setup

```bash
python3 -m venv .venv

# Windows
.venv\Scripts\pip install -r requirements.txt

# macOS / Linux
.venv/bin/pip install -r requirements.txt

# Run
python youtube_downloader.py
```

## Features

- Auto-fetches video info when you paste a URL (800ms debounce)
- Shows all available resolutions with FPS, codec, and estimated file size
- Downloads highest quality by merging separate video + audio streams (requires ffmpeg)
- Audio-only mode exports MP3 at 192kbps
- Playlist support
- Remembers your last output folder

## Why Node.js?

YouTube now requires JavaScript challenge solving to serve high-resolution streams.  
yt-dlp uses Node.js to solve these challenges. Without it, only 360p is available.

## Updating yt-dlp

Click the **Update yt-dlp** button in the app, or run:
```bash
.venv/bin/pip install --upgrade yt-dlp   # macOS/Linux
.venv\Scripts\pip install --upgrade yt-dlp  # Windows
```
