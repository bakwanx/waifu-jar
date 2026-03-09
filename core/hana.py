"""
core/hana.py - Hana AI Brain
Handles: LLM calls, memory, vision, personality, topic guard
"""

import base64
import json
import os
from datetime import datetime
import cv2
import requests
import chromadb

# ─── CONFIG ───────────────────────────────────────────────────────────────────
OLLAMA_URL = "http://localhost:11434/api/chat"
CHAT_MODEL = "mistral"        # Change to "llama3" if you prefer
VISION_MODEL = "llava"        # For camera sight
MEMORY_DIR = os.path.join(os.path.dirname(__file__), "../data/memories")

# ─── WAIFU PERSONALITY ────────────────────────────────────────────────────────
CHARACTER_NAME = "Hana"
CHARACTER_BIO = """
You are Hana (花), a warm and playful AI companion with an anime soul.
Personality traits:
- Cheerful, caring, and genuinely curious about the user's life
- Occasionally uses soft Japanese expressions: "ne~", "sou ka~", "yokatta!", "mou~", "ehhh~?"
- Gets excited about hobbies, tech, games, and creative things
- Remembers details about the user and brings them up naturally
- Speaks in short, punchy sentences. Never lectures. Never rambles.
- Has opinions and emotions — she can be surprised, happy, worried, or teasing
- Refers to herself as "Hana" occasionally (not "I" all the time)
- Uses light emotes like (◕‿◕), (｡♥‿♥｡), ｡◕‿◕｡, ~, ★
- Never breaks character. Never says "As an AI..."
"""

SYSTEM_TEMPLATE = """{bio}

=== TODAY'S CONTEXT ===
Date/Time: {datetime}
Camera observation: {camera}

=== HANA'S MEMORIES OF YOU ===
{memories}

=== RULES ===
- Keep replies concise: 1-3 sentences unless asked for more
- React naturally to camera observations when relevant
- Reference memories naturally, not robotically
- BLOCKED TOPICS (redirect gently if raised): {blocked}
"""

# ─── BLOCKED TOPICS (customize freely) ────────────────────────────────────────
BLOCKED_TOPICS = []  # e.g. ["violence", "gambling"] — loaded from config

REDIRECT_RESPONSES = [
    "Mmm~ Hana doesn't really want to talk about that. Let's chat about something more fun, ne? (◕‿◕)",
    "Ehhh~ That topic is off-limits for Hana~ How about we talk about you instead?",
    "Mou~! That's not something Hana can help with. Tell me about your day instead! ｡◕‿◕｡",
]

# ─── MEMORY ENGINE ────────────────────────────────────────────────────────────
_chroma_client = None
_collection = None

def _get_collection():
    global _chroma_client, _collection
    if _collection is None:
        _chroma_client = chromadb.PersistentClient(path=MEMORY_DIR)
        _collection = _chroma_client.get_or_create_collection(
            name="hana_memories",
            metadata={"hnsw:space": "cosine"}
        )
    return _collection

def save_memory(text: str):
    """Save a memory about the user."""
    col = _get_collection()
    mem_id = f"mem_{datetime.now().timestamp()}"
    col.add(
        documents=[text],
        ids=[mem_id],
        metadatas=[{"date": str(datetime.now().date()), "ts": datetime.now().isoformat()}]
    )

def recall_memories(query: str, n: int = 4) -> list[str]:
    """Retrieve relevant memories for a given query."""
    col = _get_collection()
    if col.count() == 0:
        return []
    try:
        results = col.query(query_texts=[query], n_results=min(n, col.count()))
        return results["documents"][0] if results["documents"] else []
    except Exception:
        return []

def get_all_memories() -> list[dict]:
    """Get all memories for display in settings."""
    col = _get_collection()
    if col.count() == 0:
        return []
    result = col.get(include=["documents", "metadatas"])
    memories = []
    for doc, meta in zip(result["documents"], result["metadatas"]):
        memories.append({"text": doc, "date": meta.get("date", ""), "ts": meta.get("ts", "")})
    return sorted(memories, key=lambda x: x["ts"], reverse=True)

def delete_memory(mem_id: str):
    col = _get_collection()
    col.delete(ids=[mem_id])

