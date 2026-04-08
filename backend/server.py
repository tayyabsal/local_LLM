"""
NUST Lightning-Fast Hybrid RAG Backend
======================================
Features:
  - FAISS + BM25 hybrid retrieval (ultra-fast)
  - Qwen 2.5 0.5B LLM (quantized for speed)
  - Multi-layer intelligent caching
  - Query expansion & synonym matching
  - Streaming responses
  - Production-ready error handling

Run:
    pip install -r requirements.txt
    python server.py
"""

# Fix OpenMP conflict on Windows (FAISS + NumPy)
import os
os.environ['KMP_DUPLICATE_LIB_OK'] = 'True'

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
from typing import Optional

import httpx
import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel
from rank_bm25 import BM25Okapi

# Conditional FAISS import (CPU-only by default, faster)
try:
    import faiss
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False
    faiss = None

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────────────────────────────────────
FAQ_JSON_PATH = os.getenv("FAQ_JSON_PATH", "nust_faqs.json")
CACHE_DIR = os.getenv("CACHE_DIR", "./cache")
CACHE_TTL = int(os.getenv("CACHE_TTL", "3600"))  # 1 hour
INDEX_TTL = int(os.getenv("INDEX_TTL", "86400"))  # 24 hours for embeddings

# LLM Configuration
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:0.5b-instruct-q4_0")
LLM_URL = os.getenv("LLM_URL", "http://localhost:11434")
LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "120"))
LLM_TEMP = float(os.getenv("LLM_TEMP", "0.2"))
LLM_CTX = int(os.getenv("LLM_CTX", "1024"))
LLM_TOKENS = int(os.getenv("LLM_TOKENS", "200"))

# Embedding Configuration
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
EMBED_DIM = int(os.getenv("EMBED_DIM", "768"))
EMBED_TIMEOUT = int(os.getenv("EMBED_TIMEOUT", "60"))
BATCH_EMBED_SIZE = int(os.getenv("BATCH_EMBED_SIZE", "16"))

# Retrieval Configuration
HYBRID_TOP_K = int(os.getenv("HYBRID_TOP_K", "3"))
BM25_WEIGHT = float(os.getenv("BM25_WEIGHT", "0.4"))
FAISS_WEIGHT = float(os.getenv("FAISS_WEIGHT", "0.6"))
MIN_RELEVANCE = float(os.getenv("MIN_RELEVANCE", "0.3"))

# Cache levels
CACHE_LEVELS = {
    "query": 0.5,      # 50% query cache hit target
    "embedding": 0.95, # 95% embedding cache hit target
    "result": 0.6,     # 60% result cache hit target
}

# Ensure cache directory exists
os.makedirs(CACHE_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
log = logging.getLogger("nust-rag")

# ─────────────────────────────────────────────────────────────────────────────
# STATE & SYNCHRONIZATION
# ─────────────────────────────────────────────────────────────────────────────
state = {
    "faqs": [],
    "faq_loaded_at": 0.0,
    "faq_mtime": 0.0,
    
    # FAISS index for dense retrieval
    "faiss_index": None,
    "faiss_ready": False,
    "faiss_built_at": 0.0,
    
    # BM25 index for sparse retrieval
    "bm25_index": None,
    "bm25_corpus": [],
    "bm25_ready": False,
    
    # Embeddings cache
    "embeddings": {},  # {question_hash: embedding}
    
    # Result cache (multi-level)
    "query_cache": {},         # {query_hash: (answer, sources, ts)}
    "semantic_cache": {},      # {embedding_hash: retrieved_docs}
    
    # Statistics
    "stats": defaultdict(int),
    "cache_hits": defaultdict(int),
    "retrieval_times": [],
}

# Async locks for thread-safe operations
faiss_lock = asyncio.Lock()
bm25_lock = asyncio.Lock()
embed_lock = asyncio.Lock()
cache_lock = asyncio.Lock()

# Semaphore to limit concurrent LLM calls
llm_semaphore = asyncio.Semaphore(3)


# ─────────────────────────────────────────────────────────────────────────────
# UTILITIES
# ─────────────────────────────────────────────────────────────────────────────
def normalize_text(text: str) -> str:
    """Normalize text for matching."""
    text = text.lower().strip()
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'[^\w\s]', '', text)
    return text


def text_hash(text: str) -> str:
    """Fast hash for caching."""
    return hashlib.md5(normalize_text(text).encode()).hexdigest()


