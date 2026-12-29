import QtQuick
import QtQuick.Window

// Small status bubble over the app you are testing. Never takes focus.
Window {
    id: pill
    property string message: ""
    property string kind: "info"
    property real t: 0
    readonly property bool recording: app.state === "recording"
    readonly property bool filming: app.video.on
    readonly property bool wanted: recording || filming || message !== ""
    transientParent: null          // stays when the main window is hidden in the tray
    flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.BypassWindowManagerHint | Qt.WindowDoesNotAcceptFocus | Qt.ToolTip
    color: "transparent"
    width: body.width + 48
    height: 108
    readonly property var target: {
        const w = app.window
        if (w && w.width)
            for (const s of Qt.application.screens) {
                const cx = w.x + w.width / 2, cy = w.y + w.height / 2
                if (cx >= s.virtualX && cx < s.virtualX + s.width && cy >= s.virtualY && cy < s.virtualY + s.height) return s
            }
        return Qt.application.screens[0]
    }
    x: target.virtualX + (target.width - width) / 2
    y: target.virtualY + target.height - height - 56
    visible: body.opacity > 0.01

    function say(kind, text) { pill.kind = kind; message = text; hide.interval = 1800 + text.length * 45; hide.restart() }
    Timer { id: hide; onTriggered: pill.message = "" }
    FrameAnimation { running: pill.visible; onTriggered: pill.t += frameTime }

    Rectangle {
        id: body
        anchors.centerIn: parent
        height: 56
        width: row.implicitWidth + 32
        radius: 28
        color: Theme.ink
        border { width: 1.5; color: pill.recording ? Theme.nose : "#55f6f1e6" }
        opacity: pill.wanted ? 1 : 0
        scale: pill.wanted ? 1 : 0.85
        Behavior on opacity { NumberAnimation { duration: Theme.ms(180) } }
        Behavior on scale { NumberAnimation { duration: Theme.ms(260); easing.type: Easing.OutBack } }
        Behavior on width { NumberAnimation { duration: Theme.ms(180); easing.type: Easing.OutCubic } }

        Row {
            id: row
            anchors.verticalCenter: parent.verticalCenter
            x: 16
            spacing: 12
            Nose {
                width: 26; t: pill.t; level: app.level
                anchors.verticalCenter: parent.verticalCenter
                state2: pill.recording ? "recording" : app.state === "waiting" ? "waiting" : "idle"
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: pill.message !== "" ? pill.message : pill.recording ? "Listening, describe the bug" : app.video.timed ? "Filming the window" : "Filming until “" + app.settings.phrase_stop_video.replace(/[!.\s]+$/, "") + "”"
                color: Theme.bone
                font { pixelSize: 15; weight: Font.DemiBold }
            }
            Row {  // live level, so you can see that you are heard
                visible: pill.recording
                anchors.verticalCenter: parent.verticalCenter
                spacing: 3
                Repeater {
                    model: 5
                    Rectangle {
                        required property int index
                        anchors.verticalCenter: parent.verticalCenter
                        width: 4; radius: 2
                        height: 5 + 22 * app.level * (0.55 + 0.45 * Math.sin(pill.t * 9 + index * 1.7))
                        color: Theme.nose
                    }
                }
            }
            PillAction { visible: pill.recording; glyph: "stop"; label: "Stop recording"; onTapped: app.stopRecording() }
            Rectangle { visible: pill.filming; width: 1; height: 26; color: "#44f6f1e6"; anchors.verticalCenter: parent.verticalCenter }
            Icon { visible: pill.filming; name: "film"; color: Theme.bone; size: 20; anchors.verticalCenter: parent.verticalCenter }
            Text {
                visible: pill.filming
                anchors.verticalCenter: parent.verticalCenter
                text: Math.floor(app.video.seconds / 60) + ":" + String(app.video.seconds % 60).padStart(2, "0")
                color: Theme.bone
                font { pixelSize: 15; weight: Font.DemiBold; features: { "tnum": 1 } }
            }
            PillAction { visible: pill.filming; glyph: "stop"; label: "Stop filming"; onTapped: app.stopVideo() }
        }
    }
    component PillAction: Rectangle {
        property string glyph
        property string label
        signal tapped()
        width: 32; height: 32; radius: 16
        anchors.verticalCenter: parent.verticalCenter
        color: ma.containsMouse ? "#40f6f1e6" : "#20f6f1e6"
        Accessible.role: Accessible.Button
        Accessible.name: label
        Accessible.onPressAction: tapped()
        Icon { anchors.centerIn: parent; name: parent.glyph; color: Theme.bone; size: 18 }
        MouseArea { id: ma; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: parent.tapped() }
    }
}
