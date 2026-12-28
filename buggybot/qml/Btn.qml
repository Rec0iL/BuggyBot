import QtQuick
import QtQuick.Controls.Basic

Button {
    id: b
    property string glyph: ""
    property bool primary: false
    property bool big: false
    property bool flat2: false        // no outline until hovered
    property color tint: Theme.text
    property string hint: ""
    readonly property color ink: primary ? "white" : tint
    implicitHeight: big ? 48 : 36
    leftPadding: text ? (big ? 24 : 14) : 9
    rightPadding: leftPadding
    hoverEnabled: true
    opacity: enabled ? 1 : 0.45
    Accessible.name: text || hint
    HoverHandler { cursorShape: b.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor }
    ToolTip {
        visible: b.hovered && b.hint !== ""
        delay: 500
        text: b.hint
        contentItem: Text { text: b.hint; color: Theme.bg; font.pixelSize: 12 }
        background: Rectangle { color: Theme.text; radius: 6 }
    }
    background: Rectangle {
        radius: height / 2
        color: b.primary ? (b.hovered ? Qt.lighter(Theme.primary, 1.12) : Theme.primary)
                         : b.hovered ? Theme.hover : b.flat2 ? "transparent" : Theme.field
        border.width: b.primary || b.flat2 ? 0 : 1
        border.color: Theme.line
        scale: b.down ? 0.97 : 1
        Behavior on scale { NumberAnimation { duration: Theme.ms(110); easing.type: Easing.OutBack } }
        Behavior on color { ColorAnimation { duration: Theme.ms(120) } }
        Rectangle {  // keyboard focus ring
            anchors { fill: parent; margins: -4 }
            radius: height / 2
            color: "transparent"
            border { width: 2; color: Theme.text }
            visible: b.visualFocus
        }
    }
    contentItem: Item {
        implicitWidth: row.implicitWidth
        implicitHeight: row.implicitHeight
        Row {
            id: row
            anchors.centerIn: parent
            spacing: b.big ? 10 : 7
            Icon { visible: b.glyph !== ""; name: b.glyph; color: b.ink; size: b.big ? 20 : 17; anchors.verticalCenter: parent.verticalCenter }
            Text {
                visible: b.text !== ""
                text: b.text
                color: b.ink
                font { pixelSize: b.big ? 16 : 13; weight: Font.DemiBold }
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }
}
