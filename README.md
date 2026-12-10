# Omarchy Last.fm Scrobbler

An [Omarchy](https://omarchy.org/) shell bar widget plugin that scrobbles YouTube Music (and optionally any MPRIS media player) to Last.fm.

![Last.fm Scrobbler Panel](preview.png)

## Features

- **YouTube Music detection** — Works with YouTube Music desktop apps and Chromium/Chrome/Brave/Firefox YouTube Music webapps via MPRIS.
- **Last.fm scrobbling & Now Playing** — Sends `track.updateNowPlaying` when playback starts and scrobbles after 50% of the track (or 4 minutes, whichever comes first; tracks must be at least 30 seconds).
- **Artist cleanup** — Automatically strips `" - Topic"` suffixes from YouTube Music auto-generated channels.
- **Offline retry queue** — Failed scrobbles are queued locally (up to 50 tracks) and flushed on the next successful scrobble.
- **In-bar panel** — Shows now-playing status, scrobble progress, manual scrobble button, recent scrobbles, and a quick toggle between **YouTube Music only** and **All players**.

## Install

Install from the [Omarchy Plugin Marketplace](https://plugins.omarchy.org/plugin.html?id=anansi.lastfm-scrobbler) or directly via CLI:

```bash
omarchy plugin add https://github.com/damiaojr/omarchy-lastfm-scrobbler --enable
```

## Setup

1. Click the **󰎈** icon in the Omarchy bar tray (`<`).
2. Click **Connect Last.fm** to approve access in your browser.
3. Click **Finish Auth** — your personal Last.fm `session_key` is saved locally in `~/.config/omarchy/lastfm-scrobbler/credentials.json` (`0600`).

*(Optional)* If you prefer to use your own Last.fm API key and secret instead of the built-in application credentials, you can set `api_key` and `api_secret` in `~/.config/omarchy/lastfm-scrobbler/credentials.json`.

## Dependencies

- `python3` (standard library only — no third-party Python packages required)
- An MPRIS-compatible media player (e.g. YouTube Music webapp in Chrome/Chromium/Firefox, or a YouTube Music desktop app)

## Removal

```bash
omarchy plugin remove anansi.lastfm-scrobbler
```

To also remove your stored Last.fm credentials and offline scrobble queue:

```bash
rm -rf ~/.config/omarchy/lastfm-scrobbler
```

## Tests

```bash
python3 tests/test_scrobbler.py -v
omarchy plugin validate .
```

## License

MIT
