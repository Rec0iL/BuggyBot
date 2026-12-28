#!/usr/bin/env bash
# Removes what install.sh added. Your sessions and settings stay.
rm -f ~/.local/bin/buggybot{,-mcp} ~/.local/share/applications/buggybot{,-windowcast}.desktop \
  ~/.local/share/icons/hicolor/scalable/apps/buggybot.svg ~/.local/lib/buggybot/buggybot-windowcast
rmdir ~/.local/lib/buggybot 2>/dev/null
kbuildsycoca6 >/dev/null 2>&1
echo "Removed. Sessions are still in ~/.local/share/BuggyBot, settings in ~/.config/BuggyBot."
