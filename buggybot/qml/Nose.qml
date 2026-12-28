import QtQuick
import QtQuick.Effects

// The status light: hollow = off, solid = waiting for a trigger, pulsing with a halo = recording.
Item {
    id: nose
    property string state2: "idle"
    property real t: 0
    property real level: 0
    readonly property bool rec: state2 === "recording"
    height: width
    Repeater {  // two thin rings that travel outwards, so the face stays visible
        model: 2
        Rectangle {
            required property int index
            readonly property real go: Theme.still ? 0.35 + 0.35 * index : (nose.t * 0.9 + index * 0.5) % 1
            anchors.centerIn: parent
            width: nose.width * (1.05 + go * (0.6 + 0.7 * nose.level)); height: width; radius: width / 2
            color: "transparent"
            border { width: Math.max(1.5, nose.width * 0.07); color: Theme.nose }
            opacity: nose.rec ? (1 - go) * 0.9 : 0
        }
    }
    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: nose.state2 === "idle" ? Theme.bone : Theme.nose
        border { width: Math.max(1.5, nose.width * 0.085); color: Theme.ink }
        scale: nose.rec ? 1 + 0.12 * nose.level : 1
        Behavior on color { ColorAnimation { duration: Theme.ms(300) } }
        Rectangle {
            visible: nose.state2 === "idle"
            anchors { fill: parent; margins: nose.width * 0.17 }
            radius: width / 2
            color: "transparent"
            border { width: Math.max(1.5, nose.width * 0.11); color: Theme.nose }
        }
        Rectangle {
            visible: nose.state2 !== "idle"
            x: parent.width * 0.24; y: parent.height * 0.22
            width: parent.width * 0.26; height: parent.height * 0.18; radius: height / 2
            rotation: -30
            color: "white"; opacity: 0.75
        }
    }
}
