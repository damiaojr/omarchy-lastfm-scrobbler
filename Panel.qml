import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Services.Mpris
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "ScrobblerModel.js" as Model

Panel {
  id: root
  moduleName: "anansi.lastfm-scrobbler"
  ipcTarget: "anansi.lastfm-scrobbler"
  manageIpc: false

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  Commons.Translations {
    id: strings
    directory: Qt.resolvedUrl("i18n")
  }

  readonly property string scriptPath: Qt.resolvedUrl("lastfm.py").toString().replace(/^file:\/\//, "")
  readonly property color foreground: bar ? bar.foreground : Commons.Color.foreground
  readonly property color accent: Commons.Color.accent
  readonly property color urgent: bar ? bar.urgent : Commons.Color.urgent
  readonly property color dim: Qt.darker(foreground, 1.55)
  readonly property string fontFamily: bar ? bar.fontFamily : Style.font.family

  // Settings (persisted via shell.json bar widget config, toggleable in-session)
  property bool scrobblingEnabled: Boolean(setting("enabled", true))
  property bool youtubeMusicOnly: Boolean(setting("youtubeMusicOnly", true))
  readonly property int thresholdPercent: Math.max(25, Math.min(90, Number(setting("scrobbleThresholdPercent", 50))))

  // Auth & backend state
  property bool configured: false
  property bool authenticated: false
  property string username: ""
  property string credentialsPath: "~/.config/omarchy/lastfm-scrobbler/credentials.json"
  property int queuedCount: 0
  property string pendingAuthToken: ""
  property string lastError: ""
  property string statusNotice: ""

  // MPRIS tracking state
  readonly property var players: Mpris.players ? Mpris.players.values : []
  readonly property var targetPlayer: Model.selectTargetPlayer(players, youtubeMusicOnly)
  readonly property bool isPlaying: Boolean(targetPlayer && targetPlayer.isPlaying)
  readonly property string currentArtist: targetPlayer ? Model.cleanArtist(targetPlayer.trackArtist) : ""
  readonly property string currentTitle: targetPlayer ? Model.cleanTitle(targetPlayer.trackTitle) : ""
  readonly property string currentAlbum: targetPlayer ? Model.cleanAlbum(targetPlayer.trackAlbum) : ""
  readonly property string currentPlayerName: targetPlayer ? Model.clampText(targetPlayer.identity || targetPlayer.desktopEntry || "YouTube Music", 60) : ""
  readonly property int currentDurationSec: targetPlayer && targetPlayer.length > 0 ? Math.round(targetPlayer.length) : 0
  readonly property string currentTrackKey: (currentArtist && currentTitle) ? Model.trackKey(currentArtist, currentTitle, currentAlbum) : ""

  // Per-track scrobble state
  property string trackedKey: ""
  property double trackedStartedAt: 0
  property int elapsedSec: 0
  property bool scrobbledCurrent: false
  property bool scrobbleInFlight: false
  property var recentScrobbles: []

  readonly property int scrobbleTargetSec: Model.scrobbleTargetSeconds(currentDurationSec, thresholdPercent)
  readonly property real scrobbleProgress: {
    if (!currentTrackKey) return 0
    if (scrobbledCurrent) return 1
    if (scrobbleTargetSec <= 0) return 0
    return Math.max(0, Math.min(1, elapsedSec / scrobbleTargetSec))
  }

  readonly property color barIconColor: {
    if (!scrobblingEnabled || !authenticated) return Qt.darker(barForeground, 1.55)
    if (isPlaying && currentTrackKey) return accent
    return barForeground
  }

  function tooltipText() {
    if (!authenticated) return strings.t("tooltip.notConnected")
    if (!scrobblingEnabled) return strings.t("tooltip.paused")
    if (currentTrackKey) {
      var track = Model.neutralizeMarkup(currentTitle + " — " + currentArtist)
      return scrobbledCurrent
        ? strings.t("tooltip.scrobbled").arg(track)
        : strings.t("tooltip.nowPlaying").arg(track)
    }
    return strings.t("tooltip.idle").arg(Model.neutralizeMarkup(username || "Last.fm"))
  }

  function refreshStatus() {
    runHelper(["status"], "status")
  }

  function startAuth() {
    lastError = ""
    statusNotice = strings.t("auth.requesting")
    runHelper(["auth-url"], "auth-url")
  }

  function finishAuth() {
    if (!pendingAuthToken) return
    lastError = ""
    statusNotice = strings.t("auth.completing")
    runHelper(["auth-complete", pendingAuthToken], "auth-complete")
  }

  function sendNowPlaying() {
    if (!scrobblingEnabled || !authenticated || !currentTrackKey) return
    runHelper([
      "now-playing",
      currentArtist,
      currentTitle,
      currentAlbum,
      String(currentDurationSec)
    ], "now-playing")
  }

  function sendScrobble(manual) {
    if (!authenticated || !currentTrackKey || scrobbleInFlight) return
    if (!manual && (!scrobblingEnabled || scrobbledCurrent)) return
    scrobbleInFlight = true
    var ts = trackedStartedAt > 0 ? Math.floor(trackedStartedAt / 1000) : Math.floor(Date.now() / 1000)
    runHelper([
      "scrobble",
      currentArtist,
      currentTitle,
      currentAlbum,
      String(ts),
      String(currentDurationSec)
    ], "scrobble", {
      artist: currentArtist,
      title: currentTitle,
      album: currentAlbum
    })
  }

  function resetTrackState() {
    trackedKey = currentTrackKey
    trackedStartedAt = Date.now()
    elapsedSec = 0
    scrobbledCurrent = false
    scrobbleInFlight = false
    if (currentTrackKey && isPlaying && scrobblingEnabled && authenticated) {
      sendNowPlaying()
    }
  }

  onCurrentTrackKeyChanged: resetTrackState()
  onIsPlayingChanged: {
    if (isPlaying && currentTrackKey && currentTrackKey === trackedKey && elapsedSec === 0) {
      trackedStartedAt = Date.now()
      sendNowPlaying()
    }
  }

  Component.onCompleted: refreshStatus()

  // Only ticks while a matching track is actively playing and not yet scrobbled
  Timer {
    id: playbackTimer
    interval: 1000
    repeat: true
    running: root.scrobblingEnabled && root.authenticated && root.isPlaying && root.currentTrackKey !== "" && !root.scrobbledCurrent
    onTriggered: {
      if (root.trackedKey !== root.currentTrackKey) {
        root.resetTrackState()
        return
      }
      root.elapsedSec += 1
      if (Model.shouldScrobble(root.elapsedSec, root.currentDurationSec, root.thresholdPercent, root.scrobbledCurrent)) {
        root.sendScrobble(false)
      }
    }
  }

  // Command queue so overlapping helper calls never clobber each other
  property var commandQueue: []
  property var activeJob: null

  function runHelper(args, kind, meta) {
    commandQueue = commandQueue.concat([{ args: args, kind: kind, meta: meta || null }])
    pumpQueue()
  }

  function pumpQueue() {
    if (helperProc.running || commandQueue.length === 0) return
    var next = commandQueue[0]
    commandQueue = commandQueue.slice(1)
    activeJob = next
    helperProc.stdoutBuf = ""
    helperProc.command = ["python3", root.scriptPath].concat(next.args)
    helperProc.running = true
  }

  Process {
    id: helperProc
    property string stdoutBuf: ""
    stdout: SplitParser {
      onRead: data => { helperProc.stdoutBuf += data }
    }
    onExited: {
      var job = root.activeJob
      root.activeJob = null
      var parsed = null
      try {
        parsed = JSON.parse(helperProc.stdoutBuf.trim())
      } catch (e) {
        parsed = { ok: false, error: "Invalid helper response" }
      }

      if (job) {
        if (job.kind === "status") {
          root.configured = Boolean(parsed.configured)
          root.authenticated = Boolean(parsed.authenticated)
          root.username = Model.clampText(parsed.username || "", 128)
          if (parsed.credentialsPath) root.credentialsPath = String(parsed.credentialsPath)
          root.queuedCount = Number(parsed.queuedCount || 0)
        } else if (job.kind === "auth-url") {
          if (parsed.ok && parsed.token && parsed.url) {
            root.pendingAuthToken = String(parsed.token)
            root.statusNotice = strings.t("auth.openedBrowser")
            Quickshell.execDetached(["xdg-open", String(parsed.url)])
          } else {
            root.lastError = Model.clampText(parsed.error || strings.t("error.generic"))
            root.statusNotice = ""
          }
        } else if (job.kind === "auth-complete") {
          if (parsed.ok) {
            root.authenticated = true
            root.configured = true
            root.username = Model.clampText(parsed.username || "", 128)
            root.pendingAuthToken = ""
            root.lastError = ""
            root.statusNotice = strings.t("auth.connected")
          } else {
            root.lastError = Model.clampText(parsed.error || strings.t("error.generic"))
            root.statusNotice = ""
          }
        } else if (job.kind === "scrobble") {
          root.scrobbleInFlight = false
          if (parsed.ok) {
            root.scrobbledCurrent = true
            root.lastError = ""
            root.queuedCount = Number(parsed.queuedCount || 0)
            if (job.meta) {
              var entry = {
                artist: job.meta.artist,
                title: job.meta.title,
                album: job.meta.album
              }
              root.recentScrobbles = [entry].concat(root.recentScrobbles).slice(0, Model.MAX_RECENT_SCROBBLES)
            }
          } else {
            root.lastError = Model.clampText(parsed.error || strings.t("error.scrobbleFailed"))
            if (parsed.queuedCount !== undefined) root.queuedCount = Number(parsed.queuedCount)
          }
        } else if (job.kind === "now-playing" && !parsed.ok) {
          root.lastError = Model.clampText(parsed.error || "")
        }
      }

      root.pumpQueue()
    }
  }

  // Bar icon button
  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰎈"
    foreground: root.barIconColor
    onPressed: function(buttonCode) {
      if (buttonCode === Qt.RightButton) {
        root.scrobblingEnabled = !root.scrobblingEnabled
      } else {
        root.toggle()
        if (root.opened) root.refreshStatus()
      }
    }
  }

  // Popup panel
  KeyboardPanel {
    id: panel
    anchorItem: button
    bar: root.bar
    owner: root
    open: root.opened
    contentWidth: Style.space(340)
    contentHeight: contentCol.implicitHeight + Style.space(20)

    ColumnLayout {
      id: contentCol
      width: parent ? parent.width : panel.contentWidth
      spacing: Style.space(12)

      // Header row
      RowLayout {
        Layout.fillWidth: true
        spacing: Style.space(8)

        ColumnLayout {
          Layout.fillWidth: true
          spacing: Style.space(2)

          PlainText {
            text: strings.t("panel.title")
            color: root.foreground
            font.family: root.fontFamily
            font.pixelSize: Style.font.heading
            font.weight: Font.DemiBold
          }

          PlainText {
            text: root.authenticated
              ? strings.t("status.connectedAs").arg(root.username || "Last.fm")
              : (root.configured ? strings.t("status.needsAuth") : strings.t("status.needsKeys"))
            color: root.authenticated ? root.dim : root.urgent
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
          }
        }

        Button {
          text: root.scrobblingEnabled ? strings.t("action.on") : strings.t("action.off")
          onClicked: root.scrobblingEnabled = !root.scrobblingEnabled
        }
      }

      // Now Playing card
      Rectangle {
        Layout.fillWidth: true
        implicitHeight: nowPlayingCol.implicitHeight + Style.space(20)
        radius: Style.space(8)
        color: Qt.rgba(root.foreground.r, root.foreground.g, root.foreground.b, 0.06)

        ColumnLayout {
          id: nowPlayingCol
          anchors.fill: parent
          anchors.margins: Style.space(10)
          spacing: Style.space(6)

          RowLayout {
            Layout.fillWidth: true
            PlainText {
              Layout.fillWidth: true
              text: root.currentTrackKey
                ? (root.isPlaying ? strings.t("nowPlaying.playing") : strings.t("nowPlaying.paused"))
                : strings.t("nowPlaying.nothing")
              color: root.dim
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
            }

            PlainText {
              visible: root.currentPlayerName !== ""
              text: root.currentPlayerName
              color: root.dim
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
            }
          }

          PlainText {
            visible: root.currentTrackKey !== ""
            Layout.fillWidth: true
            elide: Text.ElideRight
            text: root.currentTitle
            color: root.foreground
            font.family: root.fontFamily
            font.pixelSize: Style.font.body
            font.weight: Font.Medium
          }

          PlainText {
            visible: root.currentTrackKey !== ""
            Layout.fillWidth: true
            elide: Text.ElideRight
            text: root.currentAlbum
              ? (root.currentArtist + " — " + root.currentAlbum)
              : root.currentArtist
            color: root.dim
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
          }

          // Scrobble progress bar
          Rectangle {
            visible: root.currentTrackKey !== "" && root.authenticated
            Layout.fillWidth: true
            height: Style.space(4)
            radius: Style.space(2)
            color: Qt.rgba(root.foreground.r, root.foreground.g, root.foreground.b, 0.14)

            Rectangle {
              height: parent.height
              radius: parent.radius
              width: parent.width * root.scrobbleProgress
              color: root.scrobbledCurrent ? root.accent : root.foreground
              Behavior on width {
                NumberAnimation { duration: Style.duration(180); easing.type: Easing.OutCubic }
              }
            }
          }

          RowLayout {
            visible: root.currentTrackKey !== "" && root.authenticated
            Layout.fillWidth: true

            PlainText {
              Layout.fillWidth: true
              text: root.scrobbledCurrent
                ? strings.t("scrobble.done")
                : (root.scrobbleTargetSec < 0
                    ? strings.t("scrobble.tooShort")
                    : strings.t("scrobble.remaining").arg(Commons.I18n.formatNumber(Math.max(0, root.scrobbleTargetSec - root.elapsedSec))))
              color: root.scrobbledCurrent ? root.accent : root.dim
              font.family: root.fontFamily
              font.pixelSize: Style.font.caption
            }

            Button {
              visible: !root.scrobbledCurrent && root.authenticated
              text: strings.t("action.scrobbleNow")
              onClicked: root.sendScrobble(true)
            }
          }
        }
      }

      // Auth / setup section when not authenticated
      ColumnLayout {
        visible: !root.authenticated
        Layout.fillWidth: true
        spacing: Style.space(6)

        PlainText {
          Layout.fillWidth: true
          wrapMode: Text.Wrap
          text: root.configured
            ? strings.t("auth.instructionsReady")
            : strings.t("auth.instructionsKeys").arg(root.credentialsPath)
          color: root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
        }

        RowLayout {
          Layout.fillWidth: true
          spacing: Style.space(8)

          Button {
            visible: root.configured
            text: strings.t("action.connectLastfm")
            onClicked: root.startAuth()
          }

          Button {
            visible: root.pendingAuthToken !== ""
            text: strings.t("action.finishAuth")
            onClicked: root.finishAuth()
          }

          Button {
            text: strings.t("action.refresh")
            onClicked: root.refreshStatus()
          }
        }
      }

      // Status / error banners
      PlainText {
        visible: root.statusNotice !== ""
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: root.statusNotice
        color: root.accent
        font.family: root.fontFamily
        font.pixelSize: Style.font.caption
      }

      PlainText {
        visible: root.lastError !== ""
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: root.lastError
        color: root.urgent
        font.family: root.fontFamily
        font.pixelSize: Style.font.caption
      }

      // Recent scrobbles
      ColumnLayout {
        visible: root.recentScrobbles.length > 0
        Layout.fillWidth: true
        spacing: Style.space(4)

        PlainText {
          text: strings.tn("recent.header", root.recentScrobbles.length).arg(Commons.I18n.formatNumber(root.recentScrobbles.length))
          color: root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
          font.weight: Font.Medium
        }

        Repeater {
          model: root.recentScrobbles.slice(0, 5)
          delegate: PlainText {
            required property var modelData
            Layout.fillWidth: true
            elide: Text.ElideRight
            text: modelData.title + " — " + modelData.artist
            color: root.foreground
            font.family: root.fontFamily
            font.pixelSize: Style.font.caption
          }
        }
      }

      // Footer filter toggle & queue count
      RowLayout {
        Layout.fillWidth: true
        spacing: Style.space(8)

        Button {
          text: root.youtubeMusicOnly ? strings.t("filter.ytmOnly") : strings.t("filter.allPlayers")
          onClicked: root.youtubeMusicOnly = !root.youtubeMusicOnly
        }

        Item { Layout.fillWidth: true }

        PlainText {
          visible: root.queuedCount > 0
          text: strings.tn("queue.pending", root.queuedCount).arg(Commons.I18n.formatNumber(root.queuedCount))
          color: root.dim
          font.family: root.fontFamily
          font.pixelSize: Style.font.caption
        }
      }
    }
  }
}
