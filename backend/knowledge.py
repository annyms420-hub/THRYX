import json
import os
import uuid
import numpy as np
import requests

OLLAMA_EMBED_URL = "http://localhost:11434/api/embeddings"
EMBED_MODEL = "nomic-embed-text"
KB_FILE = os.path.join(os.path.dirname(__file__), "knowledge.json")

# Kailangan ng nomic-embed-text ang mga prefix na ito para tama ang relevance.
DOC_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "


def _load():
    if os.path.exists(KB_FILE):
        try:
            with open(KB_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def _save(items):
    with open(KB_FILE, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False)


def embed(text, prefix=""):
    r = requests.post(OLLAMA_EMBED_URL,
                      json={"model": EMBED_MODEL, "prompt": prefix + text}, timeout=120)
    r.raise_for_status()
    return r.json()["embedding"]


def chunk_text(text, size=400, overlap=50):
    words = text.split()
    chunks = []
    i = 0
    while i < len(words):
        chunks.append(" ".join(words[i:i + size]))
        i += size - overlap
    return chunks


def add_text(text, source="manual"):
    items = _load()
    added = 0
    for ch in chunk_text(text):
        ch = ch.strip()
        if not ch:
            continue
        items.append({
            "id": str(uuid.uuid4()),
            "text": ch,
            "source": source,
            "embedding": embed(ch, DOC_PREFIX),
        })
        added += 1
    _save(items)
    return added


def count():
    return len(_load())


def search(query, top_k=3, min_score=0.0):
    items = _load()
    if not items:
        return []
    q = np.array(embed(query, QUERY_PREFIX), dtype=np.float32)
    mat = np.array([it["embedding"] for it in items], dtype=np.float32)
    qn = q / (np.linalg.norm(q) + 1e-8)
    mn = mat / (np.linalg.norm(mat, axis=1, keepdims=True) + 1e-8)
    sims = mn @ qn
    idx = np.argsort(-sims)[:top_k]
    out = [{"text": items[i]["text"],
            "source": items[i].get("source", "?"),
            "score": float(sims[i])} for i in idx]
    return [h for h in out if h["score"] >= min_score]


def reindex():
    """Muling i-embed ang lahat ng naka-store na chunks gamit ang tamang document prefix.
    Patakbuhin ito nang isang beses pagkatapos i-update ang file na ito."""
    items = _load()
    for it in items:
        it["embedding"] = embed(it["text"], DOC_PREFIX)
    _save(items)
    return len(items)


if __name__ == "__main__":
    n = reindex()
    print(f"Reindexed {n} chunks with the document prefix.")