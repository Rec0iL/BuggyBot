import QtQuick

Rectangle {
    default property alias content: col.data
    property alias spacing: col.spacing
    property real pad: 20
    implicitHeight: col.implicitHeight + pad * 2
    radius: 16
    color: Theme.panel
    border { width: 1; color: Theme.line }
    Column {
        id: col
        x: parent.pad; y: parent.pad
        width: parent.width - parent.pad * 2
        spacing: 12
    }
}
