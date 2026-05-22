import os
from dotenv import load_dotenv

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_CHAT_MODEL = os.getenv("GEMINI_CHAT_MODEL", "gemini-2.5-flash")
GEMINI_EMBEDDING_MODEL = "models/gemini-embedding-001"
GEMINI_MAX_OUTPUT_TOKENS = int(os.getenv("GEMINI_MAX_OUTPUT_TOKENS", "8192"))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CHROMA_PERSIST_DIR = os.path.join(BASE_DIR, "chroma_db")
DATA_DIR = os.path.join(BASE_DIR, "data")
SESSIONS_DIR = os.path.join(BASE_DIR, "memory", "sessions")

_DEFAULT_CAR_TYPES = ["suv", "sedan", "pickup", "eletrico"]

def _load_car_types() -> list[str]:
    if not os.path.isdir(DATA_DIR):
        return _DEFAULT_CAR_TYPES
    found = [f[:-5] for f in os.listdir(DATA_DIR) if f.endswith(".json")]
    return found if found else _DEFAULT_CAR_TYPES

CAR_TYPES = _load_car_types()
