# Omarchy Last.fm Scrobbler

[![CI](https://github.com/damiaojr/omarchy-lastfm-scrobbler/actions/workflows/ci.yml/badge.svg)](https://github.com/damiaojr/omarchy-lastfm-scrobbler/actions/workflows/ci.yml)
[![Omarchy Marketplace](https://img.shields.io/badge/Omarchy%20Marketplace-Verified-22c55e.svg)](https://plugins.omarchy.org/plugin.html?id=anansi.lastfm-scrobbler)
[![License: MIT](https://img.shields.io/badge/License-MIT-f59e0b.svg)](LICENSE)

An [Omarchy](https://omarchy.org/) shell bar widget plugin (`anansi.lastfm-scrobbler`) that scrobbles YouTube Music (and optionally any MPRIS media player) to Last.fm.

[Install](#install) · [Setup](#setup) · [Configuration](#configuration-options) · [Offline Queue](#offline-queue--retry-behavior) · [Testing](#tests) · [Troubleshooting](#troubleshooting) · [Changelog](CHANGELOG.md)

![Last.fm Scrobbler Panel](preview.png)

## Features

- **YouTube Music detection** — Works with YouTube Music desktop apps and Chromium/Chrome/Brave/Firefox YouTube Music webapps via MPRIS.
- **Last.fm scrobbling & Now Playing** — Sends `track.updateNowPlaying` when playback starts and scrobbles after the configured percentage of the track (default 50%, capped at 4 minutes; tracks shorter than 30 seconds are skipped).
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

*(Optional)* If you prefer to use your own Last.fm API key and secret instead of the built-in application credentials, set `api_key` and `api_secret` in `~/.config/omarchy/lastfm-scrobbler/credentials.json` (`0600`).

## Configuration Options

Defined in `manifest.json` (`barWidget.schema`):

| Key | Type | Default | Range / Step | Label |
| --- | --- | --- | --- | --- |
| `enabled` | `boolean` | `true` | — | Enable scrobbling |
| `youtubeMusicOnly` | `boolean` | `true` | — | YouTube Music only |
| `scrobbleThresholdPercent` | `integer` | `50` | `25`–`90` (step `5`) | Scrobble threshold (%) |

## Offline Queue & Retry Behavior

- Failed `track.scrobble` calls are appended to `$XDG_CONFIG_HOME/omarchy/lastfm-scrobbler/queue.json` (default `~/.config/omarchy/lastfm-scrobbler/queue.json`).
- Queue writes are atomic (`temp file` + `os.replace`) with `0600` permissions inside a `0700` directory.
- Up to **50** tracks (`MAX_QUEUE_ITEMS = 50`) are retained; older entries are dropped when the cap is exceeded.
- Queued tracks are flushed in order on the next successful scrobble. Any items that still fail remain in `queue.json` for a later retry.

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
python3 -m py_compile lastfm.py
python3 tests/test_scrobbler.py -v
omarchy plugin validate .
```

## Troubleshooting

- **Player not detected (MPRIS)** — Confirm the browser or desktop app exposes an MPRIS interface (for example via `playerctl -l` if installed). For Chromium-based browsers, make sure MPRIS/media controls integration is enabled (check `--enable-features=MediaSessionService` or `HardwareMediaKeyHandling` flags if disabled). You can also switch the panel footer toggle from **YouTube Music only** to **All players** to confirm detection.
- **Credentials ignored or reset to defaults** — `lastfm.py` requires `~/.config/omarchy/lastfm-scrobbler` to be a regular, user-owned directory (`0700`) and `credentials.json` to be a regular, non-symlink file owned by your user (`0600`). Loose permissions are tightened automatically via `fchmod`, while symlinks are rejected without modifying the target file.
- **Clearing the offline queue** — If stale or unrecoverable entries remain queued, remove the queue file:
  ```bash
  rm -f ~/.config/omarchy/lastfm-scrobbler/queue.json
  ```

## Changelog

See [CHANGELOG.md](CHANGELOG.md).

## License

MIT — see [LICENSE](LICENSE).