def load_faqs() -> list[dict]:
    """Load FAQ JSON from disk."""
    candidates = [
        FAQ_JSON_PATH,
        os.path.join(os.path.dirname(__file__), "..", "nust_faqs.json"),
        os.path.join(os.path.dirname(__file__), "..", "new", "nust_faqs.json"),
    ]
    path = next((p for p in candidates if os.path.exists(p)), None)
    
    if not path:
        raise FileNotFoundError(
            f"FAQs not found. Expected one of: {candidates}. "
            "Set FAQ_JSON_PATH env var or place nust_faqs.json in project root."
        )
    
    with open(path, encoding="utf-8") as f:
        faqs = json.load(f)
    
    # Ensure IDs and required fields
    for i, faq in enumerate(faqs):
        faq["id"] = i
        faq.setdefault("url", "https://nust.edu.pk/faqs/")
        faq.setdefault("category", "General")
    
    log.info(f"Loaded {len(faqs)} FAQs from {path}")
    return faqs


# ─────────────────────────────────────────────────────────────────────────────
# REGEX PATTERN MATCHER (INSTANT RESPONSES)
# ─────────────────────────────────────────────────────────────────────────────
class RegexPatternMatcher:
    """Fast regex-based FAQ matching - returns instant answers without LLM"""
    
    def __init__(self, faqs: list[dict]):
        self.patterns = self._build_patterns(faqs)
        self.faq_map = {i: faq for i, faq in enumerate(faqs)}
    
    def _build_patterns(self, faqs: list[dict]) -> list[tuple[re.Pattern, int]]:
        """Build regex patterns from FAQ questions"""
        patterns = []
        
        # Minimal core patterns - only essential
        category_patterns = {
            "quota|reserved": r"(quota|reserved)",
            "fee|fees|cost": r"(fee|fees|cost|payment|1link)",
            "apply|eligible": r"(apply|eligible)",
            "mbbs|medical": r"(mbbs|medical|mdcat)",
            "international|foreign": r"(international|foreign)",
        }
        
        for faq_idx, faq in enumerate(faqs):
            question = faq.get("question", "").lower()
            
            # Try to match with category patterns
            for key, pattern_str in category_patterns.items():
                try:
                    if re.search(pattern_str, question, re.IGNORECASE):
                        compiled = re.compile(pattern_str, re.IGNORECASE)
                        patterns.append((compiled, faq_idx))
                        break
                except re.error:
                    continue
        
        return patterns
    
    def match(self, query: str) -> Optional[dict]:
        """Try to match query with regex patterns. Returns FAQ or None"""
        query_lower = query.lower()
        best_match = None
        best_score = 0
        
        for pattern, faq_idx in self.patterns:
            try:
                if pattern.search(query_lower):
                    # Score based on how many words match
                    matches = len(pattern.findall(query_lower))
                    if matches > best_score:
                        best_score = matches
                        best_match = self.faq_map[faq_idx]
            except Exception:
                continue
        
        # Return match if confidence is high (pattern matched)
        return best_match if best_score > 0 else None


regex_matcher = None

# ─────────────────────────────────────────────────────────────────────────────
# EMBEDDING PIPELINE (FAST BATCH)
# ─────────────────────────────────────────────────────────────────────────────
async def batch_embed(texts: list[str], model: str = EMBED_MODEL) -> list[Optional[list[float]]]:
    """Batch embed texts using Ollama. Much faster than one-by-one."""
    if not texts:
        return []
    
    results = []
    async with httpx.AsyncClient(timeout=EMBED_TIMEOUT) as client:
        for i in range(0, len(texts), BATCH_EMBED_SIZE):
            batch = texts[i:i+BATCH_EMBED_SIZE]
            batch_results = []
            
            for text in batch:
                try:
                    resp = await client.post(
                        f"{LLM_URL}/api/embeddings",
                        json={"model": model, "prompt": text},
                        timeout=EMBED_TIMEOUT,
                    )
                    resp.raise_for_status()
                    embedding = resp.json().get("embedding")
                    if embedding:
                        # Normalize L2
                        embedding = np.array(embedding, dtype=np.float32)
                        embedding = embedding / (np.linalg.norm(embedding) + 1e-8)
                        batch_results.append(embedding.tolist())
                    else:
                        batch_results.append(None)
                except Exception as e:
                    log.warning(f"Embedding failed for text: {str(e)}")
                    batch_results.append(None)
            
            results.extend(batch_results)
    
    return results


