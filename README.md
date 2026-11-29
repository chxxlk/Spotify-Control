<a id="top"></a>
<h1 align="center">🎧 Spotify Controller</h1>

<p align="center">A tiny, frameless Windows remote for Spotify — no login, no API key, no dependencies.</p>

<p align="center"><img src="screenshot.png" alt="Spotify Controller window" width="200"></p>

<a id="table-of-contents"></a>
<h2 align="center">📋 Table of Contents</h2>

- [Overview](#overview)
- [Quickstart](#quickstart)
- [Features](#features)
- [Project Index](#project-index)
- [Roadmap](#roadmap)

<a id="overview"></a>
<h2 align="center">🔍 Overview</h2>

Spotify Controller is a single-file Tkinter app that floats a small always-on-top card on your desktop. It sends Windows media keys to control playback, reads Spotify's window title to show the current track, pulls album art from the Windows media session, and drives the system master volume through Core Audio COM. Everything uses the Python standard library — the only external requirement is the Spotify desktop app.

<a id="quickstart"></a>
<h2 align="center">🚀 Quickstart</h2>

1. Install Windows, Python 3 (with Tkinter), and the Spotify desktop app.
2. Open Spotify first — the buttons send global media keys to whatever app is playing.
3. Double-click `Run Spotify Controller.bat` to launch it silently with `pythonw`, or run `python spotify_control.py` in a terminal.
4. Drag the title bar to move the window. Click ✕ or press <kbd>Esc</kbd> to close it.

To sanity-check track detection without opening the UI:

```powershell
python spotify_control.py --check
```

<a id="features"></a>
<h2 align="center">✨ Features</h2>

- ⏮️ **Transport controls** — previous, play/pause, and next via Windows media keys.
- 🎵 **Now playing** — Spotify's window title refreshed every two seconds.
- 🔊 **System volume** — rounded slider bound to the Windows master volume, kept in sync when changed elsewhere.
- 🪟 **Custom window** — frameless rounded card, transparent corners, always on top, draggable.
- 📊 **Animated equalizer** — decorative bars that keep the UI feeling alive (no audio analysis).
- 🧩 **Zero dependencies** — one Python file, standard library only.

<a id="project-index"></a>
<h2 align="center">📁 Project Index</h2>

| Path | Purpose |
| --- | --- |
| `spotify_control.py` | The whole app: media keys, volume COM bridge, cover lookup, and Tkinter UI. |
| `Run Spotify Controller.bat` | Double-click launcher that starts the app with `pythonw` (no console window). |
| `screenshot.png` | Preview image of the controller window, shown above. |

<a id="roadmap"></a>
<h2 align="center">🗺️ Roadmap</h2>

Ideas, not implemented yet:

- [ ] Remember window position between launches.
- [ ] Optional minimise-to-tray behaviour.
- [ ] Keyboard shortcuts for seeking and volume.
- [ ] Configurable accent colour and window size.
- [ ] Replace the decorative equalizer with a real audio level tap.
