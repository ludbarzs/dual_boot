import QtQuick
import Quickshell
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Scope {
  id: root

  property bool opened: false
  property int hoveredIndex: -1

  readonly property var slices: [
    { key: "t", icon: "󰎈", label: "TikTok", sub: "Brainrot sidebar", cmd: ["/home/arvils/.local/bin/brainrot-mode"] },
    { key: "m", icon: "󰝚", label: "Music", sub: "Search & Queue", cmd: ["foot", "--app-id=TUI.float", "-e", "/home/arvils/.local/bin/ytm-search"] },
    { key: "n", icon: "󰿎", label: "Nuvio", sub: "Watch on WS 6", cmd: ["foot", "--app-id=TUI.float", "-e", "/home/arvils/.local/bin/nuvio-quick"] },
    { key: "c", icon: "󰍹", label: "Cast TV", sub: "Samsung TV", cmd: ["/home/arvils/.local/bin/tv-stream"] },
    { key: "s", icon: "󰑴", label: "Study Mode", sub: "Hardcore WS 5", cmd: ["/home/arvils/.local/bin/study-mode"] },
    { key: "f", icon: "󰉋", label: "School", sub: "Find file (WS 5)", cmd: ["foot", "--app-id=TUI.float", "-e", "/home/arvils/.local/bin/school-find"] },
    { key: "d", icon: "󰄬", label: "Vim Todo", sub: "Floating notes", cmd: ["/home/arvils/.local/bin/todo-float"] },
    { key: "g", icon: "󰚩", label: "Gemini", sub: "Browser AI", cmd: ["/home/arvils/.local/bin/gemini-quick"] },
    { key: "e", icon: "󰹑", label: "Whiteboard", sub: "Snap -> Gemini", cmd: ["/home/arvils/.local/bin/whiteboard-ask"] },
    { key: "q", icon: "󰆍", label: "System AI", sub: "Top agy panel", cmd: ["/home/arvils/.local/bin/sys-ai-quick"] },
    { key: "i", icon: "󰄜", label: "Photos", sub: "Import from phone", cmd: ["foot", "--app-id=TUI.float", "-e", "/home/arvils/.local/bin/phone-import"] },
    { key: "p", icon: "󰈦", label: "Scan PDF", sub: "Phone -> PDF", cmd: ["foot", "--app-id=TUI.float", "-e", "/home/arvils/.local/bin/phone-pdf"] }
  ]

  // Extra keyboard-only hotkeys while the wheel is open
  readonly property var extraKeys: ({
    "F": ["foot", "--app-id=TUI.float", "-e", "/home/arvils/.local/bin/school-grep"],
    "T": ["foot", "--app-id=TUI.float", "-e", "/home/arvils/.local/bin/tv-play"],
    "N": ["/home/arvils/.local/bin/tv-nuvio", "--remote"],
    "y": ["foot", "--app-id=TUI.float", "-e", "/home/arvils/.local/bin/yt-search"],
    "Y": ["foot", "--app-id=TUI.float", "-e", "/home/arvils/.local/bin/tv-yt"],
    "u": ["/home/arvils/.local/bin/phone-push-url"],
    "v": ["/home/arvils/.local/bin/phone-clipboard"],
    "V": ["foot", "--app-id=TUI.float", "-e", "/home/arvils/.local/bin/phone-send"],
    "x": ["/home/arvils/.local/bin/phone-gallery"],
    "w": ["/home/arvils/.local/bin/switch-to-windows"],
    "/": ["/home/arvils/.local/bin/my-tour"]
  })

  function close() {
    opened = false
    hoveredIndex = -1
  }

  function toggle() {
    if (opened) {
      close()
    } else {
      hoveredIndex = -1
      opened = true
    }
  }

  function runCmd(cmd) {
    close()
    if (cmd && cmd.length > 0) {
      Quickshell.execDetached(["uwsm-app", "--"].concat(cmd))
    }
  }

  function triggerIndex(idx) {
    if (idx >= 0 && idx < slices.length) {
      runCmd(slices[idx].cmd)
    }
  }

  function triggerKey(ch) {
    if (!ch) return false
    for (var i = 0; i < slices.length; i++) {
      if (slices[i].key === ch) {
        runCmd(slices[i].cmd)
        return true
      }
    }
    if (extraKeys[ch]) {
      runCmd(extraKeys[ch])
      return true
    }
    return false
  }

  ShellIpc {
    target: "arvils.radial-wheel"

    function toggle(): void { root.toggle() }
    function open(): void { root.hoveredIndex = -1; root.opened = true }
    function close(): void { root.close() }
  }

  OverlayWindow {
    id: overlay
    shown: root.opened
    WlrLayershell.namespace: "arvils-radial-wheel"

    // Soft dark scrim; clicking anywhere outside the wheel dismisses it
    Rectangle {
      anchors.fill: parent
      color: Qt.rgba(0, 0, 0, 0.42)
    }

    MouseArea {
      anchors.fill: parent
      onClicked: root.close()
    }

    Item {
      id: wheelBox
      width: 680
      height: 680
      anchors.centerIn: parent
      focus: root.opened
      scale: root.opened ? 1.0 : 0.95
      opacity: root.opened ? 1.0 : 0.0

      Behavior on scale {
        NumberAnimation {
          duration: Style.duration(160)
          easing.type: Easing.Bezier
          easing.bezierCurve: Style.easeOut
        }
      }
      Behavior on opacity {
        NumberAnimation {
          duration: Style.duration(140)
          easing.type: Easing.OutCubic
        }
      }

      Keys.onEscapePressed: root.close()
      Keys.onPressed: function(event) {
        if (event.key === Qt.Key_Escape || event.key === Qt.Key_Space) {
          root.close()
          event.accepted = true
          return
        }
        var ch = event.text
        if (ch === "z" || ch === "Z") {
          root.close()
          event.accepted = true
          return
        }
        if (root.triggerKey(ch)) {
          event.accepted = true
        }
      }

      readonly property real cx: width / 2
      readonly property real cy: height / 2
      readonly property real innerR: 118
      readonly property real outerR: 308
      readonly property real labelR: 216
      readonly property int count: root.slices.length

      Connections {
        target: root
        function onHoveredIndexChanged() { wheelCanvas.requestPaint() }
        function onOpenedChanged() {
          if (root.opened) {
            wheelBox.forceActiveFocus()
            wheelCanvas.requestPaint()
          }
        }
      }

      Canvas {
        id: wheelCanvas
        anchors.fill: parent
        antialiasing: true

        onPaint: {
          var ctx = getContext("2d")
          ctx.reset()
          var cx = wheelBox.cx
          var cy = wheelBox.cy
          var innerR = wheelBox.innerR
          var outerR = wheelBox.outerR
          var n = wheelBox.count
          var step = (Math.PI * 2) / n
          var gap = 0.028

          var bg = Commons.Color.popups.background
          var accent = Commons.Color.accent
          var fg = Commons.Color.popups.text

          // Subtle outer tech halo
          ctx.beginPath()
          ctx.arc(cx, cy, outerR + 8, 0, Math.PI * 2)
          ctx.strokeStyle = Qt.rgba(accent.r, accent.g, accent.b, 0.25)
          ctx.lineWidth = 1.5
          ctx.stroke()

          for (var i = 0; i < n; i++) {
            var a0 = -Math.PI / 2 + i * step - step / 2 + gap
            var a1 = -Math.PI / 2 + (i + 1) * step - step / 2 - gap
            var active = (i === root.hoveredIndex)
            var rOut = active ? outerR + 10 : outerR

            ctx.beginPath()
            ctx.arc(cx, cy, rOut, a0, a1, false)
            ctx.arc(cx, cy, innerR, a1, a0, true)
            ctx.closePath()

            if (active) {
              ctx.fillStyle = Qt.rgba(accent.r, accent.g, accent.b, 0.92)
              ctx.fill()
              ctx.strokeStyle = Qt.rgba(1, 1, 1, 0.55)
              ctx.lineWidth = 1.5
              ctx.stroke()
            } else {
              ctx.fillStyle = Qt.rgba(bg.r, bg.g, bg.b, 0.90)
              ctx.fill()
              ctx.strokeStyle = Qt.rgba(fg.r, fg.g, fg.b, 0.16)
              ctx.lineWidth = 1.2
              ctx.stroke()
            }
          }

          // Center circular hub
          ctx.beginPath()
          ctx.arc(cx, cy, innerR - 8, 0, Math.PI * 2)
          ctx.fillStyle = Qt.rgba(bg.r, bg.g, bg.b, 0.96)
          ctx.fill()
          ctx.strokeStyle = root.hoveredIndex >= 0
            ? Qt.rgba(accent.r, accent.g, accent.b, 0.9)
            : Qt.rgba(fg.r, fg.g, fg.b, 0.22)
          ctx.lineWidth = 2
          ctx.stroke()
        }
      }

      // Slice icons & single-letter badges placed polar-style around the ring
      Repeater {
        model: root.slices
        Item {
          required property var modelData
          required property int index

          readonly property real angle: -Math.PI / 2 + index * ((Math.PI * 2) / wheelBox.count)
          readonly property bool isHovered: root.hoveredIndex === index
          readonly property real r: isHovered ? wheelBox.labelR + 5 : wheelBox.labelR

          x: wheelBox.cx + Math.cos(angle) * r - width / 2
          y: wheelBox.cy + Math.sin(angle) * r - height / 2
          width: 108
          height: 76

          Column {
            anchors.centerIn: parent
            spacing: 2

            Text {
              anchors.horizontalCenter: parent.horizontalCenter
              textFormat: Text.PlainText
              text: modelData.icon
              color: isHovered ? Commons.Color.popups.background : Commons.Color.popups.text
              font.family: Style.font.family
              font.pixelSize: 26
            }
            Text {
              anchors.horizontalCenter: parent.horizontalCenter
              textFormat: Text.PlainText
              text: modelData.label
              color: isHovered ? Commons.Color.popups.background : Commons.Color.popups.text
              font.family: Style.font.family
              font.pixelSize: 13
              font.bold: true
            }
            Text {
              anchors.horizontalCenter: parent.horizontalCenter
              textFormat: Text.PlainText
              text: "[" + modelData.key + "]"
              color: isHovered
                ? Qt.rgba(Commons.Color.popups.background.r, Commons.Color.popups.background.g, Commons.Color.popups.background.b, 0.9)
                : Commons.Color.accent
              font.family: Style.font.family
              font.pixelSize: 13
              font.bold: true
            }
          }
        }
      }

      // Center hub readout (shows hovered feature or default prompt)
      Column {
        anchors.centerIn: parent
        width: wheelBox.innerR * 1.7
        spacing: 4

        Text {
          anchors.horizontalCenter: parent.horizontalCenter
          textFormat: Text.PlainText
          text: root.hoveredIndex >= 0 ? root.slices[root.hoveredIndex].icon : "⚡"
          color: Commons.Color.accent
          font.family: Style.font.family
          font.pixelSize: 34
        }
        Text {
          anchors.horizontalCenter: parent.horizontalCenter
          textFormat: Text.PlainText
          text: root.hoveredIndex >= 0 ? root.slices[root.hoveredIndex].label : "QUICK WHEEL"
          color: Commons.Color.popups.text
          font.family: Style.font.family
          font.pixelSize: 16
          font.bold: true
        }
        Text {
          anchors.horizontalCenter: parent.horizontalCenter
          textFormat: Text.PlainText
          text: root.hoveredIndex >= 0
            ? root.slices[root.hoveredIndex].sub + "  [" + root.slices[root.hoveredIndex].key + "]"
            : "Click · Key · Esc"
          color: Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.72)
          font.family: Style.font.family
          font.pixelSize: 12
        }
      }

      // Polar hit-testing for hover + click on ring slices, center hub, or outside
      MouseArea {
        anchors.fill: parent
        hoverEnabled: true

        function sliceAt(mx, my) {
          var dx = mx - wheelBox.cx
          var dy = my - wheelBox.cy
          var dist = Math.sqrt(dx * dx + dy * dy)
          if (dist < wheelBox.innerR || dist > wheelBox.outerR + 14) return -1
          var n = wheelBox.count
          var step = (Math.PI * 2) / n
          var ang = Math.atan2(dy, dx) + Math.PI / 2 + step / 2
          while (ang < 0) ang += Math.PI * 2
          while (ang >= Math.PI * 2) ang -= Math.PI * 2
          return Math.floor(ang / step) % n
        }

        onPositionChanged: function(mouse) {
          root.hoveredIndex = sliceAt(mouse.x, mouse.y)
        }
        onExited: root.hoveredIndex = -1
        onClicked: function(mouse) {
          var idx = sliceAt(mouse.x, mouse.y)
          if (idx >= 0) {
            root.triggerIndex(idx)
          } else {
            root.close()
          }
        }
      }
    }
  }
}
