#!/bin/bash
cd "$(dirname "$0")" || exit 1
# Prefer the bundled app: it shows the proper name and icon in the Dock.
if [ -d "Organize GUI.app" ]; then
    exec open "Organize GUI.app"
fi
exec python3 -m organize_gui
