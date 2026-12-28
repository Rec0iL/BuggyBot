import QtQuick
import QtQuick.Controls.Basic

TextField {
    id: f
    property string name
    property bool bad: false
    implicitHeight: 38
    leftPadding: 12; rightPadding: 12
    color: Theme.text
    placeholderTextColor: Theme.soft
    selectionColor: Theme.primary
    selectedTextColor: "white"
    selectByMouse: true
    font.pixelSize: 14
    Accessible.name: name
    background: Rectangle { radius: 10; color: Theme.field; border { width: f.activeFocus || f.bad ? 2 : 1; color: f.bad ? Theme.amber : f.activeFocus ? Theme.text : Theme.lineStrong } }
}
