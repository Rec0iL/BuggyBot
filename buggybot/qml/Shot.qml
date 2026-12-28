import QtQuick

// A screenshot; a click opens it full size.
Rectangle {
    id: shot
    property string source
    property real maxWidth: 400
    width: Math.min(img.implicitWidth * 230 / Math.max(1, img.implicitHeight), maxWidth); height: 230
    radius: 8; clip: true
    color: Theme.field
    border { width: activeFocus ? 2 : 1; color: activeFocus ? Theme.text : Theme.line }
    activeFocusOnTab: true
    Accessible.role: Accessible.Button
    Accessible.name: "Screenshot, open full size"
    Keys.onReturnPressed: app.open(source)
    Image { id: img; anchors { fill: parent; margins: 1 } source: shot.source; fillMode: Image.PreserveAspectFit; sourceSize.height: 460; asynchronous: true; mipmap: true }
    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: app.open(shot.source) }
}
