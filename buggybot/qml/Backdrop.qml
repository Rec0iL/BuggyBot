import QtQuick

Item {
    id: root
    property real t: 0
    property real energy: 0
    property real level: 0
    property point center: Qt.point(width / 2, 200)
    property bool running: true
    property real party: 1
    Behavior on party { NumberAnimation { duration: Theme.ms(500) } }
    Behavior on energy { NumberAnimation { duration: Theme.ms(700); easing.type: Easing.OutCubic } }
    Behavior on level { NumberAnimation { duration: Theme.ms(120) } }
    Behavior on center { PropertyAnimation { duration: Theme.ms(600); easing.type: Easing.InOutCubic } }
    // paused while you work in another window: BuggyBot should not cost your app any frames
    FrameAnimation { running: root.running && !Theme.still; onTriggered: root.t += frameTime * (0.7 + 0.5 * root.energy) }
    ShaderEffect {
        anchors.fill: parent
        property real time: root.t
        property size resolution: Qt.size(width, height)
        property point center: root.center
        property real energy: root.energy
        property real level: root.level
        property real party: root.party
        property real night: Theme.night
        fragmentShader: "bg.frag.qsb"
    }
}
