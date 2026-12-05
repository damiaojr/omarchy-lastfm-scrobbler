.pragma library

var MAX_TEXT_LENGTH = 200
var MAX_RECENT_SCROBBLES = 10
var MIN_TRACK_DURATION_SEC = 30
var MAX_SCROBBLE_WAIT_SEC = 240

// Neutralize HTML/QML rich-text markup before passing untrusted strings
// to any Omarchy-owned tooltip or notification sink.
function neutralizeMarkup(value) {
  if (value === null || value === undefined) return ""
  var s = String(value)
  if (s.length > MAX_TEXT_LENGTH) s = s.slice(0, MAX_TEXT_LENGTH - 1) + "…"
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;")
}

function clampText(value, maxLen) {
  var limit = maxLen || MAX_TEXT_LENGTH
  if (value === null || value === undefined) return ""
  var s = String(value).replace(/[\r\n\t]+/g, " ").trim()
  if (s.length > limit) return s.slice(0, limit - 1) + "…"
  return s
}

function cleanArtist(artist) {
  var s = clampText(artist)
  // YouTube Music auto-generated channels often append " - Topic"
  s = s.replace(/\s*-\s*Topic$/i, "")
  return s.trim()
}

function cleanTitle(title) {
  return clampText(title)
}

function cleanAlbum(album) {
  return clampText(album)
}

function isYouTubeMusicPlayer(player) {
  if (!player) return false
  var identity = String(player.identity || "").toLowerCase()
  var desktop = String(player.desktopEntry || "").toLowerCase()
  var dbus = String(player.dbusName || "").toLowerCase()
  var artUrl = String(player.trackArtUrl || "").toLowerCase()

  // Dedicated YouTube Music desktop apps
  if (identity.indexOf("youtube music") !== -1 ||
      desktop.indexOf("youtube-music") !== -1 ||
      desktop.indexOf("ytmdesktop") !== -1 ||
      desktop.indexOf("pear-desktop") !== -1 ||
      dbus.indexOf("youtube_music") !== -1 ||
      dbus.indexOf("ytmdesktop") !== -1) {
    return true
  }

  // Browser playing YouTube Music (artwork served from lh3.googleusercontent.com or music.youtube.com)
  var isBrowser =
    identity.indexOf("chromium") !== -1 ||
    identity.indexOf("chrome") !== -1 ||
    identity.indexOf("brave") !== -1 ||
    identity.indexOf("firefox") !== -1 ||
    identity.indexOf("vivaldi") !== -1 ||
    identity.indexOf("edge") !== -1 ||
    desktop.indexOf("chromium") !== -1 ||
    desktop.indexOf("chrome") !== -1 ||
    desktop.indexOf("firefox") !== -1 ||
    dbus.indexOf("chromium") !== -1 ||
    dbus.indexOf("chrome") !== -1 ||
    dbus.indexOf("firefox") !== -1

  var hasAlbum = Boolean(player.trackAlbum && String(player.trackAlbum).trim() !== "")
  if (isBrowser && (
      artUrl.indexOf("lh3.googleusercontent.com") !== -1 ||
      artUrl.indexOf("music.youtube.com") !== -1 ||
      artUrl.indexOf("i.ytimg.com") !== -1 ||
      hasAlbum)) {
    return true
  }

  return false
}

function selectTargetPlayer(players, youtubeMusicOnly) {
  if (!players || players.length === 0) return null
  var fallback = null
  for (var i = 0; i < players.length; i++) {
    var p = players[i]
    if (!p) continue
    if (youtubeMusicOnly && !isYouTubeMusicPlayer(p)) continue
    var hasMeta = Boolean(p.trackTitle && p.trackArtist)
    if (!hasMeta) continue
    if (p.isPlaying) return p
    if (!fallback) fallback = p
  }
  return fallback
}

function trackKey(artist, title, album) {
  return cleanArtist(artist) + "\u0000" + cleanTitle(title) + "\u0000" + cleanAlbum(album)
}

function scrobbleTargetSeconds(durationSec, thresholdPercent) {
  var pct = Math.max(25, Math.min(90, Number(thresholdPercent) || 50))
  var dur = Number(durationSec) || 0
  if (dur <= 0) return MIN_TRACK_DURATION_SEC
  if (dur < MIN_TRACK_DURATION_SEC) return -1
  return Math.min(MAX_SCROBBLE_WAIT_SEC, Math.max(MIN_TRACK_DURATION_SEC, Math.floor(dur * pct / 100)))
}

function shouldScrobble(elapsedSec, durationSec, thresholdPercent, alreadyScrobbled) {
  if (alreadyScrobbled) return false
  var target = scrobbleTargetSeconds(durationSec, thresholdPercent)
  if (target < 0) return false
  return elapsedSec >= target
}
