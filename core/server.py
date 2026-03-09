"""
core/server.py - Flask API Backend
Serves the UI and exposes API endpoints for Hana
"""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import threading
import time
from core import hana

app = Flask(__name__, static_folder="../ui", static_url_path="")
CORS(app)

# In-memory conversation history
conversation_history = []

# Background camera refresh (every 30s)
_camera_thread_started = False

def _camera_loop():
    while True:
        try:
            hana.capture_camera_description()
        except Exception:
            pass
        time.sleep(30)

@app.before_request
def start_camera_thread():
    global _camera_thread_started
    if not _camera_thread_started:
        _camera_thread_started = True
        t = threading.Thread(target=_camera_loop, daemon=True)
        t.start()
        # Start VTube idle animation loop
        try:
            from core.voice import start_idle_loop
            start_idle_loop()
        except Exception:
            pass

# ─── SERVE UI ─────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return send_from_directory("../ui", "index.html")

# ─── CHAT ENDPOINT ────────────────────────────────────────────────────────────
@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.json
    user_msg = data.get("message", "").strip()
    use_camera = data.get("use_camera", False)

    if not user_msg:
        return jsonify({"error": "Empty message"}), 400

    try:
        reply = hana.chat(user_msg, conversation_history, use_camera=use_camera)
        conversation_history.append({"role": "user", "content": user_msg})
        conversation_history.append({"role": "assistant", "content": reply})
        # Keep history manageable
        if len(conversation_history) > 40:
            conversation_history.pop(0)
            conversation_history.pop(0)
        return jsonify({"reply": reply, "camera": hana.get_last_camera_desc()})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ─── CAMERA SNAPSHOT ──────────────────────────────────────────────────────────
@app.route("/api/camera/snapshot", methods=["POST"])
def camera_snapshot():
    desc = hana.capture_camera_description()
    return jsonify({"description": desc})

@app.route("/api/camera/latest", methods=["GET"])
def camera_latest():
    return jsonify({"description": hana.get_last_camera_desc()})

# ─── CAMERA FEED (JPEG stream) ────────────────────────────────────────────────
import cv2

def generate_frames():
    cap = cv2.VideoCapture(0)
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame = cv2.resize(frame, (320, 240))
        _, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 60])
        yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n")
    cap.release()

from flask import Response

@app.route("/api/camera/feed")
def camera_feed():
    return Response(generate_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")

# ─── MEMORY ENDPOINTS ─────────────────────────────────────────────────────────
@app.route("/api/memories", methods=["GET"])
def get_memories():
    memories = hana.get_all_memories()
    return jsonify({"memories": memories})

@app.route("/api/memories", methods=["POST"])
def add_memory():
    data = request.json
    text = data.get("text", "").strip()
    if text:
        hana.save_memory(text)
    return jsonify({"status": "saved"})

@app.route("/api/memories/clear", methods=["POST"])
def clear_memories():
    memories = hana.get_all_memories()
    # Recreate collection (nuke all)
    col = hana._get_collection()
    all_ids = col.get()["ids"]
    if all_ids:
        col.delete(ids=all_ids)
    return jsonify({"status": "cleared"})

# ─── CONFIG / TOPIC CONTROL ───────────────────────────────────────────────────
@app.route("/api/config/blocked", methods=["GET"])
def get_blocked():
    topics = hana.load_blocked_topics()
    return jsonify({"blocked_topics": topics})

@app.route("/api/config/blocked", methods=["POST"])
def set_blocked():
    data = request.json
    topics = data.get("blocked_topics", [])
    hana.save_blocked_topics(topics)
    return jsonify({"status": "saved", "blocked_topics": topics})

# ─── VOICE ENDPOINTS ──────────────────────────────────────────────────────────
@app.route("/api/voice/speak", methods=["POST"])
def voice_speak():
    from core.voice import speak_with_animation
    data = request.json
    text = data.get("text", "")
    if text:
        speak_with_animation(text)
    return jsonify({"status": "speaking"})

@app.route("/api/voice/status", methods=["GET"])
def voice_status():
    from core import voice
    return jsonify({
        "speaking": voice.is_speaking(),
        "vtube_available": voice.is_vtube_available(),
        "voices": voice.list_voices()
    })

@app.route("/api/voice/config", methods=["POST"])
def voice_config():
    from core import voice
    data = request.json
    if "rate" in data:
        voice.set_voice_rate(int(data["rate"]))
    if "volume" in data:
        voice.set_voice_volume(float(data["volume"]))
    if "voice_id" in data:
        voice.set_voice_name(data["voice_id"])
    return jsonify({"status": "updated"})

# ─── STT / VOICE INPUT ENDPOINTS ─────────────────────────────────────────────
@app.route("/api/stt/start", methods=["POST"])
def stt_start():
    from core import stt
    if not stt.is_model_loaded():
        ok = stt.load_model()
        if not ok:
            return jsonify({"error": "Whisper model not available. Run: pip install faster-whisper"}), 500
    started = stt.start_recording()
    return jsonify({"status": "recording" if started else "already_recording"})

@app.route("/api/stt/stop", methods=["POST"])
def stt_stop():
    from core import stt
    data = request.json or {}
    language = data.get("language", None)
    text = stt.stop_recording_and_transcribe(language=language)
    if not text:
        return jsonify({"transcript": "", "status": "empty"})

    # Auto-send to Hana
    auto_send = data.get("auto_send", True)
    reply = None
    if auto_send and text:
        from core import hana
        reply = hana.chat(text, conversation_history)
        conversation_history.append({"role": "user", "content": text})
        conversation_history.append({"role": "assistant", "content": reply})
        if len(conversation_history) > 40:
            conversation_history.pop(0)
            conversation_history.pop(0)

    return jsonify({
        "transcript": text,
        "reply": reply,
        "status": "ok"
    })

@app.route("/api/stt/status", methods=["GET"])
def stt_status():
    from core import stt
    return jsonify({
        "recording": stt.is_recording(),
        "model_loaded": stt.is_model_loaded(),
        "model_size": stt.get_model_size(),
        "last_transcript": stt.get_last_transcript()
    })

@app.route("/api/stt/load", methods=["POST"])
def stt_load():
    from core import stt
    data = request.json or {}
    size = data.get("size", "base")
    stt.set_model_size(size)
    ok = stt.load_model(size)
    return jsonify({"status": "loaded" if ok else "failed", "size": size})

# ─── STATUS ───────────────────────────────────────────────────────────────────
@app.route("/api/status", methods=["GET"])
def status():
    import requests as req
    from core import voice
    from core import stt
    try:
        r = req.get("http://localhost:11434/api/tags", timeout=2)
        models = [m["name"] for m in r.json().get("models", [])]
        ollama_ok = True
    except Exception:
        models = []
        ollama_ok = False

    return jsonify({
        "ollama": ollama_ok,
        "models": models,
        "chat_model": hana.CHAT_MODEL,
        "vision_model": hana.VISION_MODEL,
        "memory_count": hana._get_collection().count() if ollama_ok else 0,
        "blocked_count": len(hana.BLOCKED_TOPICS),
        "vtube": voice.is_vtube_available(),
        "speaking": voice.is_speaking(),
        "stt_loaded": stt.is_model_loaded(),
        "stt_recording": stt.is_recording()
    })

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=7860, debug=True)
