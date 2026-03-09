# 🌸 Waifu Jar — Local AI Companion

A fully local AI companion with anime personality, 3D avatar support, camera vision, persistent memory, and topic control.

## ✨ Features
- 💬 Anime personality powered by local LLM (Ollama)
- 👁 Live camera vision — she can see and describe you
- 🧠 Persistent memory — remembers your daily activities
- 🚫 Topic control — block unwanted subjects
- 🎭 3D avatar via VRoid Studio + VTube Studio
- 🔒 100% local — nothing leaves your machine

## 🛠 Requirements
- Python 3.11+
- [Ollama](https://ollama.com) installed and running
- Webcam (optional, for vision)
- GPU: GTX 1050+ (4GB VRAM minimum)

## 🚀 Quick Start

### 1. Install Ollama
Download from https://ollama.com and install it.

### 2. Pull Models
```bash
ollama pull mistral    # Chat model (~4GB)
ollama pull llava      # Vision model (~4GB)
```
> ⚠️ GTX 1050 has 4GB VRAM — run one model at a time, or use CPU offload.

### 3. Run Setup
```
Double-click setup.bat
```

### 4. Launch
```
Double-click start.bat
```
The app opens at **http://localhost:7860** in your browser.

## 📁 Project Structure
```
waifu-jar/
├── main.py              # Entry point
├── core/
│   ├── hana.py          # AI brain (LLM, memory, vision, guards)
│   └── server.py        # Flask API server
├── ui/
│   └── index.html       # Web UI
├── data/
│   ├── memories/        # ChromaDB persistent memory
│   └── config.json      # Settings (blocked topics, models)
├── requirements.txt
├── setup.bat
└── start.bat
```

## 🎭 3D Avatar Setup (VTube Studio)
1. Download [VRoid Studio](https://vroid.com/en/studio) → Create your character
2. Export as `.vrm` file
3. Install [VTube Studio](https://store.steampowered.com/app/1325860/VTubeStudio/) (free on Steam)
4. Load your `.vrm` in VTube Studio
5. Enable webcam face tracking in VTube Studio settings
6. Run both Waifu Jar and VTube Studio side by side

## ⚙ Configuration
- **Blocked topics**: Set via the Settings panel in the UI
- **Chat model**: Change in Settings → AI Model
- **Vision model**: Change in Settings → Vision Model
- **Manual memories**: Add in the Memories panel

## 🔧 Performance Tips (GTX 1050)
| Model | VRAM | Quality |
|-------|------|---------|
| mistral Q4 | ~4GB | ⭐⭐⭐⭐ |
| phi3 | ~2GB | ⭐⭐⭐ |
| llava (vision) | ~4GB | ⭐⭐⭐⭐ |
| moondream (vision) | ~2GB | ⭐⭐⭐ |

> Tip: Vision is called every 30s in the background. Disable auto-vision to save VRAM for chat.

## 📝 Customizing Hana's Personality
Edit `core/hana.py` → `CHARACTER_BIO` to change her personality, name, or speaking style.

## 🌸 Credits
Built with: Ollama, ChromaDB, Flask, OpenCV, VRoid Studio, VTube Studio
