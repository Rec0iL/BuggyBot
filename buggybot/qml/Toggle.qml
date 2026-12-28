import QtQuick
import QtQuick.Controls.Basic

Switch {
    id: sw
    property string name
    implicitWidth: 48; implicitHeight: 28
    padding: 0
    Accessible.name: name
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    indicator: Rectangle {
        width: 48; height: 28; radius: 14
        color: sw.checked ? Theme.primary : Theme.field
        border { width: sw.visualFocus ? 2 : 1; color: sw.visualFocus ? Theme.text : sw.checked ? Theme.primary : Theme.lineStrong }
        Behavior on color { ColorAnimation { duration: Theme.ms(150) } }
        Rectangle {
            x: sw.checked ? 23 : 3; y: 3; width: 22; height: 22; radius: 11
            color: sw.checked ? "white" : Theme.lineStrong
            Behavior on x { NumberAnimation { duration: Theme.ms(160); easing.type: Easing.OutBack } }
        }
    }
    contentItem: Item {}
}
