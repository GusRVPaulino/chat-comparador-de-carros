import time
import chromadb
from google import genai
from google.genai import types
from chromadb import EmbeddingFunction, Documents, Embeddings
from config import GEMINI_API_KEY, GEMINI_EMBEDDING_MODEL, CHROMA_PERSIST_DIR

_gemini_client: genai.Client | None = None


def _get_gemini_client() -> genai.Client:
    global _gemini_client
    if _gemini_client is None:
        _gemini_client = genai.Client(api_key=GEMINI_API_KEY)
    return _gemini_client


class GeminiEmbeddingFunction(EmbeddingFunction):
    def __init__(self, task_type: str = "RETRIEVAL_DOCUMENT"):
        self.task_type = task_type

    def __call__(self, input: Documents) -> Embeddings:
        result = _get_gemini_client().models.embed_content(
            model=GEMINI_EMBEDDING_MODEL,
            contents=input,
            config=types.EmbedContentConfig(task_type=self.task_type),
        )
        # pequena pausa para respeitar rate limits da API gratuita
        time.sleep(0.05)
        return [emb.values for emb in result.embeddings]


def get_client() -> chromadb.PersistentClient:
    return chromadb.PersistentClient(path=CHROMA_PERSIST_DIR)


def get_collection(car_type: str, task_type: str = "RETRIEVAL_DOCUMENT"):
    client = get_client()
    ef = GeminiEmbeddingFunction(task_type=task_type)
    return client.get_or_create_collection(
        name=f"store_{car_type}",
        embedding_function=ef,
        metadata={"hnsw:space": "cosine"},
    )


def collection_exists_and_populated(car_type: str) -> bool:
    client = get_client()
    try:
        col = client.get_collection(name=f"store_{car_type}")
        return col.count() > 0
    except Exception:
        return False
