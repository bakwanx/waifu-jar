#!/bin/zsh
echo ""
echo "╔══════════════════════════════════════╗"
echo "║     🌸 Waifu Jar - Mac Setup 🌸       ║"
echo "╚══════════════════════════════════════╝"
echo ""

# Check Python
if ! command -v python3 &>/dev/null; then
    echo "❌ Python3 not found. Install it:"
    echo "   brew install python@3.11"
    exit 1
fi
echo "✅ Python3 found: $(python3 --version)"

# Create venv inside project folder
cd "$(dirname "$0")"
echo "📁 Project folder: $(pwd)"

if [ ! -d "venv" ]; then
    echo "🔧 Creating virtual environment..."
    python3 -m venv venv
fi

echo "⚡ Activating venv..."
source venv/bin/activate

echo "📦 Installing dependencies..."
pip install -r requirements.txt

echo ""
# Check Ollama
if curl -s http://localhost:11434/api/tags &>/dev/null; then
    echo "✅ Ollama is running"
    echo "📥 Pulling models (this may take a while)..."
    ollama pull mistral
    ollama pull llava
else
    echo "⚠️  Ollama not running."
    echo "   → Download from https://ollama.com"
    echo "   → Open the Ollama app (menu bar icon)"
    echo "   → Then run: ollama pull mistral && ollama pull llava"
fi

echo ""
echo "✅ Setup complete!"
echo "   Run ./start.sh to launch Waifu Jar 🌸"
echo ""