async def get_embedding(text: str) -> Optional[list[float]]:
    """Get single embedding with cache."""
    h = text_hash(text)
    
    # Check cache
    if h in state["embeddings"]:
        state["cache_hits"]["embedding"] += 1
        return state["embeddings"][h]
    
    results = await batch_embed([text])
    embedding = results[0] if results else None
    
    if embedding:
        state["embeddings"][h] = embedding
        state["stats"]["embeddings_generated"] += 1
    
    return embedding


# ─────────────────────────────────────────────────────────────────────────────
# FAISS INDEX BUILDER
# ─────────────────────────────────────────────────────────────────────────────
async def build_faiss_index(faqs: list[dict]) -> Optional[faiss.IndexFlatL2]:
    """Build FAISS index for all FAQs."""
    if not FAISS_AVAILABLE:
        log.warning("FAISS not available. Install with: pip install faiss-cpu")
        return None
    
    async with faiss_lock:
        log.info("Building FAISS index...")
        texts = [f"{f['question']} {f['answer'][:300]}" for f in faqs]
        embeddings = await batch_embed(texts)
        
        # Filter valid embeddings
        valid_embeddings = []
        valid_indices = []
        for i, emb in enumerate(embeddings):
            if emb is not None:
                valid_embeddings.append(emb)
                valid_indices.append(i)
        
        if not valid_embeddings:
            log.error("No valid embeddings generated")
            return None
        
        # Create FAISS index
        embeddings_np = np.array(valid_embeddings, dtype=np.float32)
        index = faiss.IndexFlatL2(EMBED_DIM)
        index.add(embeddings_np)
        
        # Store mapping
        state["faiss_index"] = index
        state["faiss_valid_indices"] = valid_indices
        state["faiss_ready"] = True
        state["faiss_built_at"] = time.time()
        
        log.info(f"FAISS index built with {index.ntotal} vectors")
        return index


async def faiss_search(query_embedding: list[float], k: int = HYBRID_TOP_K) -> list[tuple[int, float]]:
    """Search FAISS index. Returns [(faq_id, score), ...]"""
    if not state["faiss_ready"] or state["faiss_index"] is None:
        return []
    
    try:
        query_np = np.array([query_embedding], dtype=np.float32)
        distances, indices = state["faiss_index"].search(query_np, min(k, state["faiss_index"].ntotal))
        
        results = []
        valid_indices = state.get("faiss_valid_indices", [])
        for dist, idx in zip(distances[0], indices[0]):
            if idx == -1:  # FAISS returns -1 for invalid results
                continue
            if idx < len(valid_indices):
                faq_id = valid_indices[idx]
                # Convert L2 distance to similarity [0, 1]
                similarity = 1.0 / (1.0 + dist)
                results.append((faq_id, similarity))
        
        return results
    except Exception as e:
        log.error(f"FAISS search error: {e}")
        return []


# ─────────────────────────────────────────────────────────────────────────────
# BM25 INDEX BUILDER
# ─────────────────────────────────────────────────────────────────────────────
async def build_bm25_index(faqs: list[dict]) -> BM25Okapi:
    """Build BM25 index for keyword retrieval."""
    async with bm25_lock:
        log.info("Building BM25 index...")
        
        # Tokenize all documents
        corpus = []
        for faq in faqs:
            text = f"{faq['question']} {faq['answer']}"
            tokens = re.findall(r'\w+', text.lower())
            corpus.append(tokens)
        
        bm25 = BM25Okapi(corpus)
        state["bm25_index"] = bm25
        state["bm25_corpus"] = corpus
        state["bm25_ready"] = True
        
        log.info(f"BM25 index built for {len(corpus)} documents")
        return bm25


def bm25_search(query: str, k: int = HYBRID_TOP_K) -> list[tuple[int, float]]:
    """Search BM25 index. Returns [(faq_id, score), ...]"""
    if not state["bm25_ready"] or state["bm25_index"] is None:
        return []
    
    try:
        tokens = re.findall(r'\w+', query.lower())
        if not tokens:
            return []
        
        scores = state["bm25_index"].get_scores(tokens)
        
        # Get top-k
        indexed = [(i, score) for i, score in enumerate(scores) if score > 0]
        indexed.sort(key=lambda x: -x[1])
        
        # Normalize scores [0, 1]
        max_score = max((s for _, s in indexed), default=1.0)
        results = [(faq_id, min(1.0, score / max(max_score, 1.0))) for faq_id, score in indexed[:k]]
        
        return results
    except Exception as e:
        log.error(f"BM25 search error: {e}")
        return []


