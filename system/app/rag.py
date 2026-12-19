import os
import time

import numpy as np
import pandas as pd
import faiss
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY belum di-set. Isi di file .env.")

KB_PATH = os.getenv("KB_PATH", "data/it_helpdesk_knowledge_base.csv")
EMBED_MODEL = os.getenv("EMBED_MODEL", "gemini-embedding-001")
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
TOP_K = int(os.getenv("TOP_K", "3"))

client = genai.Client(api_key=GEMINI_API_KEY)


def load_documents(path: str = KB_PATH) -> list[str]:
    df = pd.read_csv(path).fillna("")
    docs = []
    for _, row in df.iterrows():
        docs.append(" | ".join(f"{col}: {row[col]}" for col in df.columns))
    return docs


def embed_texts(texts: list[str], task_type: str) -> np.ndarray:
    vectors = []
    for i in range(0, len(texts), 100):
        result = client.models.embed_content(
            model=EMBED_MODEL,
            contents=texts[i:i + 100],
            config=types.EmbedContentConfig(task_type=task_type),
        )
        vectors.extend(e.values for e in result.embeddings)
    arr = np.array(vectors, dtype="float32")
    faiss.normalize_L2(arr)
    return arr


def build_index(docs: list[str]) -> faiss.Index:
    vectors = embed_texts(docs, task_type="RETRIEVAL_DOCUMENT")
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    return index


DOCUMENTS = load_documents()
INDEX = build_index(DOCUMENTS)
print(f"[RAG] Index FAISS siap: {INDEX.ntotal} dokumen.")


def semantic_search(query: str, top_k: int = TOP_K) -> list[dict]:
    q_vec = embed_texts([query], task_type="RETRIEVAL_QUERY")
    scores, ids = INDEX.search(q_vec, top_k)
    return [{"score": round(float(s), 4), "content": DOCUMENTS[i]}
            for s, i in zip(scores[0], ids[0]) if i != -1]


def build_prompt(query: str, contexts: list[dict]) -> str:
    context_text = "\n".join(f"[{i + 1}] {c['content']}" for i, c in enumerate(contexts))
    return f"""PERSONA:
Kamu adalah AI Helpdesk Assistant untuk tim People & IT Operations perusahaan. Kamu ramah, singkat, dan akurat.

TASK:
Jawab pertanyaan karyawan HANYA berdasarkan CONTEXT di bawah.
Jika CONTEXT tidak memuat jawabannya, katakan dengan jujur bahwa kamu tidak menemukan informasinya
dan sarankan karyawan menghubungi tim People/IT. Jangan mengarang.

CONTEXT:
{context_text}

FORMAT:
- Jawab dalam bahasa yang sama dengan pertanyaan.
- Maksimal 5 kalimat, boleh pakai poin bernomor untuk langkah-langkah.
- Akhiri dengan sumber yang dipakai, contoh: (Sumber: [1], [2]).

PERTANYAAN:
{query}
"""


def _usage_to_dict(usage) -> dict:
    """Ambil jumlah token dari response Gemini (aman jika kosong)."""
    if usage is None:
        return {"prompt_tokens": None, "output_tokens": None,
                "thoughts_tokens": None, "total_tokens": None}
    return {
        "prompt_tokens": usage.prompt_token_count,
        "output_tokens": usage.candidates_token_count,
        "thoughts_tokens": usage.thoughts_token_count,
        "total_tokens": usage.total_token_count,
    }


def generate_answer(query: str) -> dict:
    # [EVALUASI] Ukur waktu tiap tahap: retrieval (embedding + FAISS) dan LLM call.
    t0 = time.perf_counter()
    contexts = semantic_search(query)
    t1 = time.perf_counter()
    prompt = build_prompt(query, contexts)
    response = client.models.generate_content(model=LLM_MODEL, contents=prompt)
    t2 = time.perf_counter()

    answer = (response.text or "").strip()
    if not answer:
        raise RuntimeError("LLM mengembalikan jawaban kosong.")

    metrics = {
        "retrieval_ms": round((t1 - t0) * 1000, 1),
        "llm_ms": round((t2 - t1) * 1000, 1),
        "llm_called": True,
        "top_score": contexts[0]["score"] if contexts else None,
        "prompt_chars": len(prompt),
        **_usage_to_dict(response.usage_metadata),
    }
    return {"answer": answer, "sources": contexts, "_metrics": metrics}
