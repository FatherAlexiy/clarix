import numpy as np
from sentence_transformers import SentenceTransformer

_model = None

EMBED_CHUNK_CHARS = 280
EMBED_MAX_CHUNKS = 8


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer('paraphrase-multilingual-MiniLM-L12-v2')
    return _model


def get_embedding(text: str) -> list:
    text = (text or '').strip()
    model = _get_model()
    if len(text) <= EMBED_CHUNK_CHARS:
        return model.encode(text).tolist()

    chunks = [text[i : i + EMBED_CHUNK_CHARS] for i in range(0, len(text), EMBED_CHUNK_CHARS)][
        :EMBED_MAX_CHUNKS
    ]
    vectors = model.encode(chunks)
    mean = vectors.mean(axis=0)
    norm = np.linalg.norm(mean)
    if norm > 0:
        mean = mean / norm
    return mean.tolist()
