import QtQuick
import Quickshell
import Quickshell.Io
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
  property bool popupOpen: false

  readonly property string homeDir: Quickshell.env("HOME") || ""
  readonly property string statePath: homeDir + "/.local/state/gemini-voice/state.json"
  readonly property string cliBin: homeDir + "/.local/bin/gemini-voice"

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

  function glyphText() {
    if (!voiceRunning) {
      return voiceStatus === "error" ? "󰙴 !" : "󰙴"
    }
    if (voiceMuted) return "󰍭"
    var base = "󰍬"
    if (voiceStatus === "speaking") base = "󰕾"
    else if (voiceStatus === "connecting" || voiceStatus === "thinking") base = "󱑽"
    return screenSharing ? (base + " 󰈈") : base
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

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.glyphText()
    active: root.voiceRunning || root.voiceStatus === "error"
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
          color: root.voiceRunning ? Commons.Color.bar.active : Commons.Color.popups.text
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
        text: strings.t("hint")
        color: Commons.Color.popups.text
        opacity: 0.55
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
      }
    }
  }
}
