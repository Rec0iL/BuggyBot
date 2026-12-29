import QtQuick
import QtQuick.Shapes

// 24 px line icons.
Item {
    id: root
    property string name: ""
    property color color: Theme.text
    property real size: 18
    implicitWidth: size
    implicitHeight: size
    readonly property var paths: ({
        mic: "M12 3a3 3 0 0 0-3 3v5a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3Z M5.500 11a6.500 6.500 0 0 0 13 0 M12 17.500V21 M8.500 21h7",
        camera: "M4 8h3.200l1.600-2.500h6.400L16.800 8H20a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1Z M12 10a3.300 3.300 0 1 0 0 6.600a3.300 3.300 0 0 0 0-6.600Z",
        film: "M4 6h10.500a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Z M15.500 10.500L21 7.500v9l-5.500-3",
        history: "M4.500 12a7.500 7.500 0 1 0 2.300-5.400L4 9 M4 4.500V9h4.500 M12 8v4.500l3 1.800",
        play: "M8 5.500v13l10.500-6.500Z", pause: "M9 6v12 M15 6v12",
        stop: "M7 7h10v10H7Z",
        folder: "M3 7a1 1 0 0 1 1-1h5l2 2.500h9a1 1 0 0 1 1 1V18a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1Z",
        copy: "M9 9h10a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H9a1 1 0 0 1-1-1V10a1 1 0 0 1 1-1Z M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1",
        trash: "M4 7h16 M9.500 7V4.500h5V7 M6 7l1 13h10l1-13 M10 11v5.500 M14 11v5.500",
        sliders: "M4 7h9 M17 7h3 M15 4.800v4.400 M4 17h3 M11 17h9 M9 14.800v4.400",
        check: "M5 12.500l4.500 4.500L19 7.500", alert: "M12 4L2.800 19.500h18.400Z M12 10v4.500 M12 17v.2",
        refresh: "M19.500 12a7.500 7.500 0 1 1-2.300-5.400L20 9 M20 4.500V9h-4.500",
        chevron: "M6 9.500l6 6 6-6", plus: "M12 5v14 M5 12h14", x: "M6 6l12 12 M18 6L6 18",
        arrow: "M5 12h14 M13 6l6 6-6 6"
    })
    Shape {
        width: 24; height: 24
        scale: root.size / 24
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: root.color
            strokeWidth: 1.8
            fillColor: root.name === "play" || root.name === "stop" ? root.color : "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: root.paths[root.name] ?? "" }
        }
    }
}
