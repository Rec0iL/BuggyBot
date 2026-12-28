import QtQuick

// Text the user can select and copy.
TextEdit {
    readOnly: true
    selectByMouse: true
    activeFocusOnTab: false
    wrapMode: TextEdit.Wrap
    textFormat: TextEdit.PlainText
    color: Theme.text
    selectionColor: Theme.primary
    selectedTextColor: "white"
    font.pixelSize: 14
}
