import QtQuick
import QtQuick.Controls.Basic

Item {
    id: view
    property real t: 0
    readonly property var s: app.viewed
    readonly property var r: s.report ?? ({})
    readonly property bool has: r.bugs !== undefined
    readonly property bool editable: s.id !== undefined && !has && !busy
    readonly property bool busy: s.id !== undefined && s.id === app.busyId
    readonly property var stepNames: ["transcribe", "write"]

    function media(bug, key) {
        const out = []
        for (const n of bug.recordings) for (const u of (s.items[n - 1] ?? {})[key] ?? []) out.push(u)
        return out
    }

    // editing rebuilds the list; stay where the user was
    property real keepY: 0
    property string keepId: ""
    Connections {
        target: app
        function onViewedChanged() {
            if (view.keepId === view.s.id) Qt.callLater(() => { flick.contentY = Math.max(0, Math.min(view.keepY, flick.contentHeight - flick.height)) })
            else view.keepId = view.s.id ?? ""
        }
    }

    Flickable {
        id: flick
        onContentYChanged: if (moving || visibleArea.heightRatio < 1 && contentY > 0) view.keepY = contentY
        anchors.fill: parent
        contentHeight: col.implicitHeight + 80
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        Column {
            id: col
            y: 32
            width: Math.min(820, parent.width - 64)
            x: (parent.width - width) / 2
            spacing: 16

            // ---- head
            Text { text: view.s.started ? Qt.formatDateTime(new Date(view.s.started), "dddd, d MMMM yyyy, hh:mm") : ""; color: Theme.soft; font.pixelSize: 13 }
            Words {
                width: parent.width
                text: view.has ? view.r.title : view.busy ? "Writing your report…" : "Check your recordings"
                font { pixelSize: 27; weight: Font.Bold; letterSpacing: -0.5 }
                Accessible.role: Accessible.Heading
            }
            Words {
                visible: text !== ""; width: parent.width; color: Theme.soft; font.pixelSize: 15
                text: view.editable ? "Listen, record again or delete what went wrong." + (view.s.error ? "" : " Nothing has been sent to the AI yet.") : view.r.summary ?? ""
            }
            Flow {
                width: parent.width
                spacing: 8
                Btn { visible: view.editable; enabled: app.state === "idle" && view.s.items.length > 0; primary: true; glyph: "check"; text: view.s.error ? "Try again" : "Write report"; onClicked: app.write(view.s.id) }
                Btn { visible: view.editable; enabled: app.state === "idle"; glyph: "mic"; text: "Continue session"; hint: "Go back to listening and add more recordings"; onClicked: app.resume(view.s.id) }
                Btn { visible: view.has; primary: true; glyph: "copy"; text: "Copy as Markdown"; onClicked: app.copyMarkdown(view.s.id) }
                Btn { glyph: "folder"; text: "Open folder"; onClicked: app.open(view.s.id) }
                Btn { visible: view.has; enabled: app.state === "idle"; glyph: "refresh"; text: "Write again"; hint: "Uses the AI and options chosen in Settings"
                      onClicked: view.r.bugs.some(b => b.log.length > 0)
                          ? confirm.ask("Write this report again?", "The new report starts without status, notes and corrections. The current one is kept as report-old.json in the session's folder.", () => app.write(view.s.id), "Write again", "refresh")
                          : app.write(view.s.id) }
                Btn {
                    enabled: !view.busy && app.state !== "retake"; glyph: "trash"; text: view.has ? "Delete" : "Delete session"
                    onClicked: confirm.ask("Delete this session?", "The report, recordings, screenshots and videos are removed from this computer. This cannot be undone.", () => app.remove(view.s.id))
                }
            }

            // ---- progress
            Card {
                visible: view.busy
                width: parent.width
                Row {
                    spacing: 24
                    Mascot { width: 132; mood: "working"; t: view.t }
                    Column {
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 14
                        Repeater {
                            model: ["Turning speech into text", "Understanding it and writing the report"]
                            Row {
                                id: stepRow
                                required property int index
                                required property string modelData
                                readonly property int at: view.stepNames.indexOf(app.step)
                                readonly property bool done: at > index
                                readonly property bool now: at === index
                                spacing: 12
                                Rectangle {
                                    width: 24; height: 24; radius: 12
                                    color: stepRow.done ? Theme.text : "transparent"
                                    border { width: 2; color: stepRow.now ? Theme.nose : stepRow.done ? Theme.text : Theme.lineStrong }
                                    Icon { visible: stepRow.done; anchors.centerIn: parent; name: "check"; size: 15; color: Theme.bg }
                                    Rectangle {
                                        visible: stepRow.now; anchors.centerIn: parent; width: 10; height: 10; radius: 5; color: Theme.nose
                                        SequentialAnimation on opacity { running: stepRow.now && !Theme.still; loops: Animation.Infinite; NumberAnimation { to: 0.25; duration: 600 } NumberAnimation { to: 1; duration: 600 } }
                                    }
                                }
                                Text {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: stepRow.modelData + (stepRow.now && app.stepInfo ? "  ·  " + app.stepInfo : "")
                                    color: stepRow.now || stepRow.done ? Theme.text : Theme.soft
                                    font { pixelSize: 15; weight: stepRow.now ? Font.DemiBold : Font.Normal }
                                }
                            }
                        }
                    }
                }
            }

            // ---- failed
            Rectangle {
                visible: !view.busy && !!view.s.error
                width: parent.width
                height: fail.implicitHeight + 36
                radius: 16
                color: Theme.amberBg
                border { width: 1; color: Theme.fade(Theme.amber, 0.5) }
                Column {
                    id: fail
                    x: 20; y: 18
                    width: parent.width - 40
                    spacing: 12
                    Row {
                        spacing: 10
                        Icon { name: "alert"; color: Theme.amber; size: 20 }
                        Text { text: "The report could not be written"; color: Theme.text; font { pixelSize: 16; weight: Font.DemiBold } }
                    }
                    Words { width: parent.width; text: (view.s.error ?? "") + "\nYour recordings are safe." }
                    Btn { visible: view.has; primary: true; enabled: app.state === "idle"; glyph: "refresh"; text: "Try again"; onClicked: app.write(view.s.id) }
                }
            }

            // ---- bugs
            Card {
                visible: view.has && !view.busy && view.r.bugs.length === 0
                width: parent.width
                Text { width: parent.width; wrapMode: Text.Wrap; text: "No bug was described in these recordings."; color: Theme.text; font.pixelSize: 15 }
            }
            Repeater {
                model: view.busy ? [] : view.r.bugs ?? []
                Card {
                    id: bug
                    required property var modelData
                    required property int index
                    readonly property color sev: Theme.severity(modelData.severity)
                    readonly property string heard: modelData.recordings.map(n => (view.s.items[n - 1] ?? {}).heard ?? "").filter(x => x).join("\n\n")
                    width: col.width
                    pad: 24
                    spacing: 16

                    Row {
                        width: parent.width
                        spacing: 14
                        Words { width: parent.width - chip.width - 14; text: (bug.index + 1) + ". " + bug.modelData.title; font { pixelSize: 19; weight: Font.DemiBold; letterSpacing: -0.2 } }
                        Rectangle {
                            id: chip
                            width: chipRow.width + 22; height: 28; radius: 14
                            color: Theme.fade(bug.sev, 0.13)
                            Accessible.name: "Severity " + bug.modelData.severity
                            Row {
                                id: chipRow
                                anchors.centerIn: parent
                                spacing: 7
                                Row {  // one to four bars, so the level does not depend on colour
                                    anchors.verticalCenter: parent.verticalCenter
                                    spacing: 2
                                    Repeater {
                                        model: 4
                                        Rectangle {
                                            required property int index
                                            readonly property int n: ["low", "medium", "high", "critical"].indexOf(bug.modelData.severity)
                                            width: 3; height: 5 + index * 2.5; radius: 1
                                            anchors.bottom: parent.bottom
                                            color: index <= n ? bug.sev : Theme.fade(bug.sev, 0.3)
                                        }
                                    }
                                }
                                Text { text: bug.modelData.severity.charAt(0).toUpperCase() + bug.modelData.severity.slice(1); color: bug.sev; font { pixelSize: 13; weight: Font.DemiBold } }
                            }
                        }
                    }
                    Row {
                        spacing: 8
                        Pick {
                            width: 150
                            name: "Status of bug " + (bug.index + 1)
                            model: [{ id: "open", name: "Open" }, { id: "in_progress", name: "In progress" }, { id: "fixed", name: "Fixed" }, { id: "wont_fix", name: "Won't fix" }]
                            selected: bug.modelData.status
                            onPicked: id => app.setStatus(view.s.id, bug.modelData.id, id)
                        }
                        Btn {
                            visible: Object.keys(bug.modelData.original).length > 0
                            anchors.verticalCenter: parent.verticalCenter
                            glyph: "refresh"; text: "Restore original"; hint: "Undo all corrections to this bug's text"
                            onClicked: app.restoreBug(view.s.id, bug.modelData.id)
                        }
                        Btn {
                            readonly property bool now: app.hearing === bug.modelData.id
                            visible: bug.modelData.recordings.length > 0
                            enabled: app.hearing === ""
                            anchors.verticalCenter: parent.verticalCenter
                            glyph: "mic"; text: now ? "Gemini is listening…" : bug.heard ? "Let Gemini hear it again" : "Let Gemini hear it"
                            hint: "Sends what you said about this bug as sound to Google, through Antigravity"
                            onClicked: app.hear(view.s.id, bug.modelData.id)
                        }
                    }
                    Part { label: "Where"; body: bug.modelData.where }
                    Part { label: "Steps to reproduce"; body: bug.modelData.steps.map((x, i) => (i + 1) + ".  " + x).join("\n") }
                    Row {
                        width: parent.width
                        spacing: 24
                        Part { width: (parent.width - 24) / 2; label: "What happens"; body: bug.modelData.actual }
                        Part { width: (parent.width - 24) / 2; label: "What should happen"; body: bug.modelData.expected }
                    }
                    Part { visible: bug.modelData.notes !== ""; label: "Notes"; body: bug.modelData.notes }
                    Part { visible: bug.heard !== ""; label: "What Gemini heard"; body: bug.heard }

                    Flow {
                        visible: shots.count > 0
                        width: parent.width
                        spacing: 12
                        Repeater {
                            id: shots
                            model: view.media(bug.modelData, "shotUrls")
                            Shot { required property string modelData; source: modelData; maxWidth: bug.width - 48 }
                        }
                    }
                    Repeater {
                        model: view.media(bug.modelData, "videoUrls")
                        Clip { required property string modelData; source: modelData; width: bug.width - 48 }
                    }
                    Column {
                        visible: bug.modelData.corrections.length > 0
                        width: parent.width
                        spacing: 6
                        Text { text: "Misheard words I corrected"; color: Theme.soft; font { pixelSize: 12; weight: Font.DemiBold } }
                        Flow {
                            width: parent.width
                            spacing: 6
                            Repeater {
                                model: bug.modelData.corrections
                                Rectangle {
                                    required property var modelData
                                    width: Math.min(fix.implicitWidth + 20, bug.width - 48); height: fix.height + 10; radius: 8
                                    color: Theme.field
                                    Text { id: fix; anchors.centerIn: parent; width: Math.min(implicitWidth, bug.width - 68); wrapMode: Text.Wrap; textFormat: Text.PlainText
                                           text: modelData.heard + "  →  " + (modelData.understood || "?"); color: Theme.text; font.pixelSize: 13 }
                                }
                            }
                        }
                    }
                    Column {
                        visible: bug.modelData.history.length > 0
                        width: parent.width
                        spacing: 8
                        Text { text: "History"; color: Theme.soft; font { pixelSize: 12; weight: Font.DemiBold } }
                        Repeater {
                            model: bug.modelData.history
                            Column {
                                id: entry
                                required property var modelData
                                width: bug.width - 48
                                spacing: 2
                                Text { width: parent.width; elide: Text.ElideRight; textFormat: Text.PlainText; color: Theme.soft; font.pixelSize: 12
                                       text: entry.modelData.by + "  ·  " + Qt.formatDateTime(new Date(entry.modelData.at), "d MMM, hh:mm") }
                                Words { width: parent.width; text: entry.modelData.text; font.pixelSize: 14 }
                            }
                        }
                    }
                }
            }

            // ---- originals
            Column {
                width: parent.width
                spacing: 10
                visible: (view.s.items ?? []).length > 0
                Btn {
                    id: orig
                    visible: !view.editable
                    checkable: true
                    checked: !view.has || view.busy
                    flat2: true
                    leftPadding: 4
                    glyph: "chevron"
                    text: "Original recordings (" + (view.s.items ?? []).length + ")"
                }
                Text {
                    visible: (view.r.unused ?? []).length > 0 && !view.busy
                    width: parent.width; wrapMode: Text.Wrap
                    text: "Not part of any bug: recording " + (view.r.unused ?? []).join(", ")
                    color: Theme.amber; font.pixelSize: 13
                }
                Repeater {
                    model: view.editable || orig.checked ? view.s.items ?? [] : []
                    Recording {
                        required property var modelData
                        width: col.width; item: modelData; editable: view.editable; t: view.t
                        onRetake: app.retake(view.s.id, modelData.audio)
                        onRemove: media => {
                            const what = media === "" ? "recording " + modelData.n : modelData.videos.includes(media) ? "this video" : "this screenshot"
                            const extra = modelData.videos.length + modelData.shots.length > 0
                            confirm.ask("Delete " + what + "?", (media !== "" ? "What you said stays. " : extra ? "Its video and screenshots go too. " : "") + "This cannot be undone.",
                                        () => app.removeItem(view.s.id, modelData.audio, media))
                        }
                    }
                }
            }
        }
    }

    component Part: Column {
        property string label
        property string body
        width: parent.width
        spacing: 4
        Text { text: parent.label; color: Theme.soft; font { pixelSize: 12; weight: Font.DemiBold } }
        Words { width: parent.width; text: parent.body || "Not stated"; color: parent.body ? Theme.text : Theme.soft; font.italic: !parent.body }
    }

    Dialog {
        id: confirm
        property string head
        property string body
        property var action
        property string yes
        property string yesGlyph
        function ask(h, b, a, y = "Delete", g = "trash") { head = h; body = b; action = a; yes = y; yesGlyph = g; open() }
        anchors.centerIn: parent
        width: 420
        modal: true
        padding: 24
        background: Rectangle { radius: 18; color: Theme.solid; border { width: 1; color: Theme.line } }
        Overlay.modal: Rectangle { color: "#99000000" }
        contentItem: Column {
            spacing: 12
            Text { text: confirm.head; color: Theme.text; font { pixelSize: 18; weight: Font.Bold } }
            Text { width: parent.width; wrapMode: Text.Wrap; color: Theme.soft; font.pixelSize: 14
                   text: confirm.body }
            Row {
                anchors.right: parent.right
                topPadding: 8
                spacing: 8
                Btn { id: keep; text: confirm.yes === "Delete" ? "Keep" : "Cancel"; onClicked: confirm.close() }
                Btn { primary: true; glyph: confirm.yesGlyph; text: confirm.yes; onClicked: { confirm.close(); confirm.action() } }
            }
        }
        onOpened: keep.forceActiveFocus()
    }
}
