"""
NUST FAQ Backend Server
=======================
FastAPI server with:
  - FAQ scraper (runs once on startup, refreshes every 24h)
  - 1-hour query result cache
  - Async request queue (handles concurrent users)
  - Ollama integration (CPU-friendly small LLMs)
  - Keyword + optional semantic retrieval
  - Health, stats, and cache endpoints

Run:
    pip install -r requirements.txt
    python server.py
"""

import asyncio
import hashlib
import json
import logging
import os
import re
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime
from math import sqrt
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────────────
FAQS_URL        = "https://nust.edu.pk/faqs/"
FAQ_JSON_PATH   = os.getenv("FAQ_JSON_PATH", "nust_faqs.json")
CACHE_TTL       = 3600          # 1 hour in seconds
TOP_K           = 3            # FAQ chunks injected into prompt
MAX_QUEUE_SIZE  = 50            # max concurrent pending requests
OLLAMA_URL      = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL    = os.getenv("OLLAMA_MODEL", "tinyllama")   # CPU-friendly default
OLLAMA_TIMEOUT  = 120           # seconds
EMBED_MODEL     = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
EMBED_TIMEOUT   = 60
EMBED_CACHE_PATH = "faq_embeddings.json"
ENABLE_SEMANTIC = os.getenv("ENABLE_SEMANTIC", "1") != "0"
KEYWORD_WEIGHT  = 0.45
SEMANTIC_WEIGHT = 0.55
SEMANTIC_MIN_SIM = float(os.getenv("SEMANTIC_MIN_SIM", "0.25"))
KEYWORD_ONLY_THRESHOLD = int(os.getenv("KEYWORD_ONLY_THRESHOLD", "6"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("nust-faq")

# ─────────────────────────────────────────────────────────────────────────────
# IN-MEMORY STATE
# ─────────────────────────────────────────────────────────────────────────────
state = {
    "faqs": [],
    "faq_loaded_at": 0.0,
    "faq_mtime": 0.0,
    "embeddings": [],
    "embed_ready": False,
    "cache": {},          # {hash: {answer, ts, question}}
    "stats": defaultdict(int),
    "queue_size": 0,
}
# Semaphore to limit concurrent Ollama calls (CPU can't handle too many)
ollama_semaphore = asyncio.Semaphore(3)

def load_faqs() -> list[dict]:
    """Load FAQs from disk (pre-scraped JSON)."""
    candidates = [
        FAQ_JSON_PATH,
        os.path.join(os.path.dirname(__file__), "..", "nust_faqs.json"),
    ]
    path = next((p for p in candidates if os.path.exists(p)), None)
    if not path:
        raise FileNotFoundError(
            f"{FAQ_JSON_PATH} not found. Place your scraped JSON in the backend or project root, "
            "or set FAQ_JSON_PATH."
        )
    with open(path, encoding="utf-8") as f:
        faqs = json.load(f)
    log.info("Loaded %d FAQs from %s", len(faqs), path)
    return faqs


def _ensure_faq_ids(faqs: list[dict]) -> None:
    for i, f in enumerate(faqs):
        f["id"] = i


def _normalize(vec: list[float]) -> list[float]:
    denom = sqrt(sum(v * v for v in vec)) or 1.0
    return [v / denom for v in vec]


async def _get_embedding(client: httpx.AsyncClient, text: str) -> Optional[list[float]]:
    try:
        resp = await client.post(
            f"{OLLAMA_URL}/api/embeddings",
            json={"model": EMBED_MODEL, "prompt": text},
        )
        resp.raise_for_status()
        data = resp.json()
        emb = data.get("embedding")
        if emb:
            return _normalize(emb)
    except Exception as e:
        log.warning("Embedding failed: %s", e)
    return None


async def prepare_embeddings(faqs: list[dict]) -> None:
    if not ENABLE_SEMANTIC:
        log.info("Semantic retrieval disabled (ENABLE_SEMANTIC=0)")
        return

    mtime = os.path.getmtime(FAQ_JSON_PATH) if os.path.exists(FAQ_JSON_PATH) else 0.0
    if os.path.exists(EMBED_CACHE_PATH):
        try:
            with open(EMBED_CACHE_PATH, encoding="utf-8") as f:
                cache = json.load(f)
            if (
                cache.get("model") == EMBED_MODEL
                and cache.get("faq_mtime") == mtime
                and len(cache.get("vectors", [])) == len(faqs)
            ):
                state["embeddings"] = cache["vectors"]
                state["embed_ready"] = True
                state["faq_mtime"] = mtime
                log.info("Loaded embeddings cache (%d vectors)", len(state["embeddings"]))
                return
        except Exception as e:
            log.warning("Embedding cache load failed: %s", e)

    log.info("Building embeddings with model '%s'...", EMBED_MODEL)
    vectors: list[Optional[list[float]]] = []
    async with httpx.AsyncClient(timeout=EMBED_TIMEOUT) as client:
        for f in faqs:
            text = f"Q: {f['question']}\nA: {f['answer']}"[:1200]
            vec = await _get_embedding(client, text)
            vectors.append(vec)

    state["embeddings"] = vectors
    state["embed_ready"] = any(v is not None for v in vectors)
    state["faq_mtime"] = mtime

    try:
        with open(EMBED_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump({"model": EMBED_MODEL, "faq_mtime": mtime, "vectors": vectors}, f)
        log.info("Saved embeddings cache to %s", EMBED_CACHE_PATH)
    except Exception as e:
        log.warning("Embedding cache save failed: %s", e)


# ─────────────────────────────────────────────────────────────────────────────
# RETRIEVAL  (returns enriched source objects for transparency)
# ─────────────────────────────────────────────────────────────────────────────
def keyword_retrieve(query: str, faqs: list[dict], top_k: int = TOP_K) -> list[dict]:
    """
    Keyword retrieval with transparency metadata:
      - raw_score      : weighted keyword hit count
      - confidence     : 0-100 normalised score
      - matched_terms  : which query words were found
      - match_location : 'question' | 'answer' | 'both'
      - excerpt        : short snippet showing match context
    """
    stop_words = {
        "what", "is", "are", "how", "the", "a", "an", "in", "of", "to",
        "for", "do", "does", "i", "me", "my", "about", "at", "nust",
        "can", "tell", "please", "give", "want", "know",
    }
    query_words = set(re.sub(r"[^\w\s]", "", query.lower()).split()) - stop_words
    if not query_words:
        # fallback: use all words
        query_words = set(re.sub(r"[^\w\s]", "", query.lower()).split())

    scored = []
    for faq in faqs:
        q_text  = faq["question"].lower()
        a_text  = faq["answer"].lower()
        full    = q_text + " " + a_text

        matched_terms = []
        raw_score = 0
        in_q = in_a = False
        for w in query_words:
            if w in q_text:
                raw_score += 3   # title match is worth more
                matched_terms.append(w)
                in_q = True
            elif w in a_text:
                raw_score += 1
                matched_terms.append(w)
                in_a = True

        if raw_score == 0:
            continue

        # match_location label
        if in_q and in_a:
            match_location = "question & answer"
        elif in_q:
            match_location = "question"
        else:
            match_location = "answer"

        # excerpt: first 200 chars of answer that contains a matched term
        excerpt = ""
        for term in matched_terms:
            idx = a_text.find(term)
            if idx != -1:
                start = max(0, idx - 60)
                end   = min(len(faq["answer"]), idx + 140)
                excerpt = ("…" if start > 0 else "") + faq["answer"][start:end].strip() + "…"
                break
        if not excerpt:
            excerpt = faq["answer"][:200].strip() + "…"

        scored.append((raw_score, {
            **faq,
            "_score":          raw_score,
            "_matched_terms":  list(set(matched_terms)),
            "_match_location": match_location,
            "_excerpt":        excerpt,
        }))

    scored.sort(key=lambda x: -x[0])

    # normalise confidence 0-100 based on top score
    results = [item for _, item in scored[:top_k]]
    if results:
        top = results[0]["_score"]
        for r in results:
            r["_confidence"] = min(100, round((r["_score"] / max(top, 1)) * 100))

    return results


async def semantic_retrieve(query: str, faqs: list[dict], top_k: int = TOP_K) -> list[dict]:
    if not state["embed_ready"] or not state["embeddings"]:
        return []

    async with httpx.AsyncClient(timeout=EMBED_TIMEOUT) as client:
        q_vec = await _get_embedding(client, query)
    if not q_vec:
        return []

    scored: list[tuple[float, dict]] = []
    for faq, vec in zip(faqs, state["embeddings"]):
        if vec is None:
            continue
        sim = sum(a * b for a, b in zip(q_vec, vec))
        if sim < SEMANTIC_MIN_SIM:
            continue
        scored.append((sim, {
            **faq,
            "_sem_score": sim,
            "_matched_terms": [],
            "_match_location": "semantic",
            "_excerpt": faq["answer"][:200].strip() + "…",
        }))

    scored.sort(key=lambda x: -x[0])
    results = [item for _, item in scored[:top_k]]
    return results


async def hybrid_retrieve(query: str, faqs: list[dict], top_k: int = TOP_K) -> list[dict]:
    kw = keyword_retrieve(query, faqs, top_k=top_k)
    kw_top = kw[0].get("_score", 0) if kw else 0
    if kw_top >= KEYWORD_ONLY_THRESHOLD or not ENABLE_SEMANTIC:
        return kw

    sem = await semantic_retrieve(query, faqs, top_k=top_k) if ENABLE_SEMANTIC else []

    by_id: dict[int, dict] = {}
    for f in kw:
        if "id" in f:
            by_id[f["id"]] = f
    for f in sem:
        fid = f.get("id")
        if fid is None:
            continue
        if fid in by_id:
            by_id[fid]["_sem_score"] = f.get("_sem_score", 0)
        else:
            by_id[fid] = f

    items = list(by_id.values())
    if not items:
        return []
    kw_max = max((f.get("_score", 0) for f in items), default=0)
    sem_max = max((f.get("_sem_score", 0) for f in items), default=0)

    for f in items:
        kw_norm = (f.get("_score", 0) / kw_max) if kw_max else 0
        sem_norm = (f.get("_sem_score", 0) / sem_max) if sem_max else 0
        combined = (KEYWORD_WEIGHT * kw_norm) + (SEMANTIC_WEIGHT * sem_norm)
        f["_score"] = combined
        f["_confidence"] = min(100, round(combined * 100))
        if "_excerpt" not in f:
            f["_excerpt"] = f["answer"][:200].strip() + "…"
        if "_matched_terms" not in f:
            f["_matched_terms"] = []
        if "_match_location" not in f:
            f["_match_location"] = "semantic"

    items.sort(key=lambda x: -x.get("_score", 0))
    return items[:top_k]


# ─────────────────────────────────────────────────────────────────────────────
# CACHE
# ─────────────────────────────────────────────────────────────────────────────
def cache_key(question: str, model: str) -> str:
    q = re.sub(r"\s+", " ", question).strip().lower()
    m = model.replace(":latest", "").strip().lower()
    return hashlib.md5(f"{q}|{m}".encode()).hexdigest()


def cache_get(key: str) -> Optional[dict]:
    entry = state["cache"].get(key)
    if entry and (time.time() - entry["ts"]) < CACHE_TTL:
        return entry
    if entry:
        del state["cache"][key]  # expired
    return None


def cache_set(key: str, question: str, answer: str, sources: list,
             prompt: str = "", retrieval: dict = None):
    state["cache"][key] = {
        "answer":      answer,
        "question":    question,
        "sources":     sources,
        "prompt_sent": prompt,
        "retrieval":   retrieval or {},
        "ts":          time.time(),
        "cached":      True,
    }
    # Evict oldest if cache grows large
    if len(state["cache"]) > 500:
        oldest = min(state["cache"], key=lambda k: state["cache"][k]["ts"])
        del state["cache"][oldest]


def cache_stats() -> dict:
    now = time.time()
    valid = sum(1 for v in state["cache"].values() if now - v["ts"] < CACHE_TTL)
    return {
        "total_entries": len(state["cache"]),
        "valid_entries": valid,
        "ttl_seconds": CACHE_TTL,
    }


# ─────────────────────────────────────────────────────────────────────────────
# LLM
# ─────────────────────────────────────────────────────────────────────────────
def build_prompt(question: str, relevant_faqs: list[dict]) -> str:
    context = "\n\n".join(
        f"FAQ {i}:\nQ: {f['question']}\nA: {f['answer'][:400]}"
        for i, f in enumerate(relevant_faqs, 1)
    )
    return f"""You are a strict NUST FAQ assistant. You must only answer using the provided FAQ context.

Rules:
1) Use ONLY the context below. Do not use general knowledge.
2) If the answer is not explicitly stated in the context, reply EXACTLY with:
   "I don't have that specific information in the NUST FAQs. Please visit nust.edu.pk or contact admissions."
3) If the context contains the answer, respond with the specific details from the context. Do not omit conditions, numbers, dates, or locations.
4) Keep the response concise (2-4 sentences). No extra commentary.

--- NUST FAQ CONTEXT ---
{context}
--- END CONTEXT ---

Question: {question}

Answer:"""


async def ask_ollama(prompt: str, model: str) -> str:
    async with ollama_semaphore:
        try:
            async with httpx.AsyncClient(timeout=OLLAMA_TIMEOUT) as client:
                resp = await client.post(
                    f"{OLLAMA_URL}/api/generate",
                    json={
                        "model": model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "temperature": 0.2,
                            "top_p": 0.9,
                            "num_predict": 160,
                            "num_ctx": 1024,
                        },
                    },
                )
                if resp.status_code == 400:
                    detail = resp.text.strip()
                    raise HTTPException(400, f"Ollama rejected model '{model}'. {detail}")
                resp.raise_for_status()
                data = resp.json()
                return data.get("response", "").strip()
        except httpx.ConnectError:
            raise HTTPException(503, "Ollama not running. Start with: ollama serve")
        except httpx.TimeoutException:
            raise HTTPException(504, "LLM timed out. Try a smaller model.")
        except Exception as e:
            raise HTTPException(500, f"LLM error: {str(e)}")


async def ask_ollama_stream(prompt: str, model: str):
    async with ollama_semaphore:
        try:
            async with httpx.AsyncClient(timeout=OLLAMA_TIMEOUT) as client:
                async with client.stream(
                    "POST",
                    f"{OLLAMA_URL}/api/generate",
                    json={
                        "model": model,
                        "prompt": prompt,
                        "stream": True,
                        "options": {"temperature": 0.2, "num_predict": 160, "num_ctx": 1024},
                    },
                ) as resp:
                    async for line in resp.aiter_lines():
                        if line:
                            try:
                                chunk = json.loads(line)
                                token = chunk.get("response", "")
                                if token:
                                    yield token
                                if chunk.get("done"):
                                    break
                            except json.JSONDecodeError:
                                continue
        except httpx.ConnectError:
            yield "[ERROR: Ollama not running. Start with: ollama serve]"


# ─────────────────────────────────────────────────────────────────────────────
# APP LIFESPAN
# ─────────────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Starting NUST FAQ server…")
    loop = asyncio.get_event_loop()
    faqs = await loop.run_in_executor(None, load_faqs)
    _ensure_faq_ids(faqs)
    state["faqs"] = faqs
    state["faq_loaded_at"] = time.time()
    if ENABLE_SEMANTIC:
        asyncio.create_task(prepare_embeddings(faqs))
    log.info("Server ready. %d FAQs loaded.", len(faqs))
    yield
    log.info("Server shutting down.")


app = FastAPI(title="NUST FAQ API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─────────────────────────────────────────────────────────────────────────────
# MODELS
# ─────────────────────────────────────────────────────────────────────────────
class AskRequest(BaseModel):
    question: str
    model: Optional[str] = None
    stream: Optional[bool] = False


class AskResponse(BaseModel):
    answer: str
    question: str
    sources: list
    cached: bool
    model: str
    latency_ms: int
    prompt_sent: Optional[str] = None   # full prompt for transparency
    retrieval: Optional[dict] = None    # retrieval metadata


# ─────────────────────────────────────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    faq_age = time.time() - state["faq_loaded_at"]
    ollama_ok = False
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r = await c.get(f"{OLLAMA_URL}/api/tags")
            ollama_ok = r.status_code == 200
    except Exception:
        pass

    return {
        "status": "ok",
        "faqs_loaded": len(state["faqs"]),
        "faq_age_seconds": round(faq_age),
        "ollama": "connected" if ollama_ok else "disconnected",
        "semantic": {
            "enabled": ENABLE_SEMANTIC,
            "ready": state["embed_ready"],
            "model": EMBED_MODEL,
        },
        "cache": cache_stats(),
        "queue_size": state["queue_size"],
    }


@app.get("/models")
async def list_models():
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(f"{OLLAMA_URL}/api/tags")
            r.raise_for_status()
            raw = [m["name"] for m in r.json().get("models", [])]
            models = [m for m in raw if m != EMBED_MODEL and "embed" not in m.lower()]
            return {"models": models, "recommended": ["tinyllama", "phi3", "llama3.2", "mistral"]}
    except Exception:
        return {"models": [], "error": "Ollama not reachable", "recommended": ["tinyllama", "phi3"]}


@app.post("/ask", response_model=AskResponse)
async def ask(req: AskRequest):
    question = req.question.strip()
    if not question:
        raise HTTPException(400, "Question cannot be empty")
    if len(question) > 500:
        raise HTTPException(400, "Question too long (max 500 chars)")
    if not state["faqs"]:
        raise HTTPException(503, "FAQs not loaded yet, please wait")

    model = req.model or OLLAMA_MODEL
    key = cache_key(question, model)
    t0 = time.time()

    # Cache hit
    cached = cache_get(key)
    if cached:
        state["stats"]["cache_hits"] += 1
        return {**cached, "model": model, "latency_ms": int((time.time() - t0) * 1000)}

    # Queue guard
    if state["queue_size"] >= MAX_QUEUE_SIZE:
        raise HTTPException(429, "Server busy, please try again shortly")

    state["queue_size"] += 1
    state["stats"]["total_requests"] += 1

    try:
        relevant = await hybrid_retrieve(question, state["faqs"])
        if not relevant:
            answer = "I don't have that specific information in the NUST FAQs. Please visit nust.edu.pk or contact admissions."
            retrieval_info = {
                "method": "no_match",
                "faqs_searched": len(state["faqs"]),
                "top_k": 0,
                "model": model,
                "temperature": 0.2,
                "context_window": 1024,
                "embed_model": EMBED_MODEL if ENABLE_SEMANTIC else None,
            }
            result = {
                "answer": answer,
                "question": question,
                "sources": [],
                "retrieval": retrieval_info,
                "prompt_sent": "",
                "cached": False,
                "model": model,
                "latency_ms": int((time.time() - t0) * 1000),
            }
            cache_set(key, question, answer, [], "", retrieval_info)
            state["stats"]["cache_misses"] += 1
            return result

        # Build rich source objects for transparency
        sources = [
            {
                "question":      f["question"],
                "answer_excerpt": f.get("_excerpt", f["answer"][:200] + "…"),
                "url":           f["url"],
                "category":      f.get("category", "General"),
                "confidence":    f.get("_confidence", 0),
                "matched_terms": f.get("_matched_terms", []),
                "match_location": f.get("_match_location", "answer"),
                "scraped_from":  FAQS_URL,
            }
            for f in relevant
        ]

        # Build prompt using clean FAQ dicts (strip internal _ keys)
        clean_relevant = [{k: v for k, v in f.items() if not k.startswith("_")} for f in relevant]
        prompt = build_prompt(question, clean_relevant)
        answer = await ask_ollama(prompt, model)
        fallback = "I don't have that specific information in the NUST FAQs. Please visit nust.edu.pk or contact admissions."
        if answer.strip().startswith(fallback):
            sources = []

        method_label = "hybrid (keyword + semantic)" if (ENABLE_SEMANTIC and state["embed_ready"]) else "keyword (title boosted)"
        retrieval_info = {
            "method":         method_label,
            "faqs_searched":  len(state["faqs"]),
            "top_k":          len(relevant),
            "model":          model,
            "temperature":    0.2,
            "context_window": 2048,
            "embed_model":    EMBED_MODEL if ENABLE_SEMANTIC else None,
        }

        result = {
            "answer":      answer,
            "question":    question,
            "sources":     sources,
            "retrieval":   retrieval_info,
            "prompt_sent": prompt,          # full prompt for UI transparency view
            "cached":      False,
            "model":       model,
            "latency_ms":  int((time.time() - t0) * 1000),
        }
        cache_set(key, question, answer, sources, prompt, retrieval_info)
        state["stats"]["cache_misses"] += 1
        return result
    finally:
        state["queue_size"] -= 1


@app.post("/ask/stream")
async def ask_stream(req: AskRequest):
    question = req.question.strip()
    if not question or not state["faqs"]:
        raise HTTPException(400, "Bad request")

    model = req.model or OLLAMA_MODEL
    key = cache_key(question, model)
    cached = cache_get(key)
    if cached:
        async def generate_cached():
            yield f"data: {json.dumps({'token': cached['answer']})}\n\n"
            yield f"data: {json.dumps({'done': True, 'sources': cached.get('sources', [])})}\n\n"

        state["stats"]["cache_hits"] += 1
        return StreamingResponse(generate_cached(), media_type="text/event-stream")
    relevant = await hybrid_retrieve(question, state["faqs"])
    if not relevant:
        async def generate_oob():
            fallback = "I don't have that specific information in the NUST FAQs. Please visit nust.edu.pk or contact admissions."
            yield f"data: {json.dumps({'token': fallback})}\n\n"
            yield f"data: {json.dumps({'done': True, 'sources': []})}\n\n"
            cache_set(key, question, fallback, [])

        return StreamingResponse(generate_oob(), media_type="text/event-stream")
    clean_relevant = [{k: v for k, v in f.items() if not k.startswith("_")} for f in relevant]
    prompt = build_prompt(question, clean_relevant)

    async def generate():
        full = ""
        async for token in ask_ollama_stream(prompt, model):
            full += token
            yield f"data: {json.dumps({'token': token})}\n\n"
        # Send sources at the end
        fallback = "I don't have that specific information in the NUST FAQs. Please visit nust.edu.pk or contact admissions."
        sources = [
            {
                "question":      f["question"],
                "answer_excerpt": f.get("_excerpt", f["answer"][:200] + "…"),
                "url":           f["url"],
                "category":      f.get("category", "General"),
                "confidence":    f.get("_confidence", 0),
                "matched_terms": f.get("_matched_terms", []),
                "match_location": f.get("_match_location", "answer"),
                "scraped_from":  FAQS_URL,
            }
            for f in relevant
        ]
        if full.strip().startswith(fallback):
            sources = []
        yield f"data: {json.dumps({'done': True, 'sources': sources})}\n\n"
        cache_set(key, question, full, sources)

    return StreamingResponse(generate(), media_type="text/event-stream")


@app.get("/faqs")
async def get_faqs(search: Optional[str] = None, limit: int = 20):
    faqs = state["faqs"]
    if search:
        faqs = await hybrid_retrieve(search, faqs, top_k=limit)
    else:
        faqs = faqs[:limit]
    return {"faqs": faqs, "total": len(state["faqs"])}


@app.get("/stats")
async def stats():
    return {
        "requests": dict(state["stats"]),
        "cache": cache_stats(),
        "faqs_loaded": len(state["faqs"]),
        "faq_loaded_at": datetime.fromtimestamp(state["faq_loaded_at"]).isoformat(),
        "semantic": {
            "enabled": ENABLE_SEMANTIC,
            "ready": state["embed_ready"],
            "model": EMBED_MODEL,
        },
    }


@app.post("/cache/clear")
async def clear_cache():
    count = len(state["cache"])
    state["cache"].clear()
    return {"cleared": count, "message": f"Cleared {count} cached entries"}


@app.post("/faqs/refresh")
async def refresh_faqs():
    loop = asyncio.get_event_loop()
    faqs = await loop.run_in_executor(None, load_faqs)
    _ensure_faq_ids(faqs)
    state["faqs"] = faqs
    state["faq_loaded_at"] = time.time()
    state["embed_ready"] = False
    if ENABLE_SEMANTIC:
        asyncio.create_task(prepare_embeddings(faqs))
    return {"faqs_loaded": len(faqs), "message": "FAQs refreshed successfully"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=False, log_level="info")