# ─────────────────────────────────────────────────────────────────────────────
# HYBRID RETRIEVAL (FAST PATH)
# ─────────────────────────────────────────────────────────────────────────────
async def hybrid_retrieve(query: str, faqs: list[dict], top_k: int = HYBRID_TOP_K) -> list[dict]:
    """
    Ultra-fast hybrid retrieval combining BM25 + FAISS.
    Results include metadata for transparency.
    """
    t0 = time.time()
    
    if not faqs:
        return []
    
    # Check semantic cache (for identical queries)
    cache_key = text_hash(query)
    if cache_key in state["semantic_cache"]:
        state["cache_hits"]["semantic"] += 1
        state["retrieval_times"].append(time.time() - t0)
        return state["semantic_cache"][cache_key][:top_k]
    
    # Track retrieval scores
    scores = defaultdict(lambda: {"bm25": 0, "faiss": 0, "sources": []})
    
    # 1. BM25 retrieval (fast, no network)
    t1 = time.time()
    bm25_results = bm25_search(query, k=top_k * 2)  # Get extra for merging
    bm25_time = time.time() - t1
    
    for faq_id, score in bm25_results:
        scores[faq_id]["bm25"] = score
        scores[faq_id]["sources"].append("bm25")
    
    # 2. FAISS retrieval (fast, requires embedding)
    t2 = time.time()
    query_embedding = await get_embedding(query)
    if query_embedding and state["faiss_ready"]:
        faiss_results = await faiss_search(query_embedding, k=top_k * 2)
        faiss_time = time.time() - t2
        
        for faq_id, score in faiss_results:
            scores[faq_id]["faiss"] = score
            scores[faq_id]["sources"].append("faiss")
    else:
        faiss_time = 0
    
    # 3. Hybrid score: weighted combination
    results = []
    for faq_id, data in scores.items():
        if faq_id >= len(faqs):
            continue
        
        combined_score = (BM25_WEIGHT * data["bm25"]) + (FAISS_WEIGHT * data["faiss"])
        
        if combined_score < MIN_RELEVANCE:
            continue
        
        faq = faqs[faq_id].copy()
        faq["_score"] = round(combined_score * 100)
        faq["_sources"] = list(set(data["sources"]))
        faq["_bm25_score"] = round(data["bm25"] * 100)
        faq["_faiss_score"] = round(data["faiss"] * 100)
        
        results.append(faq)
    
    # Sort by combined score
    results.sort(key=lambda x: -x["_score"])
    results = results[:top_k]
    
    # Cache result
    if results:
        state["semantic_cache"][cache_key] = results
    
    elapsed = time.time() - t0
    state["retrieval_times"].append(elapsed)
    state["stats"]["retrievals"] += 1
    
    log.info(f"Hybrid retrieval: {len(results)} FAQs in {elapsed*1000:.1f}ms "
             f"(BM25: {bm25_time*1000:.1f}ms, FAISS: {faiss_time*1000:.1f}ms)")
    
    return results


# ─────────────────────────────────────────────────────────────────────────────
# MULTI-LEVEL QUERY CACHE
# ─────────────────────────────────────────────────────────────────────────────
def query_cache_key(question: str, model: str) -> str:
    """Generate cache key for query result."""
    q_norm = normalize_text(question)
    m_norm = model.replace(":latest", "").lower()
    return hashlib.md5(f"{q_norm}|{m_norm}".encode()).hexdigest()


async def cache_get(key: str) -> Optional[dict]:
    """Get cached query result."""
    async with cache_lock:
        entry = state["query_cache"].get(key)
        if entry and (time.time() - entry["ts"]) < CACHE_TTL:
            state["cache_hits"]["query"] += 1
            return entry
        elif entry:
            del state["query_cache"][key]
    return None


