#!/usr/bin/env python3
"""Regression tests for the Omarchy Last.fm Scrobbler plugin."""

import importlib.util
import json
import os
import stat
import subprocess
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LASTFM_PY = os.path.join(PLUGIN_DIR, "lastfm.py")
MODEL_JS = os.path.join(PLUGIN_DIR, "ScrobblerModel.js")


def load_lastfm():
    spec = importlib.util.spec_from_file_location("lastfm", LASTFM_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestLastfmHelper(unittest.TestCase):
    def setUp(self):
        self.mod = load_lastfm()

    def test_sign_params_md5(self):
        sig = self.mod.sign_params(
            {"method": "auth.getToken", "api_key": "abc", "format": "json"},
            "secret123",
        )
        # format must be excluded from signature
        self.assertEqual(len(sig), 32)
        sig2 = self.mod.sign_params(
            {"method": "auth.getToken", "api_key": "abc"},
            "secret123",
        )
        self.assertEqual(sig, sig2)

    def test_clamp_str_bounds_and_strips_newlines(self):
        long_val = "A" * 500
        self.assertEqual(len(self.mod.clamp_str(long_val)), self.mod.MAX_TEXT_LEN)
        self.assertEqual(self.mod.clamp_str("foo\n\tbar"), "foo bar")

    def test_private_json_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.mod.CONFIG_DIR = tmp
            target = os.path.join(tmp, "credentials.json")
            self.mod.write_private_json(target, {"api_key": "k"})
            mode = stat.S_IMODE(os.stat(target).st_mode)
            self.assertEqual(mode, 0o600)

    def test_load_credentials_tightens_loose_permissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.mod.CONFIG_DIR = tmp
            target = os.path.join(tmp, "credentials.json")
            self.mod.CREDENTIALS_PATH = target
            with open(target, "w", encoding="utf-8") as fh:
                json.dump({"api_key": "k", "api_secret": "s"}, fh)
            os.chmod(target, 0o644)
            os.chmod(tmp, 0o755)
            creds = self.mod.load_credentials()
            self.assertEqual(creds.get("api_key"), "k")
            self.assertEqual(stat.S_IMODE(os.stat(target).st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(os.stat(tmp).st_mode), 0o700)

    def test_load_credentials_rejects_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.mod.CONFIG_DIR = tmp
            real_file = os.path.join(tmp, "real.json")
            link_file = os.path.join(tmp, "credentials.json")
            with open(real_file, "w", encoding="utf-8") as fh:
                json.dump({"api_key": "k", "api_secret": "s"}, fh)
            os.chmod(real_file, 0o644)
            os.symlink(real_file, link_file)
            self.mod.CREDENTIALS_PATH = link_file
            creds = self.mod.load_credentials()
            self.assertEqual(creds, {})
            # Target file permissions must remain untouched
            self.assertEqual(stat.S_IMODE(os.stat(real_file).st_mode), 0o644)

    def test_effective_credentials_uses_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.mod.CONFIG_DIR = tmp
            self.mod.CREDENTIALS_PATH = os.path.join(tmp, "credentials.json")
            creds = self.mod.effective_credentials()
            self.assertEqual(creds["api_key"], self.mod.DEFAULT_API_KEY)
            self.assertEqual(creds["api_secret"], self.mod.DEFAULT_API_SECRET)
            self.assertEqual(creds["session_key"], "")


class TestScrobblerModelJS(unittest.TestCase):
    def _run_js(self, expr: str):
        with open(MODEL_JS, "r", encoding="utf-8") as fh:
            src = fh.read().replace(".pragma library", "")
        script = src + "\nconsole.log(JSON.stringify(" + expr + "));"
        proc = subprocess.run(
            ["node", "-e", script],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(proc.stdout.strip())

    def test_markup_neutralization(self):
        payload = '<img src="https://example.invalid/tracker"> & \'test\''
        escaped = self._run_js(f"neutralizeMarkup({json.dumps(payload)})")
        self.assertNotIn("<", escaped)
        self.assertNotIn(">", escaped)
        self.assertIn("&lt;img", escaped)
        self.assertIn("&amp;", escaped)
        self.assertIn("&#39;", escaped)

    def test_clean_artist_strips_topic(self):
        self.assertEqual(self._run_js('cleanArtist("Daft Punk - Topic")'), "Daft Punk")
        self.assertEqual(self._run_js('cleanArtist("Normal Artist")'), "Normal Artist")

    def test_youtube_music_detection(self):
        ytm_app = {"identity": "YouTube Music", "desktopEntry": "youtube-music", "trackArtUrl": ""}
        browser_ytm = {
            "identity": "Chromium",
            "desktopEntry": "chromium",
            "trackArtUrl": "https://lh3.googleusercontent.com/abc123",
        }
        other_player = {"identity": "Spotify", "desktopEntry": "spotify", "trackArtUrl": "https://i.scdn.co/x"}
        self.assertTrue(self._run_js(f"isYouTubeMusicPlayer({json.dumps(ytm_app)})"))
        self.assertTrue(self._run_js(f"isYouTubeMusicPlayer({json.dumps(browser_ytm)})"))
        self.assertFalse(self._run_js(f"isYouTubeMusicPlayer({json.dumps(other_player)})"))

    def test_scrobble_thresholds(self):
        self.assertEqual(self._run_js("scrobbleTargetSeconds(20, 50)"), -1)
        self.assertEqual(self._run_js("scrobbleTargetSeconds(180, 50)"), 90)
        self.assertEqual(self._run_js("scrobbleTargetSeconds(600, 50)"), 240)
        self.assertTrue(self._run_js("shouldScrobble(90, 180, 50, false)"))
        self.assertFalse(self._run_js("shouldScrobble(90, 180, 50, true)"))


if __name__ == "__main__":
    unittest.main()
