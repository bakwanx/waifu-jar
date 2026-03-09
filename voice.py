"""
core/voice.py - Voice & VTube Studio Integration
- TTS via Kokoro ONNX (anime-style local voice)
- VTube Studio WebSocket API:
  * Autonomous expressions per emotion
  * Head movement driven by AI reply
  * Lip sync while speaking
  * Idle breathing + blinking loop
"""

import threading
import time
import json
import re
import asyncio
import math
import websockets
import numpy as np

# ─── KOKORO TTS ───────────────────────────────────────────────────────────────
_is_speaking  = False
_kokoro       = None
_voice_name   = "af_bella"   # soft feminine anime-ish voice
_voice_speed  = 1.0
_voice_volume = 1.0          # 0.0 - 2.0 multiplier

# Available Kokoro voices (feminine):
# af_bella, af_sarah, af_sky, af_nicole, bf_emma, bf_isabella

KOKORO_MODEL  = "kokoro-v1.0.onnx"
KOKORO_VOICES = "voices-v1.0.bin"

def _load_kokoro():
    global _kokoro
    if _kokoro is not None:
        return _kokoro
    try:
        from kokoro_onnx import Kokoro
        import os
        # Look for model files in project root
        base = os.path.join(os.path.dirname(__file__), "..")
        model_path  = os.path.join(base, KOKORO_MODEL)
        voices_path = os.path.join(base, KOKORO_VOICES)
        print(f"[TTS] Loading Kokoro from {model_path}...")
        _kokoro = Kokoro(model_path, voices_path)
        print("[TTS] Kokoro loaded ✅")
        return _kokoro
    except Exception as e:
        print(f"[TTS] Kokoro load failed: {e}")
        return None

def speak(text: str, on_start=None, on_end=None):
    """Speak text using Kokoro TTS."""
    global _is_speaking

    clean = re.sub(r'[^\w\s.,!?~\-\'\"()]', '', text)
    clean = re.sub(r'\s+', ' ', clean).strip()
    if not clean:
        return

    def _run():
        global _is_speaking
        _is_speaking = True
        if on_start:
            on_start(clean)
        try:
            import sounddevice as sd
            kokoro = _load_kokoro()
            if kokoro is None:
                print("[TTS] Kokoro not available, skipping speech")
                return

            samples, sample_rate = kokoro.create(
                clean,
                voice=_voice_name,
                speed=_voice_speed,
                lang="en-us"
            )

            # Apply volume boost
            samples = samples * max(1.0, _voice_volume * 3.0)
            samples = np.clip(samples, -1.0, 1.0)

            print(f"[TTS] Speaking: voice={_voice_name} text={clean[:50]}...")
            # Force MacBook Pro Speakers (device 1)
            sd.play(samples, sample_rate, device=1)
            sd.wait()

        except Exception as e:
            print(f"[TTS] Error: {e}")
        finally:
            _is_speaking = False
            if on_end:
                on_end()

    threading.Thread(target=_run, daemon=False).start()

def is_speaking() -> bool:
    return _is_speaking

def set_voice_name(name: str):
    global _voice_name
    _voice_name = name

def set_voice_rate(rate: int):
    """Map rate (100-250 wpm) to Kokoro speed (0.5-2.0)."""
    global _voice_speed
    _voice_speed = max(0.5, min(2.0, rate / 175.0))

def set_voice_volume(vol: float):
    global _voice_volume
    _voice_volume = max(0.0, min(2.0, vol * 2.0))

def list_voices() -> list:
    return [
        {"id": "af_bella",    "name": "Bella (soft, feminine) ⭐"},
        {"id": "af_sarah",    "name": "Sarah (warm, natural)"},
        {"id": "af_sky",      "name": "Sky (bright, energetic)"},
        {"id": "af_nicole",   "name": "Nicole (gentle)"},
        {"id": "bf_emma",     "name": "Emma (British, elegant)"},
        {"id": "bf_isabella", "name": "Isabella (British, soft)"},
    ]

def get_engine():
    return None

# ─── VTUBE STUDIO ─────────────────────────────────────────────────────────────
VTUBE_WS     = "ws://localhost:8001"
_vtube_token = None

# ── Emotion detection ─────────────────────────────────────────────────────────
def _detect_emotion(text: str) -> str:
    t = text.lower()
    if any(x in t for x in ['yokatta','yay','love','happy','♥','★','hehe','great','wonderful','yatta']):
        return "happy"
    if any(x in t for x in ['ehh','!!!','wow','sugoi','amazing','really?!','no way']):
        return "excited"
    if any(x in t for x in ['hmm','sou ka','i see','interesting','nani','let me think']):
        return "thinking"
    if any(x in t for x in ['gomen','sorry','sad','mou~','dame','worried']):
        return "sad"
    if any(x in t for x in ['ehehe','hehe~','shy','blush','///']):
        return "shy"
    return "default"

