#!/usr/bin/env bash
# Installs BuggyBot for the current user: Python environment, window recorder, menu entry.
set -euo pipefail
cd "$(dirname "$0")"
here=$PWD
missing=()
for c in uv gcc wayland-scanner pkg-config gst-launch-1.0 ffmpeg ffprobe spectacle; do
  command -v "$c" >/dev/null || missing+=("$c")
done
pkg-config --exists wayland-client 2>/dev/null || missing+=("wayland-client headers (wayland-devel)")
gst-inspect-1.0 pipewiresrc >/dev/null 2>&1 || missing+=("GStreamer PipeWire plugin (pipewire-gstreamer)")
gst-inspect-1.0 x264enc >/dev/null 2>&1 || missing+=("GStreamer x264 plugin (gstreamer1-plugins-ugly)")
gst-inspect-1.0 mpegtsmux >/dev/null 2>&1 && gst-inspect-1.0 splitmuxsink >/dev/null 2>&1 || missing+=("GStreamer plugins good and bad (gstreamer1-plugins-good, gstreamer1-plugins-bad-free)")
if ((${#missing[@]})); then
  printf 'Please install first:\n'; printf '  - %s\n' "${missing[@]}"; exit 1
fi
[[ ${XDG_CURRENT_DESKTOP:-} == *KDE* ]] || echo "Note: screenshots and videos need KDE Plasma."
command -v claude-agent-acp >/dev/null || command -v agy >/dev/null ||
  echo "Note: no AI found yet. For Claude: npm i -g @agentclientprotocol/claude-agent-acp"

uv sync --no-dev
scripts/build-helper.sh
mkdir -p ~/.local/bin ~/.local/share/applications ~/.local/share/icons/hicolor/scalable/apps
ln -sf "$here/.venv/bin/buggybot" "$here/.venv/bin/buggybot-mcp" ~/.local/bin/
cp buggybot/assets/buggybot.svg ~/.local/share/icons/hicolor/scalable/apps/buggybot.svg
cat > ~/.local/share/applications/buggybot.desktop <<EOF
[Desktop Entry]
Type=Application
Name=BuggyBot
GenericName=Voice bug reporter
Comment=Say it, show it, get a structured bug report
Exec=$here/.venv/bin/buggybot
Icon=buggybot
Categories=Development;
Keywords=bug;report;voice;screenshot;
StartupWMClass=buggybot
EOF
kbuildsycoca6 >/dev/null 2>&1 || true
echo "Done. Start BuggyBot from the menu or run: buggybot"
