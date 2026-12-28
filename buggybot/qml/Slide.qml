import QtQuick
import QtQuick.Controls.Basic

Slider {
    id: s
    property string name
    implicitHeight: 28
    Accessible.name: name
    background: Rectangle {
        x: s.leftPadding; y: s.topPadding + s.availableHeight / 2 - 2
        width: s.availableWidth; height: 4; radius: 2
        color: Theme.fade(Theme.lineStrong, 0.45)
        Rectangle { width: s.visualPosition * parent.width; height: 4; radius: 2; color: Theme.nose }
    }
    handle: Rectangle {
        x: s.leftPadding + s.visualPosition * (s.availableWidth - width)
        y: s.topPadding + s.availableHeight / 2 - height / 2
        width: 20; height: 20; radius: 10
        color: Theme.nose
        border { width: s.visualFocus ? 3 : 2; color: s.visualFocus ? Theme.text : Theme.ink }
        scale: s.pressed ? 1.15 : 1
        Behavior on scale { NumberAnimation { duration: Theme.ms(100) } }
    }
}