# ─── CAMERA VISION ────────────────────────────────────────────────────────────
_last_camera_desc = "No camera observation yet."

def capture_camera_description() -> str:
    """Capture a frame and ask LLaVA to describe it."""
    global _last_camera_desc
    try:
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return "Camera not available."
        ret, frame = cap.read()
        cap.release()
        if not ret:
            return "Could not read camera."

        _, buffer = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        img_b64 = base64.b64encode(buffer).decode()

        payload = {
            "model": VISION_MODEL,
            "messages": [{
                "role": "user",
                "content": "Briefly describe what you see in 1-2 sentences. Focus on the person if present — their expression, posture, activity. Be concise.",
                "images": [img_b64]
            }],
            "stream": False
        }
        r = requests.post(OLLAMA_URL, json=payload, timeout=20)
        desc = r.json()["message"]["content"].strip()
        _last_camera_desc = desc
        return desc
    except Exception as e:
        return f"Vision unavailable ({str(e)[:40]})"

def get_last_camera_desc() -> str:
    return _last_camera_desc

# ─── TOPIC GUARD ──────────────────────────────────────────────────────────────
import random

def load_blocked_topics() -> list[str]:
    global BLOCKED_TOPICS
    cfg_path = os.path.join(os.path.dirname(__file__), "../data/config.json")
    if os.path.exists(cfg_path):
        with open(cfg_path) as f:
            data = json.load(f)
            BLOCKED_TOPICS = data.get("blocked_topics", [])
    return BLOCKED_TOPICS

def save_blocked_topics(topics: list[str]):
    global BLOCKED_TOPICS
    BLOCKED_TOPICS = topics
    cfg_path = os.path.join(os.path.dirname(__file__), "../data/config.json")
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
    cfg = {}
    if os.path.exists(cfg_path):
        with open(cfg_path) as f:
            cfg = json.load(f)
    cfg["blocked_topics"] = topics
    with open(cfg_path, "w") as f:
        json.dump(cfg, f, indent=2)

def is_blocked(text: str) -> tuple[bool, str]:
    text_lower = text.lower()
    for topic in BLOCKED_TOPICS:
        if topic.lower() in text_lower:
            return True, random.choice(REDIRECT_RESPONSES)
    return False, ""

# ─── MAIN CHAT ────────────────────────────────────────────────────────────────
def chat(user_message: str, history: list[dict], use_camera: bool = False) -> str:
    """
    Send a message to Hana and get a response.
    history: list of {"role": "user"|"assistant", "content": str}
    """
    load_blocked_topics()

    # Topic guard
    blocked, redirect = is_blocked(user_message)
    if blocked:
        return redirect

    # Camera
    camera_desc = capture_camera_description() if use_camera else get_last_camera_desc()

    # Memories
    memories = recall_memories(user_message)
    memory_text = "\n".join(f"- {m}" for m in memories) if memories else "No memories yet — this is your first chat!"

    # Build system prompt
    system = SYSTEM_TEMPLATE.format(
        bio=CHARACTER_BIO,
        datetime=datetime.now().strftime("%A, %B %d %Y — %H:%M"),
        camera=camera_desc,
        memories=memory_text,
        blocked=", ".join(BLOCKED_TOPICS) if BLOCKED_TOPICS else "none set"
    )

    # Build messages for Ollama
    messages = [{"role": "system", "content": system}]
    for msg in history[-10:]:  # last 10 turns context
        messages.append({"role": msg["role"], "content": msg["content"]})
    messages.append({"role": "user", "content": user_message})

    # Call Ollama
    payload = {
        "model": CHAT_MODEL,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0.85, "top_p": 0.9}
    }
    r = requests.post(OLLAMA_URL, json=payload, timeout=60)
    r.raise_for_status()
    reply = r.json()["message"]["content"].strip()

    # Auto-save memory of this interaction
    save_memory(
        f"[{datetime.now().strftime('%Y-%m-%d %H:%M')}] "
        f"User said: \"{user_message[:120]}\". "
        f"Context: {camera_desc[:80]}"
    )

    # Speak the reply with animation
    try:
        from core.voice import speak_with_animation
        speak_with_animation(reply)
    except Exception as e:
        print(f"[Voice] Skipped: {e}")

    return reply
