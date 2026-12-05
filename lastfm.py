#!/usr/bin/env python3
"""Last.fm API helper for the Omarchy Last.fm Scrobbler plugin."""

import hashlib
import json
import os
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API_URL = "https://ws.audioscrobbler.com/2.0/"
AUTH_URL = "https://www.last.fm/api/auth/"
# Built-in Last.fm application credentials (identifies this plugin, not the user).
# Users can optionally override these in ~/.config/omarchy/lastfm-scrobbler/credentials.json.
DEFAULT_API_KEY = "358936cd496aa906ba765d4c2e4ffe23"
DEFAULT_API_SECRET = "3a828c8c8020b6d8d85777e920cfc98d"
REQUEST_TIMEOUT_SEC = 10
MAX_RESPONSE_BYTES = 65536
MAX_TEXT_LEN = 200
MAX_QUEUE_ITEMS = 50

CONFIG_DIR = os.path.join(
    os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config")),
    "omarchy",
    "lastfm-scrobbler",
)
CREDENTIALS_PATH = os.path.join(CONFIG_DIR, "credentials.json")
QUEUE_PATH = os.path.join(CONFIG_DIR, "queue.json")


def clamp_str(value: object, max_len: int = MAX_TEXT_LEN) -> str:
    if value is None:
        return ""
    s = " ".join(str(value).split())
    return s[:max_len]


def ensure_config_dir() -> None:
    os.makedirs(CONFIG_DIR, mode=0o700, exist_ok=True)
    try:
        os.chmod(CONFIG_DIR, 0o700)
    except OSError:
        pass


def write_private_json(path: str, payload: object) -> None:
    ensure_config_dir()
    tmp_path = f"{path}.tmp.{os.getpid()}"
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2)
            fh.write("\n")
        os.chmod(tmp_path, stat.S_IRUSR | stat.S_IWUSR)
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def enforce_private_dir(path: str) -> bool:
    """Verify CONFIG_DIR is a non-symlink directory owned by the current user and tighten to 0700."""
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        dir_fd = os.open(path, flags)
    except OSError:
        return False
    try:
        st = os.fstat(dir_fd)
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
            return False
        if stat.S_IMODE(st.st_mode) & 0o077:
            os.fchmod(dir_fd, 0o700)
        return True
    except OSError:
        return False
    finally:
        os.close(dir_fd)


def load_credentials() -> dict:
    if not os.path.exists(CREDENTIALS_PATH):
        return {}
    if not enforce_private_dir(CONFIG_DIR):
        return {}
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(CREDENTIALS_PATH, flags)
    except OSError:
        return {}
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid():
            os.close(fd)
            return {}
        if stat.S_IMODE(st.st_mode) & 0o077:
            os.fchmod(fd, stat.S_IRUSR | stat.S_IWUSR)
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            raw = fh.read(MAX_RESPONSE_BYTES)
        data = json.loads(raw)
        if not isinstance(data, dict):
            return {}
        return {
            "api_key": clamp_str(data.get("api_key", ""), 128),
            "api_secret": clamp_str(data.get("api_secret", ""), 128),
            "session_key": clamp_str(data.get("session_key", ""), 128),
            "username": clamp_str(data.get("username", ""), 128),
        }
    except (OSError, ValueError):
        try:
            os.close(fd)
        except OSError:
            pass
        return {}


def effective_credentials() -> dict:
    """Return user credentials with built-in application key/secret defaults."""
    creds = load_credentials()
    return {
        "api_key": creds.get("api_key") or DEFAULT_API_KEY,
        "api_secret": creds.get("api_secret") or DEFAULT_API_SECRET,
        "session_key": creds.get("session_key", ""),
        "username": creds.get("username", ""),
    }


def sign_params(params: dict, api_secret: str) -> str:
    parts = []
    for key in sorted(params.keys()):
        if key in ("format", "callback"):
            continue
        parts.append(f"{key}{params[key]}")
    parts.append(api_secret)
    return hashlib.md5("".join(parts).encode("utf-8")).hexdigest()


