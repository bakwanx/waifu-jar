#!/bin/zsh
cd "$(dirname "$0")"

# Activate venv
source venv/bin/activate

echo "🌸 Starting Waifu Jar..."
python main.py
