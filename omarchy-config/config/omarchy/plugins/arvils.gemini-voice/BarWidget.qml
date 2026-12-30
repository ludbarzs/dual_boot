import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "arvils.gemini-voice"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  property bool voiceRunning: false
  property string voiceStatus: "idle"
  property bool voiceMuted: false
  property bool screenSharing: false
  property string lastUser: ""
  property string lastAssistant: ""
  property string lastTool: ""
  property string lastError: ""
  property real audioLevel: 0.0
  property int usagePct: 0
  property int usageTokens: 0
  property int usageBudget: 250000
  property int usageMinsLeft: 125
  property bool popupOpen: false

  readonly property string homeDir: Quickshell.env("HOME") || ""
  readonly property string statePath: homeDir + "/.local/state/gemini-voice/state.json"
  readonly property string cliBin: homeDir + "/.local/bin/gemini-voice"
  readonly property var hostWindow: root.QsWindow.window
  readonly property var hostScreen: hostWindow ? hostWindow.screen : null

  readonly property color accentTint: {
    if (voiceMuted) return Commons.Color.popups.text
    if (voiceStatus === "speaking" || voiceStatus === "thinking" || voiceStatus === "connecting")
      return Commons.Color.accent
    return Commons.Color.bar.active
  }

  function close() {
    popupOpen = false
  }

  function plainText(val, maxLen) {
    var s = String(val || "").replace(/[<>]/g, "").replace(/\s+/g, " ").trim()
    if (maxLen && s.length > maxLen) return s.slice(0, maxLen) + "…"
    return s
  }

  function parseState(raw) {
    try {
      var data = JSON.parse(String(raw || "{}"))
      root.voiceRunning = !!data.running
      root.voiceStatus = String(data.status || "idle")
      root.voiceMuted = !!data.muted
      root.screenSharing = !!data.screen_share
      root.lastUser = plainText(data.last_user, 200)
      root.lastAssistant = plainText(data.last_assistant, 260)
      root.lastTool = plainText(data.last_tool, 60)
      root.lastError = plainText(data.error, 200)
      root.audioLevel = Math.max(0.0, Math.min(1.0, Number(data.audio_level) || 0.0))
      root.usagePct = Math.max(0, Math.min(100, parseInt(data.usage_pct, 10) || 0))
      root.usageTokens = Math.max(0, parseInt(data.usage_tokens, 10) || 0)
      root.usageBudget = Math.max(1000, parseInt(data.usage_budget, 10) || 250000)
      root.usageMinsLeft = Math.max(0, parseInt(data.usage_mins_left, 10) || 0)
    } catch (e) {
      root.voiceRunning = false
      root.voiceStatus = "idle"
    }
  }

  function statusLabel() {
    if (voiceMuted && voiceRunning) return strings.t("statusMuted")
    if (voiceStatus === "connecting") return strings.t("statusConnecting")
    if (voiceStatus === "listening") return strings.t("statusListening")
    if (voiceStatus === "speaking") return strings.t("statusSpeaking")
    if (voiceStatus === "thinking") return strings.t("statusThinking")
    if (voiceStatus === "error") return strings.t("statusError")
    return strings.t("statusIdle")
  }

  function barText() {
    if (!voiceRunning) {
      return voiceStatus === "error" ? "󰙴 !" : "󰙴"
    }
    var icon = "󰍬"
    var word = strings.t("statusListening")
    if (voiceMuted) {
      icon = "󰍭"
      word = strings.t("statusMuted")
    } else if (voiceStatus === "speaking") {
      icon = "󰕾"
      word = strings.t("statusSpeaking")
    } else if (voiceStatus === "thinking") {
      icon = "󱑽"
      word = strings.t("statusThinking")
    } else if (voiceStatus === "connecting") {
      icon = "󱑽"
      word = strings.t("statusConnecting")
    }
    var label = icon + " " + word
    return screenSharing ? (label + " 󰈈") : label
  }

  function liveCaption() {
    if (voiceMuted) return ""
    if (voiceStatus === "thinking" && lastTool !== "") return strings.t("toolLabel") + ": " + lastTool
    if (voiceStatus === "speaking" && lastAssistant !== "") return lastAssistant
    if (lastUser !== "") return strings.t("youLabel") + ": " + lastUser
    return ""
  }

  function buildTooltip() {
    if (!voiceRunning) {
      if (voiceStatus === "error" && lastError !== "") return strings.t("tooltipError").arg(lastError)
      return strings.t("tooltipIdle")
    }
    if (voiceMuted) return strings.t("tooltipMuted")
    if (voiceStatus === "connecting") return strings.t("tooltipConnecting")
    if (voiceStatus === "speaking") return strings.t("tooltipSpeaking")
    if (voiceStatus === "thinking") return strings.t("tooltipThinking").arg(lastTool || "tool")
    if (screenSharing) return strings.t("tooltipListeningScreen")
    return strings.t("tooltipListening")
  }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  FileView {
    id: stateFile
    path: root.statePath
    watchChanges: true
    printErrors: false
    onLoaded: root.parseState(text())
    onFileChanged: reload()
  }

  // Highlighted pill behind the bar widget while Gemini Voice is active.
  Rectangle {
    id: activePill
    visible: root.voiceRunning
    anchors.fill: button
    anchors.topMargin: Style.space(3)
    anchors.bottomMargin: Style.space(3)
    radius: height / 2
    color: Qt.rgba(root.accentTint.r, root.accentTint.g, root.accentTint.b, 0.22)
    border.width: 1
    border.color: Qt.rgba(root.accentTint.r, root.accentTint.g, root.accentTint.b, 0.85)

    SequentialAnimation on opacity {
      running: root.voiceRunning && !root.voiceMuted && Style.duration(1) > 0
      loops: Animation.Infinite
      NumberAnimation { from: 1.0; to: 0.65; duration: Style.duration(850); easing.type: Easing.OutCubic }
      NumberAnimation { from: 0.65; to: 1.0; duration: Style.duration(850); easing.type: Easing.OutCubic }
    }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.barText()
    active: root.voiceRunning || root.voiceStatus === "error"
    activeColor: root.voiceRunning ? root.accentTint : (root.bar ? root.bar.urgent : Commons.Color.urgent)
    horizontalMargin: root.voiceRunning ? 10 : 8.5
    tooltipText: root.buildTooltip()
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.LeftButton) {
        Quickshell.execDetached([root.cliBin, "toggle"])
      } else if (mouseButton === Qt.RightButton) {
        root.popupOpen = !root.popupOpen
      } else if (mouseButton === Qt.MiddleButton) {
        Quickshell.execDetached([root.cliBin, "toggle-screen"])
      }
    }
  }

  // Floating bottom-center live HUD pill, mapped only while active.
  Loader {
    id: hudLoader
    active: root.voiceRunning && !!root.hostScreen

    sourceComponent: PanelWindow {
      id: hudWindow
      screen: root.hostScreen
      visible: true
      color: "transparent"

      WlrLayershell.namespace: "omarchy-gemini-voice-hud"
      WlrLayershell.layer: WlrLayer.Overlay
      WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
      exclusionMode: ExclusionMode.Ignore

      anchors {
        bottom: true
      }
      margins {
        bottom: Style.space(22)
      }

      implicitWidth: hudCard.implicitWidth + Style.space(12)
      implicitHeight: hudCard.implicitHeight + Style.space(12)

      property real wavePhase: 0

      Timer {
        interval: 85
        repeat: true
        running: root.voiceRunning && !root.voiceMuted && Style.duration(1) > 0
        onTriggered: hudWindow.wavePhase += (root.voiceStatus === "speaking" ? 0.55 : 0.28)
      }

      Rectangle {
        id: hudCard
        anchors.centerIn: parent
        implicitWidth: hudRow.implicitWidth + Style.space(26)
        implicitHeight: hudRow.implicitHeight + Style.space(16)
        radius: height / 2
        color: Qt.rgba(
          Commons.Color.popups.background.r,
          Commons.Color.popups.background.g,
          Commons.Color.popups.background.b,
          0.94
        )
        border.width: Math.max(1, Style.space(2))
        border.color: root.accentTint

        opacity: 1
        scale: 1
        Component.onCompleted: {
          if (Style.duration(1) > 0) {
            opacity = 0
            scale = 0.96
            enterAnim.start()
          }
        }

        ParallelAnimation {
          id: enterAnim
          NumberAnimation { target: hudCard; property: "opacity"; to: 1; duration: Style.duration(180); easing.type: Easing.OutCubic }
          NumberAnimation { target: hudCard; property: "scale"; to: 1; duration: Style.duration(180); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut }
        }

        Row {
          id: hudRow
          anchors.centerIn: parent
          spacing: Style.space(12)

          // 5-bar live voice waveform
          Row {
            anchors.verticalCenter: parent.verticalCenter
            spacing: Style.space(3)
            height: Style.space(22)

            Repeater {
              model: 5
              delegate: Rectangle {
                required property int index
                width: Style.space(3)
                radius: width / 2
                anchors.verticalCenter: parent.verticalCenter
                color: root.accentTint
                opacity: root.voiceMuted ? 0.4 : 1.0
                height: {
                  if (root.voiceMuted) return Style.space(4)
                  var envelope = [0.55, 0.85, 1.0, 0.85, 0.55][index] || 0.7
                  var ripple = 0.75 + 0.25 * Math.sin(hudWindow.wavePhase * 1.4 + index * 1.1)
                  if (root.voiceStatus === "thinking" || root.voiceStatus === "connecting") {
                    var thinkWave = (Math.sin(hudWindow.wavePhase + index * 0.85) + 1) * 0.5
                    return Style.space(5) + thinkWave * Style.space(10)
                  }
                  var lvl = Math.max(0.0, Math.min(1.0, root.audioLevel))
                  return Style.space(4) + lvl * envelope * ripple * Style.space(18)
                }

                Behavior on height {
                  NumberAnimation { duration: Style.duration(90); easing.type: Easing.OutCubic }
                }
              }
            }
          }

          // Status + live subtitle
          Column {
            anchors.verticalCenter: parent.verticalCenter
            spacing: Style.space(2)

            Row {
              spacing: Style.space(6)

              Text {
                textFormat: Text.PlainText
                text: strings.t("title")
                color: Commons.Color.popups.text
                font.family: Style.font.family
                font.pixelSize: Style.font.body
                font.bold: true
              }

              Text {
                textFormat: Text.PlainText
                text: "· " + root.statusLabel() + (root.screenSharing ? "  󰈈" : "")
                color: root.accentTint
                font.family: Style.font.family
                font.pixelSize: Style.font.body
                font.bold: true
              }
            }

            Text {
              visible: root.liveCaption() !== ""
              textFormat: Text.PlainText
              text: root.liveCaption()
              color: Commons.Color.popups.text
              opacity: 0.78
              font.family: Style.font.family
              font.pixelSize: Style.font.bodySmall
              elide: Text.ElideRight
              width: Math.min(implicitWidth, Style.space(340))
            }
          }

          // Interrupt / Skip button (silences speaking or cancels failing tool/turn)
          Rectangle {
            visible: root.voiceStatus === "speaking" || root.voiceStatus === "thinking" || root.voiceStatus === "connecting"
            anchors.verticalCenter: parent.verticalCenter
            width: Style.space(32)
            height: Style.space(32)
            radius: width / 2
            color: interruptHover.containsMouse
              ? Qt.rgba(Commons.Color.accent.r, Commons.Color.accent.g, Commons.Color.accent.b, 0.35)
              : Qt.rgba(Commons.Color.accent.r, Commons.Color.accent.g, Commons.Color.accent.b, 0.18)

            Text {
              anchors.centerIn: parent
              textFormat: Text.PlainText
              text: "󰖁"
              color: Commons.Color.accent
              font.family: Style.font.family
              font.pixelSize: Style.font.body
            }

            MouseArea {
              id: interruptHover
              anchors.fill: parent
              hoverEnabled: true
              cursorShape: Qt.PointingHandCursor
              onClicked: Quickshell.execDetached([root.cliBin, "interrupt"])
            }
          }

          // Quick Mute button
          Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: Style.space(32)
            height: Style.space(32)
            radius: width / 2
            color: muteHover.containsMouse
              ? Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.16)
              : Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.08)

            Text {
              anchors.centerIn: parent
              textFormat: Text.PlainText
              text: root.voiceMuted ? "󰍬" : "󰍭"
              color: Commons.Color.popups.text
              font.family: Style.font.family
              font.pixelSize: Style.font.body
            }

            MouseArea {
              id: muteHover
              anchors.fill: parent
              hoverEnabled: true
              cursorShape: Qt.PointingHandCursor
              onClicked: Quickshell.execDetached([root.cliBin, "mute"])
            }
          }

          // Quick Stop button
          Rectangle {
            anchors.verticalCenter: parent.verticalCenter
            width: Style.space(32)
            height: Style.space(32)
            radius: width / 2
            color: stopHover.containsMouse
              ? Qt.rgba(Commons.Color.bar.active.r, Commons.Color.bar.active.g, Commons.Color.bar.active.b, 0.35)
              : Qt.rgba(Commons.Color.bar.active.r, Commons.Color.bar.active.g, Commons.Color.bar.active.b, 0.2)

            Text {
              anchors.centerIn: parent
              textFormat: Text.PlainText
              text: "󰓛"
              color: Commons.Color.bar.active
              font.family: Style.font.family
              font.pixelSize: Style.font.body
            }

            MouseArea {
              id: stopHover
              anchors.fill: parent
              hoverEnabled: true
              cursorShape: Qt.PointingHandCursor
              onClicked: Quickshell.execDetached([root.cliBin, "stop"])
            }
          }
        }
      }
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(320))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
      width: parent.width
      spacing: Style.space(8)

      Row {
        width: parent.width
        spacing: Style.space(8)

        Text {
          textFormat: Text.PlainText
          text: strings.t("title")
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: Style.font.subtitle
          font.bold: true
        }

        Text {
          textFormat: Text.PlainText
          text: "· " + root.statusLabel()
          color: root.voiceRunning ? root.accentTint : Commons.Color.popups.text
          opacity: root.voiceRunning ? 1.0 : 0.7
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          anchors.verticalCenter: parent.verticalCenter
        }
      }

      Row {
        width: parent.width
        spacing: Style.space(6)

        Button {
          text: root.voiceRunning ? strings.t("stopBtn") : strings.t("startBtn")
          onClicked: Quickshell.execDetached([root.cliBin, "toggle"])
        }

        Button {
          text: root.screenSharing ? strings.t("screenOnBtn") : strings.t("screenOffBtn")
          onClicked: Quickshell.execDetached([root.cliBin, "toggle-screen"])
        }

        Button {
          visible: root.voiceRunning
          text: root.voiceMuted ? strings.t("unmuteBtn") : strings.t("muteBtn")
          onClicked: Quickshell.execDetached([root.cliBin, "mute"])
        }
      }

      Text {
        visible: root.lastTool !== "" && root.voiceRunning
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("toolLabel") + ": " + root.lastTool
        color: Commons.Color.bar.active
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
      }

      Text {
        visible: root.lastUser !== ""
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("youLabel") + ": " + root.lastUser
        color: Commons.Color.popups.text
        opacity: 0.85
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
      }

      Text {
        visible: root.lastAssistant !== ""
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("assistantLabel") + ": " + root.lastAssistant
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
      }

      Text {
        visible: root.lastError !== "" && root.voiceStatus === "error"
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: root.lastError
        color: Commons.Color.bar.active
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
      }

      Text {
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("usageLine").arg(Commons.I18n.formatNumber(root.usagePct)).arg(Commons.I18n.formatNumber(root.usageMinsLeft))
        color: root.usagePct >= 90 ? Commons.Color.bar.active : Commons.Color.popups.text
        opacity: 0.85
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
      }

      Rectangle {
        width: parent.width
        height: Style.space(4)
        radius: Style.space(2)
        color: Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.16)

        Rectangle {
          width: Math.max(0, Math.min(parent.width, parent.width * (root.usagePct / 100.0)))
          height: parent.height
          radius: parent.radius
          color: root.usagePct >= 70 ? Commons.Color.bar.active : Commons.Color.accent
        }
      }

      Text {
        width: parent.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: strings.t("hint")
        color: Commons.Color.popups.text
        opacity: 0.55
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
      }
    }
  }
}
