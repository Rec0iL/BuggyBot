import QtQuick
import QtQuick.Controls.Basic

Item {
    id: view
    readonly property var s: app.settings
    readonly property var m: app.models[s.agent]
    onSChanged: if (m.state === "unknown") app.loadModels(s.agent)
    Component.onCompleted: if (m.state === "unknown") app.loadModels(s.agent)

    Flickable {
        id: flick
        anchors.fill: parent
        contentHeight: col.implicitHeight + 80
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        Column {
            id: col
            y: 32
            width: Math.min(720, parent.width - 64)
            x: (parent.width - width) / 2
            spacing: 16
            Text { text: "Settings"; color: Theme.text; font { pixelSize: 27; weight: Font.Bold; letterSpacing: -0.5 } Accessible.role: Accessible.Heading }
            Text { visible: app.state !== "idle"; width: parent.width; wrapMode: Text.Wrap; color: Theme.amber; font.pixelSize: 14
                   text: "A session is running. Triggers, microphone and pause length apply from the next one." }

            Card {
                width: parent.width
                Title { text: "Triggers" }
                Phrase { label: "Describe a bug"; key: "record" }
                Phrase { label: "With a screenshot"; key: "screenshot" }
                Phrase { label: "With a video"; key: "video"; help: "Say the length after it, for example “30” or “2 minutes”. Without one, it films until you stop it." }
                Phrase { label: "Stop the video"; key: "stop_video" }
                Line {}
                Phrase { label: "Start clip mode"; key: "clipmode"; help: "Keeps the last 5 minutes of the window you are in, so you still have proof when a bug is already over." }
                Phrase { label: "Save a clip"; key: "clip"; help: "Say how far back, for example “60” or “2 minutes”. Without a length, it saves the last 60 seconds." }
                Phrase { label: "End clip mode"; key: "clipmode_off"; help: "Better a phrase you never say by accident." }
                Line {}
                Row {
                    width: parent.width
                    spacing: 14
                    Btn {
                        id: tryBtn
                        glyph: "mic"
                        text: app.test.state === "listening" ? "Say a trigger now…" : app.test.state === "loading" ? "One moment…" : "Try it"
                        enabled: app.state === "idle" && app.test.state !== "listening" && app.test.state !== "loading"
                        onClicked: app.testPhrases()
                    }
                    Rectangle {
                        visible: app.test.state === "listening"
                        anchors.verticalCenter: parent.verticalCenter
                        width: 120; height: 6; radius: 3; color: Theme.field
                        Rectangle { width: parent.width * app.level; height: 6; radius: 3; color: Theme.nose; Behavior on width { NumberAnimation { duration: Theme.ms(80) } } }
                    }
                    Row {
                        visible: app.test.state === "done" || app.test.state === "error"
                        width: parent.width - tryBtn.width - 14
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 8
                        Icon { name: app.test.match ? "check" : "alert"; color: app.test.match ? Theme.green : Theme.amber; anchors.verticalCenter: parent.verticalCenter }
                        Text {
                            width: parent.width - 26; wrapMode: Text.Wrap; font.pixelSize: 14; textFormat: Text.PlainText
                            color: app.test.match ? Theme.green : Theme.amber
                            text: app.test.state === "error" ? app.test.heard
                                : !app.test.heard ? "I heard nothing. Check the microphone below."
                                : "Heard “" + app.test.heard + "”" + (app.test.match ? ", that works" : ", which is not a trigger")
                        }
                    }
                }
            }

            Card {
                width: parent.width
                Title { text: "Listening" }
                Setting { label: "Microphone"; Pick { width: 320; name: "Microphone"; model: app.mics; selected: view.s.mic; onPicked: id => app.set("mic", id) } }
                Setting {
                    label: "Stop after a pause of"
                    Row {
                        spacing: 12
                        Slide { width: 240; name: "Pause length in seconds"; from: 1; to: 6; stepSize: 0.5; snapMode: Slider.SnapAlways; value: view.s.silence; onMoved: app.set("silence", value) }
                        Value { text: view.s.silence.toFixed(1) + " s" }
                    }
                }
                Setting {
                    label: "Chimes"
                    Row {
                        spacing: 12
                        Slide { enabled: view.s.chime; opacity: enabled ? 1 : 0.4; width: 180; name: "Chime volume"; from: 0.05; to: 1; value: view.s.chime_volume
                                onMoved: app.set("chime_volume", value); onPressedChanged: if (!pressed) app.playSound("listening"); anchors.verticalCenter: parent.verticalCenter }
                        Toggle { name: "Chimes"; checked: view.s.chime; onToggled: { app.set("chime", checked); app.playSound("listening") } }
                    }
                }
                Setting {
                    label: "You speak"
                    Pick { width: 320; name: "Spoken language"; selected: view.s.language; onPicked: id => app.set("language", id)
                           model: [{ id: "auto", name: "Detect automatically" }, { id: "en", name: "English" }, { id: "de", name: "German" }, { id: "fr", name: "French" },
                                   { id: "es", name: "Spanish" }, { id: "it", name: "Italian" }, { id: "nl", name: "Dutch" }, { id: "pl", name: "Polish" }, { id: "pt", name: "Portuguese" }] }
                }
            }

            Card {
                width: parent.width
                Title { text: "Report" }
                Setting {
                    label: "Written by"
                    Row {
                        spacing: 8
                        Repeater {
                            model: [["claude", "Claude"], ["agy", "Antigravity"]]
                            Choice { required property var modelData; text: modelData[1]; checked: view.s.agent === modelData[0]; onClicked: app.set("agent", modelData[0]) }
                        }
                    }
                }
                Notice { visible: view.s.agent === "agy"; text: "Antigravity can read files on this computer while it writes. BuggyBot refuses everything it asks permission for, but cannot switch reading off. Claude can only open the pictures BuggyBot gives it." }
                Notice { visible: view.m.state === "error"; text: view.m.error }
                Setting {
                    label: "Model"
                    Pick { width: 320; name: "Model"; enabled: view.m.state === "ok"; opacity: enabled ? 1 : 0.5; selected: view.s["model_" + view.s.agent]; onPicked: id => app.set("model_" + view.s.agent, id)
                           model: [{ id: "", name: view.m.state === "loading" ? "Checking…" : "Its own default" }].concat(view.m.list) }
                }
                Setting {
                    label: "Report language"
                    Pick { width: 320; name: "Report language"; selected: view.s.report_language; onPicked: id => app.set("report_language", id)
                           model: ["English", "German", "Same as spoken"].map(x => ({ id: x, name: x })) }
                }
                Setting {
                    label: "Let the AI see screenshots"
                    help: "Helps it fix misheard names. Claude opens the screenshots and video stills (up to four per video) that it needs, Antigravity gets up to 20 of them. What they see goes to the AI provider. Transcripts are always sent, videos never, and your voice only when you press “Let Gemini hear it” on a bug. Agents connected to BuggyBot follow it too: off means no pictures or video frames for them."
                    Toggle { name: "Let the AI see screenshots"; checked: view.s.send_images; onToggled: app.set("send_images", checked) }
                }
                Column {
                    width: parent.width
                    spacing: 6
                    Label2 { text: "What are you testing?" }
                    Text { width: parent.width; wrapMode: Text.Wrap; color: Theme.soft; font.pixelSize: 13; text: "The app's name and special words, so they are understood correctly. Optional." }
                    TextArea {
                        id: notes
                        width: parent.width; height: 84
                        text: view.s.notes
                        onTextChanged: if (activeFocus) app.set("notes", text)
                        wrapMode: TextArea.Wrap
                        color: Theme.text; placeholderTextColor: Theme.soft; selectionColor: Theme.primary; selectedTextColor: "white"
                        placeholderText: "PixelForge, an image editor. Terms: layer mask, alpha, export dialog"
                        font.pixelSize: 14; padding: 12
                        KeyNavigation.priority: KeyNavigation.BeforeItem
                        KeyNavigation.tab: themeRow
                        Accessible.name: "What are you testing?"
                        background: Rectangle { radius: 10; color: Theme.field; border { width: notes.activeFocus ? 2 : 1; color: notes.activeFocus ? Theme.text : Theme.lineStrong } }
                    }
                }
            }

            Card {
                width: parent.width
                Title { text: "Appearance" }
                Setting {
                    label: "Theme"
                    Row {
                        id: themeRow
                        spacing: 8
                        Repeater {
                            model: [["auto", "Like the desktop"], ["light", "Light"], ["dark", "Dark"]]
                            Choice { required property var modelData; text: modelData[1]; checked: view.s.theme === modelData[0]; onClicked: app.set("theme", modelData[0]) }
                        }
                    }
                }
            }
        }
    }

    component Title: Text { color: Theme.text; font { pixelSize: 17; weight: Font.DemiBold } Accessible.role: Accessible.Heading }
    component Label2: Text { color: Theme.text; font { pixelSize: 14; weight: Font.Medium } }
    component Value: Text { width: 48; anchors.verticalCenter: parent.verticalCenter; color: Theme.text; font { pixelSize: 14; features: { "tnum": 1 } } }
    component Line: Rectangle { width: parent.width; height: 1; color: Theme.line }
    component Notice: Row {
        property string text
        width: parent.width
        spacing: 8
        Icon { name: "alert"; color: Theme.amber; size: 16; y: 2 }
        Text { width: parent.width - 24; wrapMode: Text.Wrap; textFormat: Text.PlainText; text: parent.text; color: Theme.amber; font.pixelSize: 13 }
    }
    component Setting: Item {
        id: st
        property string label
        property string help
        default property alias control: slot.data
        width: parent.width
        height: Math.max(40, texts.implicitHeight, slot.childrenRect.height)
        Column {
            id: texts
            anchors.verticalCenter: parent.verticalCenter
            width: parent.width - slot.width - 20
            spacing: 3
            Label2 { width: parent.width; wrapMode: Text.Wrap; text: st.label }
            Text { visible: st.help !== ""; width: parent.width; wrapMode: Text.Wrap; text: st.help; color: Theme.soft; font.pixelSize: 13 }
        }
        Item { id: slot; anchors { right: parent.right; verticalCenter: parent.verticalCenter } width: childrenRect.width; height: childrenRect.height }
    }
    component Choice: Btn {
        checkable: false
        property bool checked2: checked
        tint: checked ? Theme.red : Theme.text
        glyph: checked ? "check" : ""
        Accessible.role: Accessible.RadioButton
        Accessible.checked: checked
    }
    component Phrase: Column {
        id: ph
        property string label
        property string key
        property string help
        property string problem
        width: parent.width
        spacing: 5
        Item {
            width: parent.width; height: 38
            Label2 { anchors.verticalCenter: parent.verticalCenter; text: ph.label }
            Entry {
                anchors.right: parent.right
                width: 320
                name: ph.label + ", trigger phrase"
                text: view.s["phrase_" + ph.key]
                bad: ph.problem !== ""
                maximumLength: 60
                onEditingFinished: ph.problem = app.setPhrase(ph.key, text)
            }
        }
        Text { visible: text !== ""; width: parent.width; horizontalAlignment: Text.AlignRight; wrapMode: Text.Wrap; text: ph.problem ? ph.problem + " Not saved." : ph.help; color: ph.problem ? Theme.amber : Theme.soft; font.pixelSize: 13 }
    }
}
