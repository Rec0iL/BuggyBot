pragma Singleton
import QtQuick

// Ink, bone and one red nose. Everything derives from `night`, so switching themes cross-fades.
QtObject {
    id: theme
    property string mode: "auto"
    property bool still: false      // reduced motion
    readonly property bool dark: mode === "dark" || (mode === "auto" && Qt.styleHints.colorScheme === Qt.ColorScheme.Dark)
    property real night: dark ? 1 : 0
    Behavior on night { enabled: !theme.still; NumberAnimation { duration: 450; easing.type: Easing.InOutSine } }

    function mix(a, b) {
        const x = Qt.color(a), y = Qt.color(b), t = night
        return Qt.rgba(x.r + (y.r - x.r) * t, x.g + (y.g - x.g) * t, x.b + (y.b - x.b) * t, x.a + (y.a - x.a) * t)
    }
    function fade(c, alpha) { return Qt.rgba(c.r, c.g, c.b, alpha) }
    function ms(n) { return still ? 0 : n }

    readonly property color bg: mix("#f4ede0", "#0e0d10")
    readonly property color panel: mix("#f2fffdf8", "#e6171519")     // cards, slightly see-through
    readonly property color solid: mix("#fffdf8", "#1e1b20")         // popups, pill
    readonly property color line: mix("#24141216", "#26f6f1e6")
    readonly property color lineStrong: mix("#7a6f66", "#8d857c")
    readonly property color field: mix("#0d141216", "#12f6f1e6")
    readonly property color hover: mix("#14141216", "#1cf6f1e6")
    readonly property color text: mix("#1a171c", "#f6f1e6")
    readonly property color soft: mix("#5f5750", "#b3aba1")
    readonly property color red: mix("#c91f1a", "#ff5a4d")           // text and icons
    readonly property color nose: "#ec2a24"
    readonly property color primary: mix("#cf211b", "#d92a23")       // behind white text
    readonly property color amber: mix("#8a5200", "#f0b54a")
    readonly property color amberBg: mix("#fbeccb", "#33270f")
    readonly property color green: mix("#1c6b42", "#7fd0a0")
    readonly property color blue: mix("#2c5b91", "#8dbcf0")
    readonly property color bone: "#f6f1e6"
    readonly property color ink: "#141216"

    function severity(s) { return s === "critical" ? red : s === "high" ? amber : s === "medium" ? blue : soft }
}
