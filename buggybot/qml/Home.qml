import QtQuick
import QtQuick.Controls.Basic

Item {
    id: home
    property string mood
    property real t
    property point pointer
    signal openReport()
    readonly property bool live: app.state === "waiting" || app.state === "recording"
    readonly property bool compact: app.items.length > 0
    function noseIn(target) {
        bot.width; bot.y; flick.contentY; home.width  // re-evaluate when these change
        return bot.mapToItem(target, bot.width / 2, bot.width * 139 / 256)
    }
    function plain(p) { return p.replace(/[!.\s]+$/, "") }

    Flickable {
        id: flick
        anchors.fill: parent
        contentHeight: Math.max(height, col.implicitHeight + 72)
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        Column {
            id: col
            width: Math.min(720, parent.width - 64)
            x: (parent.width - width) / 2
            y: Math.max(36, (flick.height - implicitHeight) / 2)
            spacing: 14

            Mascot {
                id: bot
                anchors.horizontalCenter: parent.horizontalCenter
                width: home.compact ? 150 : 232
                Behavior on width { NumberAnimation { duration: Theme.ms(400); easing.type: Easing.OutCubic } }
                mood: home.mood
                level: app.level
                t: home.t
                look: {
                    const c = bot.mapToItem(null, bot.width / 2, bot.width / 2)
                    const dx = home.pointer.x - c.x, dy = home.pointer.y - c.y, d = Math.max(1, Math.hypot(dx, dy))
                    return Qt.point(dx / d, dy / d)
                }
            }
            Column {
                width: parent.width
                spacing: 6
                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    text: ({ idle: "Found a bug? Just say it.", starting: "Waking up…", waiting: "I'm listening for my name",
                             recording: "Go on, describe the bug", paused: "Taking a break", processing: app.step === "media" ? "Finishing the last recording…" : "Writing your report…" })[app.state] ?? ""
                    color: Theme.text
                    font { pixelSize: 28; weight: Font.Bold; letterSpacing: -0.6 }
                    Accessible.role: Accessible.Heading
                }
                Text {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.Wrap
                    text: ({ idle: "Start a session, go back to your app, and call me when something breaks.",
                             starting: "Loading speech recognition. The very first start also downloads its model.",
                             waiting: "You can switch to the app you are testing now.",
                             recording: "Where are you, what did you do, what happened? I stop when you stop talking.",
                             processing: app.video.on ? "The video runs for " + app.video.seconds + " more seconds." : "This takes a moment.",
                             paused: "The microphone is off. Everything so far is saved, even if you close me." })[app.state] ?? ""
                    color: Theme.soft
                    font.pixelSize: 15
                }
            }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                topPadding: 6; bottomPadding: 12
                spacing: 10
                Btn {
                    big: true
                    primary: true
                    visible: app.state === "idle" || app.state === "starting"
                    enabled: app.state === "idle"
                    glyph: "mic"
                    text: "Start session"
                    onClicked: app.start()
                }
                Btn { big: true; primary: true; visible: app.state === "paused"; glyph: "mic"; text: "Continue session"; onClicked: app.start() }
                Btn { big: true; primary: home.live; visible: home.live || app.state === "paused"; glyph: "check"; text: "End session"; hint: "You can check the recordings before the report is written"; onClicked: app.end() }
                Btn { big: true; visible: app.state === "waiting"; glyph: "pause"; text: "Pause session"; onClicked: app.pause() }
                Btn { big: true; visible: app.state === "recording"; glyph: "stop"; text: "Stop recording"; onClicked: app.stopRecording() }
                Btn { big: true; visible: app.state === "processing" && app.step === "media" && app.video.on; glyph: "stop"; text: "Stop video now"; onClicked: app.stopVideo() }
                Btn { big: true; visible: app.state === "processing" && app.step !== "media"; glyph: "arrow"; text: "Show progress"; onClicked: home.openReport() }
            }

            Row {
                id: triggers
                width: parent.width
                spacing: 12
                visible: !home.compact
                Repeater {
                    model: [
                        { icon: "mic", say: home.plain(app.settings.phrase_record), does: "Records your description" },
                        { icon: "camera", say: home.plain(app.settings.phrase_screenshot), does: "Also captures the focused window" },
                        { icon: "film", say: home.plain(app.settings.phrase_video) + " 30", does: "Also films it for 30 seconds. Without a number, until “" + home.plain(app.settings.phrase_stop_video) + "”" }
                    ]
                    Card {
                        required property var modelData
                        width: (triggers.width - 24) / 3
                        height: 146
                        pad: 16
                        spacing: 7
                        Icon { name: modelData.icon; color: Theme.red; size: 22 }
                        Text { width: parent.width; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight; text: "“" + modelData.say + "”"; color: Theme.text; font { pixelSize: 15; weight: Font.DemiBold } }
                        Text { width: parent.width; wrapMode: Text.Wrap; text: modelData.does; color: Theme.soft; font.pixelSize: 13 }
                    }
                }
            }
            Card {
                id: clipCard
                readonly property var c: app.clipMode
                visible: home.live || !home.compact
                width: parent.width
                pad: 16
                Row {
                    width: parent.width
                    spacing: 14
                    Icon { id: clipIcon; name: "history"; color: clipCard.c.on ? Theme.nose : Theme.red; size: 22; anchors.verticalCenter: parent.verticalCenter }
                    Column {
                        width: parent.width - clipIcon.width - 14 - (clipOff.visible ? clipOff.width + 14 : 0)
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 4
                        Text {
                            width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText
                            text: clipCard.c.on ? "Clip mode is on: " + clipCard.c.title : "“" + home.plain(app.settings.phrase_clipmode) + "”"
                            color: Theme.text; font { pixelSize: 15; weight: Font.DemiBold }
                        }
                        Text {
                            width: parent.width; wrapMode: Text.Wrap; color: Theme.soft; font.pixelSize: 13
                            text: clipCard.c.lost ? "That window was closed. Its footage can still be clipped, and filming goes on when the app is back."
                                : (clipCard.c.on ? "The last 5 minutes are kept. " : "Always keeps the last 5 minutes. Bug already over? ") + "“" + home.plain(app.settings.phrase_clip) + " 60” saves the last 60 seconds"
                        }
                    }
                    Btn { id: clipOff; visible: clipCard.c.on; anchors.verticalCenter: parent.verticalCenter; glyph: "stop"; text: "End clip mode"; onClicked: app.stopClipMode() }
                }
            }
            Repeater {
                model: app.items.slice().reverse()
                Recording { required property var modelData; width: col.width; item: modelData; running: app.state === "recording" && modelData.n === app.items.length }
            }
        }
    }
}
