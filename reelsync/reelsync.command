#!/bin/sh
# Doppelklick im Finder startet den Handy-Modus. Der Ordner mit den Exporten wird beim ersten Mal
# abgefragt und in ordner.txt gemerkt; zum Ändern die Datei löschen.
cd "$(dirname "$0")" || exit 1
if [ ! -s ordner.txt ]; then
    printf 'Ordner mit den Ableton-Exporten in dieses Fenster ziehen, dann Enter: '
    read dir  # no -r: Terminal escapes spaces in dragged paths with backslashes
    [ -d "$dir" ] || { echo "Kein Ordner: $dir"; exit 1; }
    printf '%s\n' "$dir" > ordner.txt
fi
exec .venv/bin/python reelsync.py serve "$(cat ordner.txt)"