def api_request(params: dict, api_secret: str, post: bool = False) -> dict:
    signed = dict(params)
    signed["api_sig"] = sign_params(signed, api_secret)
    signed["format"] = "json"
    encoded = urllib.parse.urlencode(signed).encode("utf-8")

    headers = {"User-Agent": "omarchy-lastfm-scrobbler/1.0"}
    if post:
        req = urllib.request.Request(API_URL, data=encoded, headers=headers, method="POST")
    else:
        req = urllib.request.Request(f"{API_URL}?{encoded.decode('ascii')}", headers=headers, method="GET")

    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SEC) as resp:
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                return {"ok": False, "error": "Response exceeded size limit"}
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(MAX_RESPONSE_BYTES)
            parsed = json.loads(body.decode("utf-8", errors="replace"))
            msg = clamp_str(parsed.get("message", f"HTTP {exc.code}"))
        except Exception:
            msg = f"HTTP {exc.code}"
        return {"ok": False, "error": msg}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"ok": False, "error": clamp_str(getattr(exc, "reason", str(exc)))}

    try:
        data = json.loads(raw.decode("utf-8"))
    except ValueError:
        return {"ok": False, "error": "Invalid JSON from Last.fm"}

    if not isinstance(data, dict):
        return {"ok": False, "error": "Unexpected response format"}
    if "error" in data:
        return {
            "ok": False,
            "error": clamp_str(data.get("message", f"Last.fm error {data.get('error')}")),
            "code": data.get("error"),
        }
    return {"ok": True, "data": data}


def load_queue() -> list:
    if not os.path.exists(QUEUE_PATH):
        return []
    try:
        with open(QUEUE_PATH, "r", encoding="utf-8") as fh:
            data = json.loads(fh.read(MAX_RESPONSE_BYTES))
        if isinstance(data, list):
            return data[:MAX_QUEUE_ITEMS]
    except (OSError, ValueError):
        pass
    return []


def save_queue(items: list) -> None:
    write_private_json(QUEUE_PATH, items[-MAX_QUEUE_ITEMS:])


def cmd_status() -> dict:
    creds = effective_credentials()
    queue = load_queue()
    return {
        "ok": True,
        "configured": bool(creds.get("api_key") and creds.get("api_secret")),
        "authenticated": bool(
            creds.get("api_key") and creds.get("api_secret") and creds.get("session_key")
        ),
        "username": creds.get("username", ""),
        "credentialsPath": CREDENTIALS_PATH,
        "queuedCount": len(queue),
    }


def cmd_auth_url() -> dict:
    creds = effective_credentials()
    if not creds.get("api_key") or not creds.get("api_secret"):
        return {"ok": False, "error": "Missing api_key or api_secret"}

    res = api_request(
        {"method": "auth.getToken", "api_key": creds["api_key"]},
        creds["api_secret"],
        post=False,
    )
    if not res["ok"]:
        return res
    token = clamp_str(res["data"].get("token", ""), 128)
    if not token:
        return {"ok": False, "error": "Last.fm did not return an auth token"}

    url = f"{AUTH_URL}?api_key={urllib.parse.quote(creds['api_key'])}&token={urllib.parse.quote(token)}"
    return {"ok": True, "token": token, "url": url}


def cmd_auth_complete(token: str) -> dict:
    stored = load_credentials()
    creds = effective_credentials()
    if not creds.get("api_key") or not creds.get("api_secret"):
        return {"ok": False, "error": "Missing api_key or api_secret"}
    token = clamp_str(token, 128)
    if not token:
        return {"ok": False, "error": "Missing auth token"}

    res = api_request(
        {"method": "auth.getSession", "api_key": creds["api_key"], "token": token},
        creds["api_secret"],
        post=False,
    )
    if not res["ok"]:
        return res

    session = res["data"].get("session", {})
    session_key = clamp_str(session.get("key", ""), 128)
    username = clamp_str(session.get("name", ""), 128)
    if not session_key:
        return {"ok": False, "error": "Last.fm did not return a session key"}

    to_save = {"session_key": session_key, "username": username}
    if stored.get("api_key") and stored.get("api_secret"):
        to_save["api_key"] = stored["api_key"]
        to_save["api_secret"] = stored["api_secret"]
    write_private_json(CREDENTIALS_PATH, to_save)
    return {"ok": True, "username": username}


