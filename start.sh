#!/bin/sh
# Starts the installer from source on Linux / macOS.
# Needs Python 3.8+ with Tk (Debian/Ubuntu: sudo apt install python3-tk) and Pillow.
cd "$(dirname "$0")" || exit 1
python3 -c "import PIL" 2>/dev/null || python3 -m pip install --user -r requirements.txt || exit 1
exec python3 src/main.py "$@"
