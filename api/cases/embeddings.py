"""Turn report text into embeddings (a list of 768 numbers that captures the meaning).

Two reports that describe the same problem, even in different languages, get embeddings
that point the same way. 768 numbers matches vector(768) in supabase/schema.sql.
"""
import os
import time
from typing import List

EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-001")
EMBED_DIM = 768  # must match reports.embedding in the database


class EmbeddingError(RuntimeError):
    pass


def embed_texts(texts: List[str]) -> List[List[float]]:
    """One embedding per text, in the same order. Uses LLM_API_KEY (your free Gemini key)."""
    key = os.getenv("LLM_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not key:
        raise EmbeddingError("No key found. Put LLM_API_KEY=... in .env (never commit it).")
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key)
    out: List[List[float]] = []
    for start in range(0, len(texts), 50):  # small batches
        batch = texts[start:start + 50]
        for attempt in range(3):
            try:
                res = client.models.embed_content(
                    model=EMBED_MODEL,
                    contents=batch,
                    config=types.EmbedContentConfig(task_type="SEMANTIC_SIMILARITY",
                                                    output_dimensionality=EMBED_DIM),
                )
                break
            except Exception as exc:  # rate limit or network: wait and try again
                if attempt == 2:
                    raise EmbeddingError(f"Embedding request failed: {exc}") from exc
                time.sleep(5 * (attempt + 1))
        out += [list(e.values) for e in res.embeddings]
    return out


def to_pgvector(values: List[float]) -> str:
    """How PostgREST wants a vector: the text '[0.1,0.2,...]'."""
    return "[" + ",".join(f"{v:.8g}" for v in values) + "]"
