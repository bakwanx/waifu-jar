@echo off
echo.
echo  ╔══════════════════════════════════════╗
echo  ║     🌸 Waifu Jar - Setup Script 🌸    ║
echo  ╚══════════════════════════════════════╝
echo.

REM Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ❌ Python not found! Install Python 3.11+ from https://python.org
    pause & exit /b 1
)
echo ✅ Python found

REM Install dependencies
echo.
echo 📦 Installing Python dependencies...
pip install -r requirements.txt
if errorlevel 1 (
    echo ❌ Failed to install dependencies
    pause & exit /b 1
)
echo ✅ Dependencies installed

REM Check Ollama
curl -s http://localhost:11434/api/tags >nul 2>&1
if errorlevel 1 (
    echo.
    echo ⚠️  Ollama not running. Please:
    echo    1. Download Ollama from https://ollama.com
    echo    2. Install and run it
    echo    3. Run: ollama pull mistral
    echo    4. Run: ollama pull llava
    echo.
) else (
    echo ✅ Ollama detected
    echo.
    echo 📥 Pulling required models ^(this may take a while^)...
    ollama pull mistral
    ollama pull llava
)

echo.
echo ✅ Setup complete! Run start.bat to launch Waifu Jar.
echo.
pause
