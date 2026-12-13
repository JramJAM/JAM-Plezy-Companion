#!/bin/sh
set -eu
app=$(dirname "$(readlink -f -- "$0")")/App
if [ -x /usr/bin/python3 ] && [ -f "$app/linux_start.py" ]; then
    exec /usr/bin/python3 -I -B "$app/linux_start.py" "$@"
fi
message='Install Python 3.10 or newer and keep the App folder beside the launcher.'
printf '%s\n' "$message" >&2
if command -v zenity >/dev/null; then
    zenity --error --title="JAM Plezy Companion" --text="$message"
fi
exit 1
