"""Central configuration. Secrets live in environment variables, never source code."""
import os
from dotenv import load_dotenv
load_dotenv()

def flag(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes"}

def number(name: str, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(os.getenv(name, str(default)))))
    except ValueError:
        return default

def hosted_ai_enabled() -> bool:
    # Host must explicitly enable key-backed AI. The no-key mode always works.
    return flag("ENABLE_AI", False) and bool(os.getenv("GROQ_API_KEY"))

def retrieval_backend() -> str:
    value = os.getenv("RAG_BACKEND", "tfidf").strip().lower()
    return value if value in {"tfidf", "chroma-tfidf", "minilm"} else "tfidf"

MODEL_TIMEOUT = 25
MCP_TIMEOUT = 15
REQUEST_TIMEOUT = 100
MAX_OUTPUT = 5000
