import json
import os
import uuid
from datetime import datetime
from config import SESSIONS_DIR

os.makedirs(SESSIONS_DIR, exist_ok=True)


def _session_path(session_id: str) -> str:
    return os.path.join(SESSIONS_DIR, f"{session_id}.json")


def new_session(agent_type: str) -> dict:
    session = {
        "session_id": str(uuid.uuid4())[:8],
        "agent_type": agent_type,
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
        "messages": [],
    }
    save_session(session)
    return session


def save_session(session: dict):
    session["updated_at"] = datetime.now().isoformat()
    with open(_session_path(session["session_id"]), "w", encoding="utf-8") as f:
        json.dump(session, f, ensure_ascii=False, indent=2)


def load_session(session_id: str) -> dict | None:
    path = _session_path(session_id)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def list_sessions() -> list[dict]:
    sessions = []
    for filename in os.listdir(SESSIONS_DIR):
        if filename.endswith(".json"):
            path = os.path.join(SESSIONS_DIR, filename)
            with open(path, "r", encoding="utf-8") as f:
                try:
                    data = json.load(f)
                    sessions.append(data)
                except json.JSONDecodeError:
                    continue
    sessions.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
    return sessions


def add_message(session: dict, role: str, content: str):
    """Adiciona mensagem à sessão. role deve ser 'user' ou 'model'."""
    session["messages"].append({"role": role, "content": content})


def to_gemini_history(messages: list[dict]) -> list[dict]:
    """Converte formato de armazenamento para o formato que o Gemini espera."""
    return [
        {"role": msg["role"], "parts": [{"text": msg["content"]}]}
        for msg in messages
    ]


def format_session_preview(session: dict) -> str:
    dt = datetime.fromisoformat(session["updated_at"])
    data = dt.strftime("%d/%m/%Y %H:%M")
    agent = "Cliente" if session["agent_type"] == "cliente" else "Especialista"
    n_msgs = len(session["messages"])
    preview = ""
    if session["messages"]:
        primeira = session["messages"][0]["content"]
        preview = f' — "{primeira[:50]}..."' if len(primeira) > 50 else f' — "{primeira}"'
    return f"[{session['session_id']}] {agent} • {data} • {n_msgs} msgs{preview}"
