import QtQuick
import QtQuick.Controls.Basic
import "."

ApplicationWindow {
    id: win
    width: 1120; height: 760
    minimumWidth: 860; minimumHeight: 600
    visible: true
    title: "BuggyBot"
    color: Theme.bg
    property string page: "home"       // home, report, settings
    readonly property bool live: app.state === "waiting" || app.state === "recording"
    readonly property string mood: app.state === "recording" ? "recording" : app.state === "waiting" ? "waiting"
                                 : app.state === "processing" || app.state === "starting" ? "working" : "idle"

    Component.onCompleted: { Theme.still = app.reducedMotion; Theme.mode = Qt.binding(() => app.settings.theme) }

    function open(id) { app.view(id); page = "report" }

    onClosing: close => {
        if (app.state === "retake") {
            close.accepted = false
            app.toast("Finish the new recording first: use it or keep the old one.")
        } else if (app.state !== "idle" && app.state !== "paused" && trayAvailable) {
            close.accepted = false
            win.hide()
            pill.say("info", win.live ? "Still listening. Open me from the tray." : "Still working. Open me from the tray.")
        } else Qt.quit()
    }
    Connections {
        target: app
        function onShow() { win.show(); win.raise(); win.requestActivate() }
        function onToast(text) { toast.text = text; toast.shown = true; toastTimer.restart() }
        function onPill(kind, text) { pill.say(kind, text) }
        property string last: "idle"
        function onChanged() {
            if (app.state === last) return
            if (app.state === "waiting" && last === "starting") win.page = "home"
            if (app.state === "processing" && app.step === "transcribe" || (last === "processing" || last === "paused") && app.state === "idle" && app.viewed.id) win.page = "report"
            last = app.state
        }
        function onViewedChanged() { if (win.page === "report" && !app.viewed.id) win.page = "home" }
    }
    Shortcut { sequences: [StandardKey.Quit]; onActivated: win.close() }
    Shortcut { sequence: "Ctrl+,"; enabled: app.state !== "retake"; onActivated: win.page = "settings" }
    Shortcut { sequence: "Escape"; enabled: win.page !== "home"; onActivated: app.state === "retake" ? app.endRetake(false) : win.page = "home" }

    Pill { id: pill }

    Backdrop {
        id: backdrop
        anchors.fill: parent
        running: win.active && win.visible
        energy: win.mood === "recording" || win.mood === "working" ? 1 : win.mood === "waiting" ? 0.4 : 0
        level: app.level
        party: win.page === "home" ? 1 : 0.15
        center: win.page === "home" ? home.noseIn(backdrop) : Qt.point(width + 40, -60)
    }
    HoverHandler { id: pointer }

    Rectangle {
        id: side
        width: 252
        enabled: app.state !== "retake"   // the microphone is on: finish that first
        opacity: enabled ? 1 : 0.5
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
        color: Theme.panel
        Rectangle { anchors.right: parent.right; width: 1; height: parent.height; color: Theme.line }

        Row {
            id: brand
            x: 18; y: 18
            spacing: 11
            Image { source: "../assets/buggybot.svg"; sourceSize: Qt.size(76, 76); width: 38; height: 38 }
            Text { anchors.verticalCenter: parent.verticalCenter; text: "BuggyBot"; color: Theme.text; font { pixelSize: 19; weight: Font.Bold; letterSpacing: -0.3 } }
        }
        NavItem {
            id: navHome
            anchors { top: brand.bottom; topMargin: 20; left: parent.left; right: parent.right; margins: 12 }
            glyph: "mic"
            text: win.live ? "Running session" : app.state === "paused" ? "Paused session" : "New session"
            current: win.page === "home"
            onClicked: win.page = "home"
        }
        Text {
            id: histTitle
            anchors { top: navHome.bottom; topMargin: 20; left: parent.left; leftMargin: 24 }
            text: "Reports"
            color: Theme.soft
            font { pixelSize: 12; weight: Font.DemiBold }
        }
        ListView {
            id: hist
            anchors { top: histTitle.bottom; topMargin: 6; left: parent.left; right: parent.right; bottom: navSet.top; margins: 12 }
            clip: true
            spacing: 2
            model: app.sessions
            activeFocusOnTab: false
            ScrollBar.vertical: ScrollBar { policy: hist.contentHeight > hist.height ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
            delegate: NavItem {
                required property var modelData
                width: ListView.view.width
                current: win.page === "report" && app.viewed.id === modelData.id
                text: modelData.title || (modelData.id === app.busyId ? "Being written…" : "Not finished")
                sub: Qt.formatDateTime(new Date(modelData.started), "d MMM, hh:mm") + "  ·  "
                     + (modelData.title ? modelData.closed > 0 ? modelData.closed + " of " + modelData.bugs + " done" : modelData.bugs + (modelData.bugs === 1 ? " bug" : " bugs")
                                        : modelData.recordings + (modelData.recordings === 1 ? " recording" : " recordings"))
                warn: modelData.failed
                onClicked: win.open(modelData.id)
            }
            Text {
                visible: hist.count === 0
                width: hist.width - 24; x: 12; y: 4
                wrapMode: Text.Wrap
                text: "Finished reports appear here."
                color: Theme.soft
                font.pixelSize: 13
            }
        }
        NavItem {
            id: navSet
            anchors { bottom: parent.bottom; left: parent.left; right: parent.right; margins: 12 }
            glyph: "sliders"
            text: "Settings"
            current: win.page === "settings"
            onClicked: win.page = "settings"
        }
    }

    Item {
        anchors { left: side.right; right: parent.right; top: parent.top; bottom: parent.bottom }
        Home {
            id: home
            anchors.fill: parent
            visible: win.page === "home"
            mood: win.mood
            t: backdrop.t
            pointer: pointer.point.scenePosition
            onOpenReport: win.open(app.busyId)
        }
        Loader { anchors.fill: parent; active: win.page === "report"; sourceComponent: ReportView { t: backdrop.t } }
        Loader { anchors.fill: parent; active: win.page === "settings"; sourceComponent: SettingsView {} }
    }

    Rectangle {
        id: toast
        property string text
        property bool shown: false
        anchors { horizontalCenter: parent.horizontalCenter; horizontalCenterOffset: side.width / 2; bottom: parent.bottom; bottomMargin: shown ? 24 : 8 }
        width: Math.min(toastText.implicitWidth + 40, win.width - side.width - 48)
        height: toastText.height + 24
        radius: 14
        color: Theme.text
        opacity: shown ? 1 : 0
        visible: opacity > 0
        Accessible.role: Accessible.AlertMessage
        Accessible.name: text
        Behavior on opacity { NumberAnimation { duration: Theme.ms(180) } }
        Behavior on anchors.bottomMargin { NumberAnimation { duration: Theme.ms(220); easing.type: Easing.OutCubic } }
        Text { id: toastText; anchors.centerIn: parent; width: Math.min(implicitWidth, win.width - side.width - 88); wrapMode: Text.Wrap; text: toast.text; color: Theme.bg; font { pixelSize: 14; weight: Font.Medium } }
        Timer { id: toastTimer; interval: 4500; onTriggered: toast.shown = false }
    }
}
