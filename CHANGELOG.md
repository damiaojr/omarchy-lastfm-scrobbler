# Changelog

All notable changes to `omarchy-lastfm-scrobbler` are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), derived from repository git history.

## [Unreleased]

### Added
- GitHub Actions CI workflow (`.github/workflows/ci.yml`) running `py_compile`, `tests/test_scrobbler.py`, and `manifest.json`/`i18n/en.json` validation.
- `CHANGELOG.md` and README badges, configuration options table, offline queue behavior, and troubleshooting guidance.

### Changed
- Improved marketplace description, license metadata, and updated `preview.png` to 16:9 (`dbfd37a`, 2026-12-15).

## [1.0.1] - 2026-12-10

### Changed
- Defaulted bar widget placement to the tray drawer (`defaultSection: "tray"`) (`c2b44fe`).
- Updated `README.md` with preview screenshot and Omarchy Marketplace link (`6f04f9f`, 2026-12-08).
- Updated `preview.png` with active Now Playing panel screenshot (`18b1433`, 2026-12-08).

## [1.0.0] - 2026-12-05

### Added
- Initial release of the Omarchy Last.fm Scrobbler plugin (`anansi.lastfm-scrobbler`) with MPRIS detection, `ScrobblerModel.js`, `Panel.qml`, `PlainText.qml`, `lastfm.py`, offline retry queue, `i18n/en.json`, and regression tests (`48d4966`).
- Preview screenshot and documentation for dependencies and removal (`df2da4b`, `107ff8e`).
- Built-in Last.fm application credentials for one-click browser onboarding (`21547f0`).

### Security
- Enforced private (`0600`/`0700`) permissions when loading existing credentials (`d853616`).
- Rejected symlinks and switched credential loading to verified file descriptors (`O_NOFOLLOW` / `fstat`) (`5cae208`).
