import QtQuick
import QtQuick.Controls.Basic

// Drop-down over [{id, name}].
ComboBox {
    id: c
    property string name
    property string selected
    signal picked(string id)
    textRole: "name"
    valueRole: "id"
    implicitHeight: 38
    Accessible.name: name
    function sync() { currentIndex = Math.max(0, (model ?? []).findIndex(m => m.id === selected)) }
    onModelChanged: sync()
    onSelectedChanged: sync()
    Component.onCompleted: sync()
    onActivated: picked(currentValue)
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    background: Rectangle { radius: 10; color: c.hovered ? Theme.hover : Theme.field; border { width: c.visualFocus ? 2 : 1; color: c.visualFocus ? Theme.text : Theme.lineStrong } }
    contentItem: Text { leftPadding: 12; rightPadding: 34; verticalAlignment: Text.AlignVCenter; elide: Text.ElideRight; text: c.displayText; color: Theme.text; font.pixelSize: 14 }
    indicator: Icon { name: "chevron"; size: 16; color: Theme.soft; x: c.width - 28; y: (c.height - 16) / 2 }
    delegate: ItemDelegate {
        id: d
        required property var modelData
        required property int index
        width: c.width - 12
        height: 36
        highlighted: c.highlightedIndex === index
        background: Rectangle { radius: 8; color: d.highlighted ? Theme.hover : "transparent" }
        contentItem: Row {
            spacing: 8
            Icon { name: "check"; size: 15; color: Theme.red; opacity: c.currentIndex === d.index ? 1 : 0; anchors.verticalCenter: parent.verticalCenter }
            Text { width: parent.width - 23; elide: Text.ElideRight; anchors.verticalCenter: parent.verticalCenter; text: d.modelData.name; color: Theme.text; font.pixelSize: 14 }
        }
    }
    popup: Popup {
        y: c.height + 4
        width: c.width
        implicitHeight: Math.min(contentItem.implicitHeight + 12, 320)
        padding: 6
        background: Rectangle { radius: 12; color: Theme.solid; border { width: 1; color: Theme.line } }
        contentItem: ListView { clip: true; implicitHeight: contentHeight; model: c.popup.visible ? c.delegateModel : null; currentIndex: c.highlightedIndex; ScrollBar.vertical: ScrollBar {} }
    }
}
