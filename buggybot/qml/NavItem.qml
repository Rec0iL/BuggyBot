import QtQuick
import QtQuick.Controls.Basic

ItemDelegate {
    id: n
    property string glyph: ""
    property string sub: ""
    property bool current: false
    property bool warn: false
    implicitHeight: sub ? 54 : 40
    padding: 0
    Accessible.name: text + (sub ? ", " + sub : "")
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    background: Rectangle {
        radius: 10
        color: n.current ? Theme.fade(Theme.nose, 0.14) : n.hovered ? Theme.hover : "transparent"
        border { width: n.visualFocus ? 2 : 0; color: Theme.text }
        Rectangle { visible: n.current; x: 0; width: 3; height: parent.height - 18; radius: 2; color: Theme.nose; anchors.verticalCenter: parent.verticalCenter }
    }
    contentItem: Item {
        Icon { id: ic; visible: n.glyph !== ""; name: n.glyph; x: 12; anchors.verticalCenter: parent.verticalCenter; color: n.current ? Theme.red : Theme.soft }
        Column {
            x: n.glyph ? 42 : 12
            width: parent.width - x - (n.warn ? 34 : 12)
            anchors.verticalCenter: parent.verticalCenter
            spacing: 2
            Text { width: parent.width; elide: Text.ElideRight; text: n.text; color: Theme.text; font { pixelSize: 14; weight: n.current ? Font.DemiBold : Font.Medium } }
            Text { visible: n.sub !== ""; width: parent.width; elide: Text.ElideRight; text: n.sub; color: Theme.soft; font.pixelSize: 12 }
        }
        Icon { visible: n.warn; name: "alert"; size: 16; color: Theme.amber; anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter } }
    }
}