# ── VTube request ─────────────────────────────────────────────────────────────
async def _req(ws, msg_type: str, data: dict) -> dict:
    payload = {
        "apiName": "VTubeStudioPublicAPI",
        "apiVersion": "1.0",
        "requestID": f"wj_{int(time.time()*1000)%99999}",
        "messageType": msg_type,
        "data": data
    }
    await ws.send(json.dumps(payload))
    return json.loads(await ws.recv())

# ── Authentication ─────────────────────────────────────────────────────────────
async def _authenticate(ws) -> bool:
    global _vtube_token
    if not _vtube_token:
        r = await _req(ws, "AuthenticationTokenRequest", {
            "pluginName": "Waifu Jar",
            "pluginDeveloper": "WaifuJar",
            "pluginIcon": ""
        })
        _vtube_token = r.get("data", {}).get("authenticationToken", "")
    if _vtube_token:
        r = await _req(ws, "AuthenticationRequest", {
            "pluginName": "Waifu Jar",
            "pluginDeveloper": "WaifuJar",
            "authenticationToken": _vtube_token
        })
        return r.get("data", {}).get("authenticated", False)
    return False

# ── Inject parameters ─────────────────────────────────────────────────────────
async def _inject(ws, params: list):
    await _req(ws, "InjectParameterDataRequest", {
        "faceFound": True,
        "mode": "set",
        "parameterValues": params
    })

# ── Emotion profiles ──────────────────────────────────────────────────────────
# Head movement keyframes per emotion
HEAD_MOVEMENTS = {
    "happy": [
        {"FaceAngleX":  5, "FaceAngleY": -8,  "FaceAngleZ":  8},
        {"FaceAngleX": -3, "FaceAngleY":  8,  "FaceAngleZ": -6},
        {"FaceAngleX":  4, "FaceAngleY": -5,  "FaceAngleZ":  5},
    ],
    "excited": [
        {"FaceAngleX":  0, "FaceAngleY": -15, "FaceAngleZ": 10},
        {"FaceAngleX":  0, "FaceAngleY":  15, "FaceAngleZ":-10},
        {"FaceAngleX":  5, "FaceAngleY": -10, "FaceAngleZ":  8},
    ],
    "thinking": [
        {"FaceAngleX": -5, "FaceAngleY": 10,  "FaceAngleZ":-12},
        {"FaceAngleX": -8, "FaceAngleY": 12,  "FaceAngleZ":-15},
        {"FaceAngleX": -4, "FaceAngleY":  8,  "FaceAngleZ":-10},
    ],
    "sad": [
        {"FaceAngleX":-10, "FaceAngleY": -3,  "FaceAngleZ": -5},
        {"FaceAngleX":-12, "FaceAngleY":  0,  "FaceAngleZ":  0},
        {"FaceAngleX": -8, "FaceAngleY": -4,  "FaceAngleZ": -3},
    ],
    "shy": [
        {"FaceAngleX": -5, "FaceAngleY":-18,  "FaceAngleZ":  5},
        {"FaceAngleX": -8, "FaceAngleY":-14,  "FaceAngleZ":  8},
        {"FaceAngleX": -3, "FaceAngleY":-10,  "FaceAngleZ":  4},
    ],
    "default": [
        {"FaceAngleX":  2, "FaceAngleY": -4,  "FaceAngleZ":  2},
        {"FaceAngleX": -2, "FaceAngleY":  4,  "FaceAngleZ": -2},
        {"FaceAngleX":  0, "FaceAngleY":  0,  "FaceAngleZ":  0},
    ],
}

# Eye/face params per emotion
# Note: Brows uses single param (0=neutral, 1=raised)
FACE_PARAMS = {
    "happy":   {"EyeOpenLeft":1.0, "EyeOpenRight":1.0, "MouthSmile":1.0, "Brows":0.7, "FaceAngry":0.0},
    "excited": {"EyeOpenLeft":1.3, "EyeOpenRight":1.3, "MouthSmile":0.8, "Brows":1.0, "FaceAngry":0.0},
    "thinking":{"EyeOpenLeft":0.5, "EyeOpenRight":0.5, "MouthSmile":0.1, "Brows":0.3, "FaceAngry":0.0},
    "sad":     {"EyeOpenLeft":0.4, "EyeOpenRight":0.4, "MouthSmile":0.0, "Brows":0.0, "FaceAngry":0.0},
    "shy":     {"EyeOpenLeft":0.6, "EyeOpenRight":0.6, "MouthSmile":0.6, "Brows":0.4, "FaceAngry":0.0},
    "default": {"EyeOpenLeft":0.9, "EyeOpenRight":0.9, "MouthSmile":0.2, "Brows":0.0, "FaceAngry":0.0},
}

def _face_param_list(emotion: str) -> list:
    fp = FACE_PARAMS.get(emotion, FACE_PARAMS["default"])
    return [{"id": k, "value": v} for k, v in fp.items()]

