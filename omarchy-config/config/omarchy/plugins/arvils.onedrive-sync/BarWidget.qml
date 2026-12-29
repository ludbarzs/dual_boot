import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "arvils.onedrive-sync"

  property bool syncing: false
  property bool failed: false
  property bool popupOpen: false
  property string lastLine: ""

  visible: syncing || failed
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  function close() { popupOpen = false }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Process {
    id: checker
    command: [
      "bash", "-c",
      "if ! systemctl --user is-active --quiet onedrive; then echo FAILED; exit 0; fi; " +
      "line=$(journalctl --user -u onedrive --since '10 seconds ago' --no-pager -o cat 2>/dev/null | grep -E 'Downloading|Uploading|Creating|Deleting|Moving|Starting a sync' | tail -n 1); " +
      "if [ -n \"$line\" ]; then printf 'SYNCING\\n%s\\n' \"$line\"; else echo IDLE; fi"
    ]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var lines = String(text || "").trim().split("\n")
        var status = lines[0] || "IDLE"
        root.failed = (status === "FAILED")
        root.syncing = (status === "SYNCING")
        root.lastLine = lines.slice(1).join(" ").slice(0, 140)
      }
    }
  }

  Timer {
    interval: 8000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: {
      if (!checker.running) checker.running = true
    }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.failed ? "󰅚" : "󰅟"
    active: root.failed
    tooltipText: root.failed ? strings.t("failed") : strings.t("syncing")
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.LeftButton) {
        root.popupOpen = !root.popupOpen
      }
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(300))
    contentHeight: popup.fittedContentHeight(column.implicitHeight)

    Column {
      id: column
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
        width: parent.width
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        text: root.failed ? strings.t("failed") : (root.lastLine !== "" ? root.lastLine : strings.t("idle"))
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
      }

      Button {
        width: parent.width
        text: strings.t("openFolder")
        foreground: Commons.Color.popups.text
        accent: Commons.Color.accent
        fontFamily: Style.font.family
        onClicked: {
          root.popupOpen = false
          Quickshell.execDetached(["xdg-open", Quickshell.env("HOME") + "/OneDrive"])
        }
      }
    }
  }
}
