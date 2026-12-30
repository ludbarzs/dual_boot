import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "arvils.phone-battery"

  property bool connected: false
  property int batteryLevel: -1
  property bool charging: false
  property string deviceId: ""

  visible: connected && batteryLevel >= 0
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  Process {
    id: poller
    command: [
      "bash", "-c",
      "id=$(kdeconnect-cli -a --id-only 2>/dev/null | head -n 1); " +
      "if [ -z \"$id\" ]; then echo OFFLINE; exit 0; fi; " +
      "out=$(busctl --user get-property org.kde.kdeconnect \"/modules/kdeconnect/devices/${id}/battery\" org.kde.kdeconnect.device.battery charge isCharging 2>/dev/null); " +
      "charge=$(printf '%s\\n' \"$out\" | awk 'NR==1 && $1==\"i\" {print $2}'); " +
      "chg=$(printf '%s\\n' \"$out\" | awk 'NR==2 && $1==\"b\" {print $2}'); " +
      "if [ -z \"$charge\" ]; then echo OFFLINE; exit 0; fi; " +
      "printf 'OK %s %s %s\\n' \"$id\" \"$charge\" \"${chg:-false}\""
    ]
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        var line = String(text || "").trim()
        var parts = line.split(/\s+/)
        if (parts.length === 4 && parts[0] === "OK" && /^[A-Za-z0-9_-]{1,64}$/.test(parts[1])) {
          var lvl = parseInt(parts[2], 10)
          if (!isNaN(lvl) && lvl >= 0 && lvl <= 100) {
            root.deviceId = parts[1]
            root.batteryLevel = lvl
            root.charging = (parts[3] === "true")
            root.connected = true
            return
          }
        }
        root.connected = false
        root.batteryLevel = -1
        root.charging = false
        root.deviceId = ""
      }
    }
  }

  Timer {
    interval: 30000
    running: true
    repeat: true
    triggeredOnStart: true
    onTriggered: {
      if (!poller.running) poller.running = true
    }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: (root.charging ? "󱎗 " : "󰄜 ") + Commons.I18n.formatNumber(root.batteryLevel) + "%"
    active: !root.charging && root.batteryLevel <= 15
    tooltipText: (root.charging ? strings.t("tooltipCharging") : strings.t("tooltip"))
      .arg(Commons.I18n.formatNumber(root.batteryLevel))
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.LeftButton && root.deviceId !== "") {
        Quickshell.execDetached(["kdeconnect-cli", "-d", root.deviceId, "--ring"])
        Quickshell.execDetached(["omarchy-notification-send", "-t", "3000", strings.t("ringTitle"), strings.t("ringBody")])
      } else if (mouseButton === Qt.RightButton) {
        if (!poller.running) poller.running = true
      }
    }
  }
}
