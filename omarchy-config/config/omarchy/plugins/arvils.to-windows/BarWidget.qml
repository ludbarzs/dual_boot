import QtQuick
import QtQuick.Layouts
import Quickshell
import qs.Commons
import qs.Commons as Commons
import qs.Ui

BarWidget {
  id: root
  moduleName: "arvils.to-windows"

  property bool popupOpen: false

  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  function close() { popupOpen = false }

  Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: "󰍲"
    tooltipText: strings.t("tooltip")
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
    contentWidth: popup.fittedContentWidth(Style.space(260))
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
        text: strings.t("body")
        color: Commons.Color.popups.text
        font.family: Style.font.family
        font.pixelSize: Style.font.bodySmall
      }

      RowLayout {
        width: parent.width
        spacing: Style.space(8)

        Button {
          Layout.fillWidth: true
          text: strings.t("cancel")
          foreground: Commons.Color.popups.text
          accent: Commons.Color.accent
          fontFamily: Style.font.family
          onClicked: root.popupOpen = false
        }

        Button {
          Layout.fillWidth: true
          selected: true
          text: strings.t("confirm")
          foreground: Commons.Color.popups.text
          accent: Commons.Color.accent
          fontFamily: Style.font.family
          onClicked: {
            root.popupOpen = false
            Quickshell.execDetached(["/home/arvils/.local/bin/switch-to-windows"])
          }
        }
      }
    }
  }
}