def cmd_now_playing(artist: str, track: str, album: str, duration: str) -> dict:
    creds = effective_credentials()
    if not creds.get("session_key"):
        return {"ok": False, "error": "Not authenticated"}

    artist = clamp_str(artist)
    track = clamp_str(track)
    album = clamp_str(album)
    if not artist or not track:
        return {"ok": False, "error": "Artist and track are required"}

    params = {
        "method": "track.updateNowPlaying",
        "api_key": creds["api_key"],
        "sk": creds["session_key"],
        "artist": artist,
        "track": track,
    }
    if album:
        params["album"] = album
    try:
        dur = int(float(duration))
        if 0 < dur < 86400:
            params["duration"] = str(dur)
    except (ValueError, TypeError):
        pass

    res = api_request(params, creds["api_secret"], post=True)
    if not res["ok"]:
        return res
    return {"ok": True}


def scrobble_single(creds: dict, item: dict) -> dict:
    params = {
        "method": "track.scrobble",
        "api_key": creds["api_key"],
        "sk": creds["session_key"],
        "artist": clamp_str(item.get("artist", "")),
        "track": clamp_str(item.get("track", "")),
        "timestamp": str(int(item.get("timestamp", int(time.time())))),
    }
    album = clamp_str(item.get("album", ""))
    if album:
        params["album"] = album
    dur = int(item.get("duration", 0) or 0)
    if 0 < dur < 86400:
        params["duration"] = str(dur)
    return api_request(params, creds["api_secret"], post=True)


def cmd_scrobble(artist: str, track: str, album: str, timestamp: str, duration: str) -> dict:
    creds = effective_credentials()
    if not creds.get("session_key"):
        return {"ok": False, "error": "Not authenticated"}

    artist = clamp_str(artist)
    track = clamp_str(track)
    album = clamp_str(album)
    if not artist or not track:
        return {"ok": False, "error": "Artist and track are required"}

    try:
        ts = int(float(timestamp))
        if ts < 946684800 or ts > int(time.time()) + 300:
            ts = int(time.time())
    except (ValueError, TypeError):
        ts = int(time.time())

    try:
        dur = int(float(duration))
    except (ValueError, TypeError):
        dur = 0

    item = {
        "artist": artist,
        "track": track,
        "album": album,
        "timestamp": ts,
        "duration": dur,
    }

    res = scrobble_single(creds, item)
    queue = load_queue()
    if not res["ok"]:
        queue.append(item)
        save_queue(queue)
        return {"ok": False, "error": res.get("error", "Scrobble failed"), "queuedCount": len(queue)}

    # Flush any previously queued scrobbles
    remaining = []
    flushed = 0
    for queued in queue:
        q_res = scrobble_single(creds, queued)
        if q_res["ok"]:
            flushed += 1
        else:
            remaining.append(queued)
    if queue:
        save_queue(remaining)

    return {"ok": True, "flushed": flushed, "queuedCount": len(remaining)}


def main(argv: list) -> int:
    if len(argv) < 2:
        print(json.dumps({"ok": False, "error": "Missing command"}))
        return 1

    cmd = argv[1]
    if cmd == "status":
        result = cmd_status()
    elif cmd == "auth-url":
        result = cmd_auth_url()
    elif cmd == "auth-complete" and len(argv) >= 3:
        result = cmd_auth_complete(argv[2])
    elif cmd == "now-playing" and len(argv) >= 6:
        result = cmd_now_playing(argv[2], argv[3], argv[4], argv[5])
    elif cmd == "scrobble" and len(argv) >= 7:
        result = cmd_scrobble(argv[2], argv[3], argv[4], argv[5], argv[6])
    else:
        result = {"ok": False, "error": f"Unknown or incomplete command: {cmd}"}

    print(json.dumps(result))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