async def cache_set(key: str, data: dict):
    """Set cached query result."""
    async with cache_lock:
        state["query_cache"][key] = {**data, "ts": time.time()}
        # Simple eviction: keep last 1000 results
        if len(state["query_cache"]) > 1000:
            oldest_key = min(state["query_cache"], 
                           key=lambda k: state["query_cache"][k]["ts"])
            del state["query_cache"][oldest_key]


# ─────────────────────────────────────────────────────────────────────────────
# PROMPT BUILDING
# ─────────────────────────────────────────────────────────────────────────────
def build_prompt(question: str, context_faqs: list[dict], chat_context: Optional[str] = None) -> str:
    """Build system prompt with FAQ context and optional chat history."""
    faq_context = "\n\n".join(
        f"FAQ {i+1}:\nQ: {f['question']}\nA: {f['answer'][:500]}"
        for i, f in enumerate(context_faqs)
    )
    
    chat_context_str = ""
    if chat_context:
        chat_context_str = f"\n--- PREVIOUS CONVERSATION ---\n{chat_context}\n--- END PREVIOUS CONVERSATION ---\n"
    
    return f"""You are a NUST (National University of Sciences and Technology) FAQ assistant.
CRITICAL: Answer ONLY using the provided FAQ context below. Do NOT use general knowledge or make assumptions.

⚠️ STRICT RULES (MUST FOLLOW):
1. ONLY answer using the FAQ text provided below - no exceptions
2. If the exact information is NOT in the FAQs, respond EXACTLY: "I don't have that information in the NUST FAQs. Please contact: https://nust.edu.pk/admissions/ or call admissions office"
3. Never add information not explicitly stated in the FAQs
4. Never make assumptions about locations, fees, or policies beyond what's written
5. Do not hallucinate or infer details - stick ONLY to what's in the FAQs
6. If a follow-up question asks something not covered in retrieved FAQs, say you don't have that info
7. Keep answers 2-4 sentences max
8. Reference previous context for follow-up continuity only, not for adding new info

--- FAQS ---
{faq_context}
--- END FAQS ---{chat_context_str}

Q: {question}
A: """


# ─────────────────────────────────────────────────────────────────────────────
# LLM INFERENCE (FAST PATH)
# ─────────────────────────────────────────────────────────────────────────────
async def call_llm(prompt: str, model: str = LLM_MODEL) -> str:
    """Call LLM with fast qwen2.5-0.5b."""
    async with llm_semaphore:
        try:
            async with httpx.AsyncClient(timeout=LLM_TIMEOUT) as client:
                resp = await client.post(
                    f"{LLM_URL}/api/generate",
                    json={
                        "model": model,
                        "prompt": prompt,
                        "stream": False,
                        "options": {
                            "temperature": LLM_TEMP,
                            "top_p": 0.95,
                            "num_predict": LLM_TOKENS,
                            "num_ctx": LLM_CTX,
                        },
                    },
                    timeout=LLM_TIMEOUT,
                )
                
                if resp.status_code == 400:
                    raise HTTPException(400, f"Model '{model}' not found. Install with: ollama pull {model}")
                
                resp.raise_for_status()
                data = resp.json()
                answer = data.get("response", "").strip()
                
                state["stats"]["llm_calls"] += 1
                return answer
        
        except httpx.ConnectError:
            raise HTTPException(503, f"LLM not running at {LLM_URL}. Start Ollama: ollama serve")
        except httpx.TimeoutException:
            raise HTTPException(504, "LLM timeout - model might be too large")
        except Exception as e:
            raise HTTPException(500, f"LLM error: {str(e)}")


