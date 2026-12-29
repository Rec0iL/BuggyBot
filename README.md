<p align="center"><img src="buggybot/assets/buggybot.svg" width="128" alt="BuggyBot, a robot clown skull with a red nose"></p>

<h1 align="center">BuggyBot</h1>

<p align="center"><b>Found a bug? Just say it.</b><br>Stay in your game or app, keep testing, and yell every bug at a clown. He writes the report.</p>

<p align="center">
  <a href="#install"><img src="https://img.shields.io/badge/KDE_Plasma_6-Wayland-1d99f3?style=flat-square&logo=kde&logoColor=white" alt="KDE Plasma 6 on Wayland"></a>
  <a href="#install"><img src="https://img.shields.io/badge/Python-3.12-ffb547?style=flat-square&logo=python&logoColor=white" alt="Python 3.12"></a>
  <a href="#let-ai-agents-work-with-the-reports"><img src="https://img.shields.io/badge/MCP-server-ec2a24?style=flat-square" alt="MCP server"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-4fe0b5?style=flat-square" alt="MIT license"></a>
</p>

<p align="center"><a href="https://youtu.be/gRij5A_-fp4"><img src="docs/video.jpg" width="640" alt="Video: stay in your game, say the bug, get the report"></a><br>
<a href="https://youtu.be/gRij5A_-fp4">▶ Watch it in action (74 seconds)</a></p>

You are testing your own game, a fullscreen app, whatever you are building, and something breaks. Tabbing out to type what happened costs you the
moment. With BuggyBot you stay in it: start a session, keep playing, and talk.

| Say | What happens |
|---|---|
| **“Hey BuggyBot!”** | A chime, then BuggyBot records until you stop talking |
| **“BuggyBot, Screenshot!”** | The same, plus a screenshot of the focused window |
| **“BuggyBot, Video 30!”** | The same, plus a video of that window for exactly 30 seconds, however long you talk. “2 minutes” works too |
| **“BuggyBot, Video!”** | Films until you say **“BuggyBot, Stop video!”** (10 minutes at most) |

**Clip mode is a dashcam for bugs.** The bug is over before you can film it? You already have it:

| Say | What happens |
|---|---|
| **“BuggyBot, Clip mode!”** | Films the window you are in, and always keeps the last 5 minutes |
| **“BuggyBot, Clip 60!”** | Saves the last 60 seconds, then records your description. As often as you like |
| **“BuggyBot, Shutdown clip mode!”** | Stops it and deletes what you did not save |

If the game crashes, its footage can still be clipped, and filming goes on when it is back. Every phrase can be changed in Settings.

You can say the description in the same breath, or wait for the chime. **Pause session** switches the microphone off until you continue, also after a restart.

When you end the session you can check it first: play recordings and videos, record one again, delete a whole recording or only its video
or screenshot, or continue the session. **Write report** then transcribes the recordings on your computer, and Claude or Antigravity writes one structured report: title, severity, where, steps, actual and expected
behaviour, with your screenshots and videos. Misheard words are repaired from context, and every repair is listed.

![A finished report: title, severity, steps, what happens, what should happen and the screenshot](docs/report.png)

## Install
Needs KDE Plasma 6 on Wayland, [uv](https://docs.astral.sh/uv/), and an AI you are signed in to:
Claude Code plus `npm i -g @agentclientprotocol/claude-agent-acp`, or Antigravity (`agy`).
An NVIDIA GPU makes it fast; without one it falls back to smaller models on the CPU.

```bash
git clone https://github.com/Rec0iL/BuggyBot.git
cd BuggyBot
./install.sh
```

Keep the folder: BuggyBot runs from it. The installer checks what is missing and tells you before it changes anything.

The first session downloads the speech models (about 0.5 GB for triggers, 3 GB for transcripts) unless they are already there.

## Let AI agents work with the reports
`buggybot-mcp` is an MCP server that an agent app starts by itself. Agents can then find bugs, compare a report with what you really said, look at
screenshots and single video frames, and report back. BuggyBot does not have to be running.

| Function | For |
|---|---|
| `list_reports`, `search_bugs`, `get_report`, `get_bug` | finding and reading bugs, with transcript, window and history |
| `view_screenshot`, `video_overview`, `video_frames` | looking: whole or cropped, any moment of a video, up to 8 frames at once |
| `listen_again` | a fresh transcription on your computer, with time and certainty for each word, and hints such as names from the code |
| *What Gemini heard* in `get_bug` | the answer after you pressed **Let Gemini hear it** on a bug |
| `update_bug`, `correct_bug` | status and notes; corrections with a reason. **Restore original** in BuggyBot undoes corrections |

**Really listening:** Claude models cannot hear, Gemini can. **Let Gemini hear it** on a bug sends that bug's voice recordings to Gemini through
Antigravity (uses your quota there). Its answer shows up with the bug, for you and every agent, and is used when you write the report again.
Agents running on Gemini can also open the recording themselves.

Agents cannot delete anything, use the microphone or open sessions that have no report yet.

Claude Code:
```bash
claude mcp add --scope user buggybot -- ~/.local/bin/buggybot-mcp
```
Claude Desktop (`~/.config/Claude/claude_desktop_config.json`, restart it afterwards) and Antigravity (`~/.gemini/config/mcp_config.json`): add this
under `mcpServers`, with your home folder written out:
```json
"buggybot": {"command": "/home/you/.local/bin/buggybot-mcp"}
```

## Good to know
- **Files:** `~/.local/share/BuggyBot/sessions/<date>/` holds the WAVs, pictures, videos, `transcript.json`, `report.json` and `report.md`.
  If something fails or you quit in the middle, the session stays in the sidebar and can be continued or finished later.
- **Privacy:** Nothing is stored until a trigger is heard. Clip mode writes its last 5 minutes to `~/.local/share/BuggyBot/clipmode/` and deletes
  them when it ends, also when you pause or end the session. Videos never leave the computer, your voice only when you press
  **Let Gemini hear it** or an agent that can hear opens a recording. The transcript, window titles and your notes
  go to the AI you picked, and so do screenshots and up to four stills per video (ten per clip) unless you turn that off in Settings.
  Claude opens only the pictures it needs; Antigravity gets up to 20 of them.
  A connected agent can open every finished report, and what it opens goes to that agent's AI provider. The same setting keeps pictures and video frames
  from it, but an agent that may read your files can still open them itself.
- **Window recording permission:** KDE only lets approved programs record a window without asking. `install.sh` approves a small helper,
  `buggybot-windowcast`. Any program running under your account could call it. `./uninstall.sh` removes it.
- **Clip mode and speed:** it encodes on an NVIDIA card if there is one, otherwise on the processor. It needs about 0.5 GB of disk space, more in
  busy pictures.
- **Triggers not heard, or too often?** Settings → Triggers → *Try it* shows what BuggyBot understood.

## Development
```bash
uv run pytest -q
```
`scripts/make_assets.py` draws the mascot and icon, makes the chimes and compiles the background shader.

## License
[MIT](LICENSE)
