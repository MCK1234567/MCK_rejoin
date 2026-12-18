#!/data/data/com.termux/files/usr/bin/bash
set -e
pkg update -y
pkg install -y python curl
mkdir -p "$HOME/mck-rejoin"
echo "Copy agent.py into $HOME/mck-rejoin, then run:"
echo "cd $HOME/mck-rejoin && python agent.py setup && python agent.py"
