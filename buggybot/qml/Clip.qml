import QtQuick
import QtMultimedia

// A video with its controls.
Column {
    id: vid
    property string source
    spacing: 8
    Rectangle {
        width: parent.width; height: Math.min(420, width * 9 / 16)
        radius: 8; color: "black"; clip: true
        VideoOutput { id: out; anchors.fill: parent }
        MediaPlayer {
            id: mp
            source: vid.source; videoOutput: out
            Component.onCompleted: pause()  // shows the first picture
        }
        Rectangle {
            anchors.centerIn: parent
            width: 64; height: 64; radius: 32
            color: "#cc141216"
            visible: mp.playbackState !== MediaPlayer.PlayingState
            Icon { anchors.centerIn: parent; name: "play"; size: 30; color: "white" }
        }
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: mp.playbackState === MediaPlayer.PlayingState ? mp.pause() : mp.play() }
    }
    Row {
        width: parent.width
        spacing: 10
        Btn {
            id: vplay
            glyph: mp.playbackState === MediaPlayer.PlayingState ? "pause" : "play"
            hint: "Play or pause the video"
            onClicked: mp.playbackState === MediaPlayer.PlayingState ? mp.pause() : mp.play()
        }
        Slide { width: parent.width - vplay.width - vopen.width - 20; anchors.verticalCenter: parent.verticalCenter; name: "Position in the video"
                from: 0; to: Math.max(1, mp.duration); value: mp.position; onMoved: mp.position = value }
        Btn { id: vopen; glyph: "arrow"; hint: "Open in your video player"; onClicked: app.open(vid.source) }
    }
}