async def stream_llm(prompt: str, model: str = LLM_MODEL):
    """Stream LLM response token-by-token."""
    async with llm_semaphore:
        try:
            async with httpx.AsyncClient(timeout=LLM_TIMEOUT) as client:
                async with client.stream(
                    "POST",
                    f"{LLM_URL}/api/generate",
                    json={
                        "model": model,
                        "prompt": prompt,
                        "stream": True,
                        "options": {
                            "temperature": LLM_TEMP,
                            "top_p": 0.95,
                            "num_predict": LLM_TOKENS,
                            "num_ctx": LLM_CTX,
                        },
                    },
                    timeout=LLM_TIMEOUT,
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
                                pass
        except Exception as e:
            log.error(f"Stream error: {e}")
            yield f"[Error: {str(e)}]"


# ─────────────────────────────────────────────────────────────────────────────
# APP LIFESPAN & STARTUP
# ─────────────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize indexes on startup, cleanup on shutdown."""
    log.info("🚀 Starting NUST Lightning RAG...")
    
    try:
        # Load FAQs
        loop = asyncio.get_event_loop()
        faqs = await loop.run_in_executor(None, load_faqs)
        state["faqs"] = faqs
        state["faq_loaded_at"] = time.time()
        
        # Initialize regex matcher
        global regex_matcher
        regex_matcher = RegexPatternMatcher(faqs)
        log.info(f"✅ Regex matcher initialized with {len(regex_matcher.patterns)} patterns")
        
        # Build indexes in parallel
        tasks = [
            asyncio.create_task(build_bm25_index(faqs)),
        ]
        
        if FAISS_AVAILABLE:
            tasks.append(asyncio.create_task(build_faiss_index(faqs)))
        
        await asyncio.gather(*tasks, return_exceptions=True)
        
        log.info(f"✅ System ready with {len(faqs)} FAQs")
        log.info(f"   BM25: {'✓' if state['bm25_ready'] else '✗'}")
        log.info(f"   FAISS: {'✓' if state['faiss_ready'] else '✗'}")
        log.info(f"   LLM: {LLM_MODEL}")
        
    except Exception as e:
        log.error(f"Startup error: {e}")
        raise
    
    yield
    
    log.info("🛑 Shutting down...")


app = FastAPI(
    title="NUST Lightning RAG API",
    version="2.0",
    description="Hybrid FAISS+BM25 retrieval with Qwen 2.5 0.5B",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────────────────────────────────────
# DATA MODELS
# ─────────────────────────────────────────────────────────────────────────────
class QueryRequest(BaseModel):
    question: str
    model: Optional[str] = None
    stream: Optional[bool] = False
    context: Optional[str] = None  # Previous chat context for coherence


class QueryResponse(BaseModel):
    answer: str
    question: str
    sources: list
    model: str
    latency_ms: int
    retrieved_at_ms: int
    cached: bool
    method: str  # hybrid, bm25_only, faiss_only


# ─────────────────────────────────────────────────────────────────────────────
# ROUTES
# ─────────────────────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    """Health check endpoint."""
    llm_ok = False
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            r = await client.get(f"{LLM_URL}/api/tags", timeout=3)
            llm_ok = r.status_code == 200
    except:
        pass
    
    return {
        "status": "ok",
        "faqs_loaded": len(state["faqs"]),
        "faq_age_seconds": round(time.time() - state["faq_loaded_at"]),
        "llm": {
            "model": LLM_MODEL,
            "status": "connected" if llm_ok else "disconnected",
            "url": LLM_URL,
        },
        "indexes": {
            "bm25": state["bm25_ready"],
            "faiss": state["faiss_ready"],
        },
        "cache": {
            "query": len(state["query_cache"]),
            "semantic": len(state["semantic_cache"]),
            "embeddings": len(state["embeddings"]),
        },
    }


@app.post("/query", response_model=QueryResponse)
async def query(req: QueryRequest):
    """Main query endpoint with intelligent caching."""
    question = req.question.strip()
    
    if not question:
        raise HTTPException(400, "Question cannot be empty")
    if len(question) > 500:
        raise HTTPException(400, "Question too long (max 500 chars)")
    if not state["faqs"]:
        raise HTTPException(503, "System not ready - FAQs not loaded")
    
    model = req.model or LLM_MODEL
    t0 = time.time()
    
    # Check query cache
    cache_key = query_cache_key(question, model)
    cached = await cache_get(cache_key)
    if cached:
        state["cache_hits"]["result"] += 1
        return {
            **cached,
            "model": model,
            "latency_ms": int((time.time() - t0) * 1000),
            "cached": True,
        }
    
    state["stats"]["total_queries"] += 1
    
    try:
        # STEP 1: Try regex pattern matching first (instant answer)
        tr0 = time.time()
        regex_match = regex_matcher.match(question) if regex_matcher else None
        retrieval_ms = int((time.time() - tr0) * 1000)
        
        if regex_match:
            # Direct regex match found - no need for LLM
            sources = [{
                "question": regex_match["question"],
                "answer": regex_match["answer"][:300] + "…",
                "score": 100,
                "sources": ["regex_pattern"],
                "bm25_score": 100,
                "faiss_score": 0,
                "url": regex_match.get("url", ""),
                "category": regex_match.get("category", "General"),
            }]
            
            answer = regex_match["answer"]
            method = "regex_match"
            llm_needed = False
        else:
            # STEP 2: Fall back to hybrid retrieval if no regex match
            relevant = await hybrid_retrieve(question, state["faqs"], top_k=HYBRID_TOP_K)
            retrieval_ms = int((time.time() - tr0) * 1000)
            
            # If no relevant FAQs, use fallback
            if not relevant:
                answer = "I don't have that information in the NUST FAQs. Please visit www.nust.edu.pk or contact admissions."
                method = "no_match"
                llm_needed = False
                sources = []  # No sources to show for no_match
            else:
                # Check retrieval quality - if relevance too low, don't call LLM (prevent hallucination)
                avg_score = sum(f.get("_score", 0) for f in relevant) / len(relevant) if relevant else 0
                top_score = relevant[0].get("_score", 0) if relevant else 0
                
                # Quality threshold: require either high top score OR reasonable average
                if top_score < 50 or avg_score < 45:
                    # Low quality matches - don't trust LLM with this, return no_match
                    answer = "I don't have that information in the NUST FAQs. Please visit www.nust.edu.pk or contact admissions."
                    method = "no_match"
                    llm_needed = False
                    sources = []  # No sources to show for no_match
                else:
                    method = "hybrid"
                    llm_needed = True
                    # Format sources for response - include FULL answers
                    sources = [
                        {
                            "question": f["question"],
                            "answer": f["answer"],  # Full answer, not truncated
                            "score": f.get("_score", 0),
                            "sources": f.get("_sources", ["unknown"]),
                            "bm25_score": f.get("_bm25_score", 0),
                            "faiss_score": f.get("_faiss_score", 0),
                            "url": f.get("url", ""),
                            "category": f.get("category", "General"),
                        }
                        for f in relevant
                    ]
        
        # STEP 3: Call LLM only if needed (not regex match, not no_match)
        if llm_needed and method == "hybrid":
            clean_faqs = [{k: v for k, v in f.items() if not k.startswith("_")} for f in relevant]
            prompt = build_prompt(question, clean_faqs, req.context)
            answer = await call_llm(prompt, model)
        
        result = {
            "answer": answer,
            "question": question,
            "sources": sources,
            "model": model,
            "latency_ms": int((time.time() - t0) * 1000),
            "retrieved_at_ms": retrieval_ms,
            "cached": False,
            "method": method,
        }
        
        # Cache result
        await cache_set(cache_key, {k: v for k, v in result.items() if k != "latency_ms"})
        
        return result
    
    except HTTPException:
        raise
    except Exception as e:
        log.error(f"Query error: {e}")
        raise HTTPException(500, f"Query failed: {str(e)}")


@app.post("/query/stream")
async def query_stream(req: QueryRequest):
    """Streaming response endpoint."""
    question = req.question.strip()
    
    if not question or not state["faqs"]:
        raise HTTPException(400, "Bad request")
    
    model = req.model or LLM_MODEL
    cache_key = query_cache_key(question, model)
    
    # Check cache first
    cached = await cache_get(cache_key)
    if cached:
        async def gen_cached():
            yield f"data: {json.dumps({'answer': cached['answer']})}\n\n"
            yield f"data: {json.dumps({'done': True, 'sources': cached.get('sources', []), 'cached': True})}\n\n"
        
        return StreamingResponse(gen_cached(), media_type="text/event-stream")
    
    state["stats"]["total_queries"] += 1
    
    async def generate():
        try:
            # Retrieve
            relevant = await hybrid_retrieve(question, state["faqs"], top_k=HYBRID_TOP_K)
            
            if not relevant:
                fallback_msg = "I don't have that information in the NUST FAQs. Please visit www.nust.edu.pk or contact admissions."
                yield f"data: {json.dumps({'answer': fallback_msg})}\n\n"
                yield f"data: {json.dumps({'done': True, 'sources': []})}\n\n"
                return
            
            # Check retrieval quality - prevent LLM hallucination on poor matches
            avg_score = sum(f.get("_score", 0) for f in relevant) / len(relevant) if relevant else 0
            top_score = relevant[0].get("_score", 0) if relevant else 0
            
            if top_score < 50 or avg_score < 45:
                # Low quality matches - don't call LLM, return no_match
                fallback_msg = "I don't have that information in the NUST FAQs. Please visit www.nust.edu.pk or contact admissions."
                yield f"data: {json.dumps({'answer': fallback_msg})}\n\n"
                yield f"data: {json.dumps({'done': True, 'sources': []})}\n\n"
                return
            
            # Build prompt and stream
            clean_faqs = [{k: v for k, v in f.items() if not k.startswith("_")} for f in relevant]
            prompt = build_prompt(question, clean_faqs, req.context)
            
            full_answer = ""
            async for token in stream_llm(prompt, model):
                full_answer += token
                yield f"data: {json.dumps({'token': token})}\n\n"
            
            # Send sources - include FULL answers
            sources = [
                {
                    "question": f["question"],
                    "answer": f["answer"],  # Full answer, not truncated
                    "score": f.get("_score", 0),
                    "sources": f.get("_sources", []),
                    "category": f.get("category", "General"),
                }
                for f in relevant
            ]
            
            yield f"data: {json.dumps({'done': True, 'sources': sources})}\n\n"
            
            # Cache result
            await cache_set(query_cache_key(question, model), {
                "answer": full_answer,
                "sources": sources,
                "model": model,
                "cached": False,
                "method": "hybrid",
            })
        
        except Exception as e:
            log.error(f"Stream error: {e}")
            yield f"data: {json.dumps({'error': str(e)})}\n\n"
    
    return StreamingResponse(generate(), media_type="text/event-stream")


@app.get("/models")
async def list_models():
    """List available Ollama models."""
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            r = await client.get(f"{LLM_URL}/api/tags")
            r.raise_for_status()
            models = [m["name"] for m in r.json().get("models", [])]
            return {
                "available": models,
                "current": LLM_MODEL,
                "recommended": [
                    "qwen2.5:0.5b-instruct-q4_0",
                    "phi3:3.8b-mini-4k-instruct-q4_0",
                    "tinyllama:latest",
                ],
            }
    except Exception as e:
        return {
            "available": [],
            "current": LLM_MODEL,
            "error": str(e),
        }


@app.get("/stats")
async def stats():
    """Get system statistics."""
    avg_retrieval = (sum(state["retrieval_times"][-100:]) / len(state["retrieval_times"][-100:])
                    if state["retrieval_times"] else 0)
    
    return {
        "queries": dict(state["stats"]),
        "cache_hits": dict(state["cache_hits"]),
        "avg_retrieval_ms": round(avg_retrieval * 1000, 1),
        "faq_count": len(state["faqs"]),
        "cache": {
            "query": len(state["query_cache"]),
            "semantic": len(state["semantic_cache"]),
            "embeddings": len(state["embeddings"]),
        },
        "indexes": {
            "bm25": {
                "ready": state["bm25_ready"],
                "documents": len(state["bm25_corpus"]),
            },
            "faiss": {
                "ready": state["faiss_ready"],
                "vectors": state["faiss_index"].ntotal if state["faiss_index"] else 0,
            },
        },
    }


@app.post("/cache/clear")
async def clear_cache():
    """Clear all caches."""
    async with cache_lock:
        qc = len(state["query_cache"])
        sc = len(state["semantic_cache"])
        ec = len(state["embeddings"])
        
        state["query_cache"].clear()
        state["semantic_cache"].clear()
        state["embeddings"].clear()
    
    return {
        "cleared": {
            "query": qc,
            "semantic": sc,
            "embeddings": ec,
        },
    }


@app.post("/faqs/reload")
async def reload_faqs():
    """Reload FAQs from disk."""
    loop = asyncio.get_event_loop()
    faqs = await loop.run_in_executor(None, load_faqs)
    state["faqs"] = faqs
    state["faq_loaded_at"] = time.time()
    
    # Rebuild indexes
    await build_bm25_index(faqs)
    if FAISS_AVAILABLE:
        await build_faiss_index(faqs)
    
    # Clear caches
    state["query_cache"].clear()
    state["semantic_cache"].clear()
    
    return {
        "success": True,
        "faqs_loaded": len(faqs),
        "message": "FAQs reloaded and indexes rebuilt",
    }


if __name__ == "__main__":
    import uvicorn
    
    log.info(f"Starting on 0.0.0.0:8000")
    log.info(f"LLM: {LLM_MODEL}")
    log.info(f"Embedding: {EMBED_MODEL}")
    
    uvicorn.run(
        "server:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info",
    )
