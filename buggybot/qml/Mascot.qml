import QtQuick
import QtQuick.Effects

// BuggyBot. Follows the pointer with its eyes, talks along with the microphone, and comes apart while it works.
Item {
    id: bot
    property string mood: "idle"       // idle, waiting, recording, working, sad
    property real level: 0
    property real t: 0
    property point look: Qt.point(0, 0)  // -1..1
    readonly property real u: width / 256
    height: width
    Accessible.role: Accessible.Graphic
    Accessible.name: "BuggyBot, " + mood

    property real apart: 0
    property real intro: Theme.still ? 0 : 1   // assembles itself on first sight
    NumberAnimation on intro { running: !Theme.still; to: 0; duration: 1100; easing.type: Easing.OutBack; easing.overshoot: 1.1 }
    SequentialAnimation on apart {
        running: bot.mood === "working" && !Theme.still
        loops: Animation.Infinite
        NumberAnimation { to: 1; duration: 900; easing.type: Easing.InOutCubic }
        PauseAnimation { duration: 500 }
        NumberAnimation { to: 0; duration: 520; easing.type: Easing.InBack }
        PauseAnimation { duration: 700 }
        onStopped: together.start()
    }
    NumberAnimation { id: together; target: bot; property: "apart"; to: 0; duration: Theme.ms(400); easing.type: Easing.OutBack }

    component Piece: Item {
        id: piece
        property string art
        property real dx: 0
        property real dy: 0
        property real turn: 0
        property real phase: 0
        readonly property real amount: bot.apart + bot.intro * 1.6
        width: bot.width; height: bot.height
        x: (dx * amount + Math.sin(bot.t * 1.7 + phase) * 4 * bot.apart) * bot.u
        y: (dy * amount + Math.cos(bot.t * 1.4 + phase) * 4 * bot.apart) * bot.u
        rotation: turn * amount
        Image {
            visible: piece.art !== ""
            anchors.fill: parent
            source: piece.art ? "../assets/" + piece.art + ".svg" : ""
            sourceSize: Qt.size(bot.width * 1.5, bot.height * 1.5)
            smooth: true
        }
    }

    // gentle breathing
    transform: Translate { y: Math.sin(bot.t * 1.3) * 3 * bot.u }

    Piece { art: "bone1"; dx: -26; dy: -22; turn: -70; phase: 1; rotation: turn * amount + (bot.mood === "recording" ? Math.sin(bot.t * 5) * 2.5 : 0) }
    Piece { art: "bone2"; dx: 26; dy: -22; turn: 70; phase: 2; rotation: turn * amount - (bot.mood === "recording" ? Math.sin(bot.t * 5) * 2.5 : 0) }
    Piece { art: "antennae"; dy: -34; phase: 3; rotation: Math.sin(bot.t * 2.1) * (bot.mood === "waiting" || bot.mood === "recording" ? 3 : 1) }
    Piece { art: "jaw"; dy: 34; turn: 9; phase: 4; y: (dy * amount + 9 * bot.level) * bot.u }
    Piece {
        dy: -8; turn: -5; phase: 5; art: "head"
        component Eye: Item {
            property real cx
            property real side
            width: bot.width; height: bot.height
            x: side * 18 * bot.apart * bot.u
            Image {
                anchors.fill: parent
                source: "../assets/" + (parent.side < 0 ? "eyel" : "eyer") + ".svg"
                sourceSize: Qt.size(bot.width * 1.5, bot.height * 1.5)
                transform: Scale { origin.x: cx * bot.u; origin.y: 112 * bot.u; yScale: blink.open * (bot.mood === "sad" ? 0.55 : 1); xScale: 1 }
                property real cx: parent.cx
            }
            Rectangle {
                readonly property real r: bot.mood === "recording" ? 7 : 5.5
                visible: blink.open > 0.6
                width: r * 2 * bot.u; height: width; radius: width / 2
                color: "white"
                x: (parent.cx + 5 * bot.look.x + 2) * bot.u - width / 2
                y: (108 + 7 * bot.look.y) * bot.u - height / 2
                Behavior on x { NumberAnimation { duration: Theme.ms(120) } }
                Behavior on y { NumberAnimation { duration: Theme.ms(120) } }
            }
        }
        Eye { cx: 98; side: -1 }
        Eye { cx: 158; side: 1 }
    }
    QtObject {
        id: blink
        property real open: 1
        property var loop: SequentialAnimation {
            running: !Theme.still && bot.visible
            loops: Animation.Infinite
            PauseAnimation { duration: 3600 }
            NumberAnimation { target: blink; property: "open"; to: 0.08; duration: 70 }
            NumberAnimation { target: blink; property: "open"; to: 1; duration: 110 }
            PauseAnimation { duration: 5200 }
            NumberAnimation { target: blink; property: "open"; to: 0.08; duration: 70 }
            NumberAnimation { target: blink; property: "open"; to: 1; duration: 110 }
            NumberAnimation { target: blink; property: "open"; to: 0.08; duration: 70 }
            NumberAnimation { target: blink; property: "open"; to: 1; duration: 110 }
        }
    }
    Piece {
        dy: 16; dx: 10; phase: 6
        Nose {
            x: 128 * bot.u - width / 2; y: 139 * bot.u - height / 2
            width: 48 * bot.u
            t: bot.t
            level: bot.level
            state2: bot.mood === "recording" ? "recording" : bot.mood === "idle" || bot.mood === "sad" ? "idle" : "waiting"
        }
    }
}
