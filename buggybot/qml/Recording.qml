import QtQuick
import QtQuick.Controls.Basic
import QtMultimedia

// One recorded description: when, where, how long, with its pictures and a play button.
Rectangle {
    id: root
    property var item: ({})
    property bool running: false
    property bool editable: false     // offers recording again and deleting, and shows the media
    property real t: 0
    readonly property bool retaking: editable && app.retaking.audio === item.audio
    signal retake()
    signal remove(string media)       // a file name, or "" for the whole recording
    implicitHeight: col.implicitHeight + 28
    radius: 14
    color: Theme.panel
    border { width: 1; color: running || retaking ? Theme.nose : Theme.line }
    function time(s) { return Math.floor(s / 60) + ":" + String(Math.round(s % 60)).padStart(2, "0") }

    Connections {  // or the microphone would hear it
        target: app
        function onChanged() { if (app.state === "retake") player.item?.stop() }
    }
    Loader { id: player; active: false; sourceComponent: MediaPlayer { source: root.item.audioUrl; audioOutput: AudioOutput {} } }

    Column {
        id: col
        x: 16; y: 14
        width: parent.width - 32
        spacing: 10
        Item {
            width: parent.width
            height: 36
            Btn {
                id: play
                readonly property bool playing: player.item?.playbackState === MediaPlayer.PlayingState
                glyph: root.running ? "mic" : playing ? "pause" : "play"
                enabled: !root.running && app.state !== "retake"
                hint: playing ? "Pause" : "Play recording " + root.item.n
                onClicked: { player.active = true; playing ? player.item.pause() : player.item.play() }
            }
            Column {
                anchors { left: play.right; leftMargin: 12; right: badges.left; rightMargin: 12; verticalCenter: parent.verticalCenter }
                spacing: 1
                Text { width: parent.width; elide: Text.ElideRight; color: Theme.text; font { pixelSize: 14; weight: Font.DemiBold }
                       text: "Recording " + root.item.n + (root.running ? ", listening now" : root.retaking ? ", recording again" : "") }
                Text { width: parent.width; elide: Text.ElideRight; color: Theme.soft; font.pixelSize: 12
                       text: root.item.at + (root.item.window.title ? "  ·  " + root.item.window.title : "") }
            }
            Row {
                id: badges
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 12
                Icon { visible: root.item.shots.length > 0; name: "camera"; color: Theme.soft; anchors.verticalCenter: parent.verticalCenter; Accessible.name: "has a screenshot" }
                Icon { visible: root.item.videos.length > 0; name: "film"; color: Theme.soft; anchors.verticalCenter: parent.verticalCenter; Accessible.name: "has a video" }
                Text { visible: !root.running; text: root.time(root.item.seconds); color: Theme.soft; font { pixelSize: 13; features: { "tnum": 1 } } anchors.verticalCenter: parent.verticalCenter }
                Btn { visible: root.editable; enabled: app.state === "idle"; glyph: "mic"; text: "Record again"; onClicked: root.retake() }
                Btn { visible: root.editable; enabled: app.state === "idle"; glyph: "trash"; hint: "Delete recording " + root.item.n; onClicked: root.remove("") }
            }
        }
        Flow {
            visible: root.retaking
            width: parent.width
            spacing: 10
            Item { width: 44; height: 36; Nose { anchors.centerIn: parent; width: 22; state2: "recording"; t: root.t; level: app.level } }
            Text { height: 36; verticalAlignment: Text.AlignVCenter; rightPadding: 8; text: "Speak now  " + Math.floor(app.retaking.seconds / 60) + ":" + String(Math.floor(app.retaking.seconds % 60)).padStart(2, "0")
                   color: Theme.text; font { pixelSize: 14; weight: Font.DemiBold; features: { "tnum": 1 } } }
            Btn { primary: true; glyph: "check"; text: "Use new recording"; onClicked: app.endRetake(true) }
            Btn { glyph: "x"; text: "Keep the old one"; onClicked: app.endRetake(false) }
        }
        Words { visible: text !== ""; width: parent.width; text: root.item.text ?? ""; color: Theme.soft }
        Repeater {
            model: root.item.notes
            Row {
                required property string modelData
                spacing: 8
                Icon { name: "alert"; color: Theme.amber; size: 16; y: 1 }
                Text { width: col.width - 24; wrapMode: Text.Wrap; text: modelData; color: Theme.amber; font.pixelSize: 13 }
            }
        }
        Repeater {
            model: root.editable ? root.item.videos : []
            Column {
                required property string modelData
                width: col.width
                spacing: 8
                Clip { width: parent.width; source: root.item.audioUrl.replace(/[^/]*$/, parent.modelData) }
                Btn { enabled: app.state === "idle"; glyph: "trash"; text: "Delete only this video"; onClicked: root.remove(parent.modelData) }
            }
        }
        Repeater {
            model: root.editable ? root.item.shots : []
            Column {
                required property string modelData
                spacing: 8
                Shot { maxWidth: col.width; source: root.item.audioUrl.replace(/[^/]*$/, parent.modelData) }
                Btn { enabled: app.state === "idle"; glyph: "trash"; text: "Delete only this screenshot"; onClicked: root.remove(parent.modelData) }
            }
        }
    }
}
