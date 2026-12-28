#!/usr/bin/env bash
# Build the window stream helper and register its KWin permission.
set -euo pipefail
cd "$(dirname "$0")/../native"
mkdir -p build "$HOME/.local/lib/buggybot" "$HOME/.local/share/applications"
wayland-scanner client-header zkde-screencast.xml build/zkde-screencast.h
wayland-scanner private-code zkde-screencast.xml build/zkde-screencast.c
bin="$HOME/.local/lib/buggybot/buggybot-windowcast"
gcc -O2 -Wall -Ibuild windowcast.c build/zkde-screencast.c -o "$bin" $(pkg-config --cflags --libs wayland-client)
cat > "$HOME/.local/share/applications/buggybot-windowcast.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=BuggyBot window recorder
Exec=$bin
NoDisplay=true
X-KDE-Wayland-Interfaces=zkde_screencast_unstable_v1
EOF
kbuildsycoca6 >/dev/null 2>&1 || true
