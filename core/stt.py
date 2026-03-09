"""
core/stt.py - Speech-to-Text (Voice Input)
Uses faster-whisper for fully local, offline transcription.
Records from microphone → transcribes → returns text
"""

import threading
import wave
import tempfile
import os
import time
import struct

# State
_is_recording = False
_recording_thread = None
_last_transcript = ""
_on_transcript_callback = None  # called when transcription is ready
_whisper_model = None
_model_size = "base"  # tiny | base | small | medium (base = good balance for M1/GTX1050)

# ─── WHISPER MODEL ────────────────────────────────────────────────────────────
def load_model(size: str = "base"):
    """Load faster-whisper model. Call once at startup."""
    global _whisper_model, _model_size
    _model_size = size
    try:
        from faster_whisper import WhisperModel
        print(f"[STT] Loading Whisper model '{size}'...")
        # device="auto" uses MPS on Apple Silicon, CUDA on NVIDIA, else CPU
        _whisper_model = WhisperModel(size, device="auto", compute_type="int8")
        print(f"[STT] Whisper model '{size}' ready ✅")
        return True
    except Exception as e:
        print(f"[STT] Failed to load Whisper: {e}")
        _whisper_model = None
        return False

def is_model_loaded() -> bool:
    return _whisper_model is not None

# ─── AUDIO RECORDING ──────────────────────────────────────────────────────────
def _record_audio(filepath: str, stop_event: threading.Event, sample_rate=16000, chunk=1024):
    """Record audio from mic to WAV file until stop_event is set."""
    try:
        import pyaudio
        pa = pyaudio.PyAudio()
        stream = pa.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=sample_rate,
            input=True,
            frames_per_buffer=chunk
        )
        frames = []
        while not stop_event.is_set():
            data = stream.read(chunk, exception_on_overflow=False)
            frames.append(data)

        stream.stop_stream()
        stream.close()
        pa.terminate()

        # Save to WAV
        with wave.open(filepath, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)  # 16-bit
            wf.setframerate(sample_rate)
            wf.writeframes(b''.join(frames))

    except ImportError:
        # Fallback: use sounddevice if pyaudio not available
        _record_audio_sounddevice(filepath, stop_event, sample_rate)
    except Exception as e:
        print(f"[STT] Recording error: {e}")

def _record_audio_sounddevice(filepath: str, stop_event: threading.Event, sample_rate=16000):
    """Fallback recorder using sounddevice."""
    import sounddevice as sd
    import numpy as np

    frames = []
    chunk = 1024

    def callback(indata, frame_count, time_info, status):
        if not stop_event.is_set():
            frames.append(indata.copy())

    with sd.InputStream(samplerate=sample_rate, channels=1, dtype='int16',
                        blocksize=chunk, callback=callback):
        while not stop_event.is_set():
            time.sleep(0.05)

    if frames:
        audio = np.concatenate(frames, axis=0)
        with wave.open(filepath, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(audio.tobytes())

# ─── TRANSCRIPTION ────────────────────────────────────────────────────────────
def transcribe(filepath: str, language: str = None) -> str:
    """Transcribe a WAV file using Whisper. Returns text."""
    global _whisper_model
    if _whisper_model is None:
        load_model(_model_size)
    if _whisper_model is None:
        return ""
    try:
        segments, info = _whisper_model.transcribe(
            filepath,
            language=language,   # None = auto-detect
            beam_size=5,
            vad_filter=True,     # Skip silence
            vad_parameters={"min_silence_duration_ms": 500}
        )
        text = " ".join(seg.text.strip() for seg in segments).strip()
        print(f"[STT] Transcribed: {text!r}")
        return text
    except Exception as e:
        print(f"[STT] Transcription error: {e}")
        return ""

# ─── PUBLIC API ───────────────────────────────────────────────────────────────
_stop_event = None
_tmp_file = None

def start_recording() -> bool:
    """Start recording from microphone. Returns True if started."""
    global _is_recording, _recording_thread, _stop_event, _tmp_file
    if _is_recording:
        return False

    _stop_event = threading.Event()
    _tmp_file = tempfile.mktemp(suffix=".wav")
    _is_recording = True

    _recording_thread = threading.Thread(
        target=_record_audio,
        args=(_tmp_file, _stop_event),
        daemon=True
    )
    _recording_thread.start()
    print("[STT] 🎙 Recording started...")
    return True

def stop_recording_and_transcribe(language: str = None) -> str:
    """Stop recording, transcribe, return text."""
    global _is_recording, _stop_event, _recording_thread, _tmp_file, _last_transcript

    if not _is_recording:
        return ""

    _stop_event.set()
    _recording_thread.join(timeout=5)
    _is_recording = False

    print("[STT] ⏹ Recording stopped, transcribing...")
    text = ""
    if _tmp_file and os.path.exists(_tmp_file):
        text = transcribe(_tmp_file, language=language)
        try:
            os.unlink(_tmp_file)
        except Exception:
            pass

    _last_transcript = text
    return text

def is_recording() -> bool:
    return _is_recording

def get_last_transcript() -> str:
    return _last_transcript

def get_model_size() -> str:
    return _model_size

def set_model_size(size: str):
    global _model_size, _whisper_model
    _model_size = size
    _whisper_model = None  # Force reload on next use
