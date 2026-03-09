"""
Waifu Jar - Local AI Companion
Entry point: starts the Flask backend and opens the UI
"""

import subprocess
import threading
import webbrowser
import time
import sys
import os

def start_backend():
    from core.server import app
    app.run(host="127.0.0.1", port=7860, debug=False, use_reloader=False)

def main():
    print("╔══════════════════════════════════════╗")
    print("║        🌸 WAIFU JAR  v1.0 🌸          ║")
    print("║    Local AI Companion - Starting...   ║")
    print("╚══════════════════════════════════════╝\n")

    # Check Ollama is running
    import requests
    try:
        r = requests.get("http://localhost:11434/api/tags", timeout=3)
        print("✅ Ollama detected")
    except Exception:
        print("❌ Ollama not running! Please start Ollama first.")
        print("   → Download from https://ollama.com")
        print("   → Run: ollama pull mistral && ollama pull llava")
        input("\nPress Enter to exit...")
        sys.exit(1)

    # Start backend in thread
    print("🚀 Starting Waifu Jar backend...")
    t = threading.Thread(target=start_backend, daemon=True)
    t.start()

    time.sleep(1.5)
    print("🌸 Opening UI in browser...")
    webbrowser.open("http://127.0.0.1:7860")

    print("\n✨ Waifu Jar is running! Press Ctrl+C to stop.\n")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n👋 Goodbye! See you next time~")

if __name__ == "__main__":
    main()