# ── Main animation coroutine ──────────────────────────────────────────────────
async def _animate_async(emotion: str, duration: float):
    moves      = HEAD_MOVEMENTS.get(emotion, HEAD_MOVEMENTS["default"])
    face_params = _face_param_list(emotion)
    smile_val  = FACE_PARAMS[emotion]["MouthSmile"]

    try:
        async with websockets.connect(VTUBE_WS, open_timeout=3) as ws:
            if not await _authenticate(ws):
                return

            # Set face expression
            await _inject(ws, face_params)

            end_time     = time.time() + duration
            mouth_open   = 0.0
            mouth_dir    = 0.12
            move_idx     = 0
            move_timer   = 0.0
            move_interval= 0.7

            while time.time() < end_time and is_speaking():
                # Lip sync
                mouth_open = max(0.0, min(1.0, mouth_open + mouth_dir))
                if mouth_open >= 0.85 or mouth_open <= 0.02:
                    mouth_dir = -mouth_dir

                # Head movement
                move_timer += 0.08
                if move_timer >= move_interval:
                    move_timer = 0.0
                    move_idx   = (move_idx + 1) % len(moves)

                head = moves[move_idx]
                params = [{"id": k, "value": v} for k, v in head.items()]
                params += [
                    {"id": "MouthOpen",  "value": mouth_open},
                    {"id": "MouthSmile", "value": smile_val},
                ]
                await _inject(ws, params)
                await asyncio.sleep(0.08)

            # Return to idle
            await _inject(ws, [
                {"id": "FaceAngleX",   "value": 0.0},
                {"id": "FaceAngleY",   "value": 0.0},
                {"id": "FaceAngleZ",   "value": 0.0},
                {"id": "MouthOpen",    "value": 0.0},
                {"id": "MouthSmile",   "value": 0.1},
                {"id": "EyeOpenLeft",  "value": 0.9},
                {"id": "EyeOpenRight", "value": 0.9},
                {"id": "Brows",        "value": 0.0},
                {"id": "FaceAngry",    "value": 0.0},
            ])
    except Exception as e:
        print(f"[VTube] Animation error: {e}")

# ── Idle loop ─────────────────────────────────────────────────────────────────
_idle_running = False

async def _idle_loop_async():
    global _idle_running
    _idle_running = True
    t = 0.0
    try:
        async with websockets.connect(VTUBE_WS, open_timeout=3) as ws:
            await _authenticate(ws)
            print("[VTube] Idle loop started ✅")
            while _idle_running:
                if is_speaking():
                    await asyncio.sleep(0.2)
                    t += 0.2
                    continue

                t += 0.05
                # Gentle breathing sway
                sway_x  = math.sin(t * 0.4) * 2.0
                sway_z  = math.sin(t * 0.3) * 1.5
                glance_y= math.sin(t * 0.15) * 6.0

                # Blink every ~4 seconds
                blink = (int(t * 20) % 80 == 0)

                params = [
                    {"id": "FaceAngleX",   "value": sway_x},
                    {"id": "FaceAngleY",   "value": glance_y},
                    {"id": "FaceAngleZ",   "value": sway_z},
                    {"id": "MouthOpen",    "value": 0.0},
                    {"id": "MouthSmile",   "value": 0.1},
                    {"id": "EyeOpenLeft",  "value": 0.0 if blink else 0.9},
                    {"id": "EyeOpenRight", "value": 0.0 if blink else 0.9},
                ]
                await _inject(ws, params)

                if blink:
                    await asyncio.sleep(0.12)
                    await _inject(ws, [
                        {"id": "EyeOpenLeft",  "value": 0.9},
                        {"id": "EyeOpenRight", "value": 0.9},
                    ])

                await asyncio.sleep(0.05)
    except Exception as e:
        print(f"[VTube] Idle loop ended: {e}")
    _idle_running = False

def start_idle_loop():
    if not is_vtube_available():
        print("[VTube] Not available, skipping idle loop")
        return
    def _run():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(_idle_loop_async())
        loop.close()
    threading.Thread(target=_run, daemon=True).start()
    print("[VTube] Idle loop thread started")

# ── Helpers ───────────────────────────────────────────────────────────────────
def _run_async(coro):
    def _thread():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(coro)
        loop.close()
    threading.Thread(target=_thread, daemon=True).start()

def is_vtube_available() -> bool:
    import socket
    try:
        s = socket.create_connection(("localhost", 8001), timeout=1)
        s.close()
        return True
    except Exception:
        return False

# ─── PUBLIC API ───────────────────────────────────────────────────────────────
def speak_with_animation(text: str):
    """Detect emotion → animate VTube → speak via say command."""
    if not text.strip():
        return

    # Auto-detect best voice on first run
    global _voice_name
    if _voice_name == "Samantha":
        _voice_name = _detect_available_voice()
        print(f"[TTS] Using voice: {_voice_name}")

    emotion      = _detect_emotion(text)
    est_duration = max(2.0, len(text) / 12.0)
    vtube_ok     = is_vtube_available()

    def on_start(_clean):
        if vtube_ok:
            _run_async(_animate_async(emotion, est_duration))

    speak(text, on_start=on_start)
