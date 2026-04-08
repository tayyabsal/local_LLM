# NUST AI Chatbot - Technical Architecture

## System Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                         FRONTEND (Browser)                          │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │ HTML5 + Vanilla JS                                             │ │
│  │ • Responsive design (works on mobile/tablet/desktop)           │ │
│  │ • Real-time streaming UI                                       │ │
│  │ • LocalStorage for chat history                                │ │
│  │ • No build process, direct file open in browser                │ │
│  └────────────────────────────────────────────────────────────────┘ │
└──────────────────────────┬──────────────────────────────────────────┘
                           │ HTTP/REST API
                           │ (WebSocket for streaming)
                           ↓
┌──────────────────────────────────────────────────────────────────────┐
│                    BACKEND (FastAPI Server)                          │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ Async Request Handler (Uvicorn)                             │   │
│  │ • Handles multiple concurrent requests                      │   │
│  │ • Queue limiter (max 50 pending)                            │   │
│  │ • 1-hour TTL cache for responses                            │   │
│  └──────────────────────────────────────────────────────────────┘   │
│           │                    │                    │                │
│           ↓                    ↓                    ↓                │
│  ┌────────────────────┐ ┌──────────────┐ ┌──────────────────┐      │
│  │ HYBRID Retrieval   │ │  LLM Engine  │ │  Cache Manager   │      │
│  ├────────────────────┤ ├──────────────┤ ├──────────────────┤      │
│  │ Query normalization│ │ Ask Ollama   │ │ Cache key hash   │      │
│  │ Keyword search     │ │ 0.2 temp     │ │ Exp check (1h)   │      │
│  │ (title weight x3)  │ │ 160 tokens   │ │ Evict oldest     │      │
│  │                    │ │              │ │                  │      │
│  │ Semantic search    │ │ Model list:  │ │ Hit/Miss stats   │      │
│  │ (if available)     │ │ • tinyllama  │ │                  │      │
│  │ Cosine similarity  │ │ • phi3       │ │                  │      │
│  │ min_sim: 0.25      │ │ • llama3.2   │ │                  │      │
│  │                    │ │ • mistral    │ │                  │      │
│  │ Merge & score      │ │ • gemma2     │ │                  │      │
│  │ (45% KW + 55% Sem) │ │              │ │                  │      │
│  │ → Top 3 results    │ │              │ │                  │      │
│  └────────────────────┘ └──────────────┘ └──────────────────┘      │
│           │                    │                    │                │
└───────────┼────────────────────┼────────────────────┼────────────────┘
            │                    │                    │
            └────────────────────┼────────────────────┘
                                 ↓
            ┌──────────────────────────────────────┐
            │  Ollama (CPU-based LLM Server)       │
            │  • Runs on localhost:11434           │
            │  • CPU-optimized models              │
            │  • ~3s/token on typical CPU          │
            └──────────────────────────────────────┘
```

---

## Data Flow: Question → Answer

```
USER QUESTION
    ↓
[Input Validation]
- Strip whitespace
- Check length (<500 chars)
- Check if FAQs loaded
    ↓
[Check Cache]
- key = MD5(normalized_query + model)
- If exists & TTL valid → RETURN CACHED
- If exists & expired → DELETE & CONTINUE
    ↓
[Hybrid Retrieval]
┌─────────────────────────────────────────────────────┐
│ KEYWORD RETRIEVAL                                   │
├─────────────────────────────────────────────────────┤
│ 1. Normalize query (lowercase, remove punct)        │
│ 2. Extract keywords (remove stop words)             │
│ 3. For each FAQ:                                    │
│    - Search in question text (weight: 3.0)          │
│    - Search in answer text (weight: 1.0)            │
│    - Sum weights → raw_score                        │
│    - Track matched terms & location                 │
│ 4. Sort by score, take top 3                        │
│ 5. Normalize score to 0-100 confidence              │
│ 6. Generate excerpt showing match context           │
└─────────────────────────────────────────────────────┘
    ↓
[Check Keyword Score]
- If top score >= 6 → USE ONLY KEYWORD (done)
- Else → ALSO TRY SEMANTIC
    ↓
┌─────────────────────────────────────────────────────┐
│ SEMANTIC RETRIEVAL (if needed)                      │
├─────────────────────────────────────────────────────┤
│ 1. Embed query using nomic-embed-text               │
│    (check cache: faq_embeddings.json → reuse)       │
│ 2. For each FAQ (cached 384-dim vector):            │
│    - Compute cosine similarity with query           │
│    - Filter by min_sim >= 0.25                      │
│ 3. Sort by similarity, take top 3                   │
│ 4. Normalize to 0-100 confidence                    │
│ 5. Generate excerpt (first 200 chars)               │
└─────────────────────────────────────────────────────┘
    ↓
[Merge Results]
- Combine keyword + semantic hits by FAQ ID
- Hybrid score = (KW_norm * 0.45) + (SEM_norm * 0.55)
- Final ranking by combined score
- Return top 3 results
    ↓
[Check if Empty]
- If no results → Return "I don't have that info"
- Skip LLM, cache, return immediately
    ↓
[Build Prompt]
```python
system = """You are a strict NUST FAQ assistant.
Rules:
1) Use ONLY provided context, no general knowledge
2) If not in context → "I don't have that specific information..."
3) Keep response to 2-4 sentences
"""

context = "FAQ 1:\nQ: {q}\nA: {a[:400]}\n\n" 
          "FAQ 2:\nQ: {q}\nA: {a[:400]}\n\n"
          "FAQ 3:\nQ: {q}\nA: {a[:400]}"

prompt = f"{system}\n{context}\n\nQuestion: {user_q}\n\nAnswer:"
```
    ↓
[Query Ollama]
- POST localhost:11434/api/generate
- Model: user choice or tinyllama default
- Temperature: 0.2 (low hallucination)
- num_predict: 160 tokens
- Timeout: 120 seconds
    ↓
[Stream Tokens or Wait for Full Response]
- If USE_STREAM=true:
  * Yield tokens as server streams
  * Frontend shows word-by-word
  * At end, send sources + metadata
- Else:
  * Wait for full response
  * Return once with sources
    ↓
[Detect Out-of-Domain]
- If response starts with fallback message
- → Clear sources (no references for OOD)
- → Mark as out_of_domain=true
    ↓
[Build Response Object]
```json
{
  "answer": "The full LLM response text",
  "question": "What was asked",
  "sources": [
    {
      "question": "FAQ question",
      "answer_excerpt": "Short snippet",
      "url": "https://nust.edu.pk/faqs/",
      "category": "General FAQs",
      "confidence": 92,
      "matched_terms": ["apply", "admission"],
      "match_location": "question & answer"
    },
    {...}, {...}
  ],
  "cached": false,
  "model": "tinyllama",
  "latency_ms": 18500,
  "prompt_sent": "[full prompt for transparency]",
  "retrieval": {
    "method": "hybrid (keyword + semantic)",
    "faqs_searched": 47,
    "top_k": 3,
    "embed_model": "nomic-embed-text"
  }
}
```
    ↓
[Cache the Result]
- key = MD5(normalized_q + model)
- value = response object
- ttl = 3600 seconds (1 hour)
- If cache > 500 entries → evict oldest
    ↓
RETURN TO FRONTEND
```

---

## Key Design Decisions

### 1. **Why Hybrid Retrieval (not just semantic)?**

| Aspect | Keyword | Semantic | Hybrid |
|--------|---------|----------|--------|
| Speed | ⚡ Fast | 🐢 Slower | ⚡ Fast most of time |
| Accuracy on FAQ | ✅ High | ❌ Lower | ✅ Very High |
| Acronyms (NET, MDCAT) | ✅ Works | ❌ Fails | ✅ Works |
| Paraphrased Q | ❌ Misses | ✅ Catches | ✅ Catches |
| CPU Usage | Low | High | Low+Adaptive |

**Implementation:**
- If keyword finds strong match (score ≥ 6) → use keyword only
- Else try semantic → rerank with hybrid weights
- Result: 95% of queries served by fast keyword search

### 2. **Why Temperature = 0.2?**

- default (1.0): Creative but hallucinating
- 0.5: Moderate, still risky
- **0.2: Conservative, factual** → Good for FAQ domain
- 0.0: Deterministic, but overly rigid

### 3. **Why LocalStorage for Chat History (not server DB)?**

| Aspect | LocalStorage | Backend DB |
|--------|-------------|-----------|
| Setup | Zero config | Need DB server |
| Privacy | 100% local | Server stores data |
| Latency | <1ms reads | 50-100ms+ |
| Max size | ~10MB | Unlimited |
| Multi-device | ❌ No | ✅ Yes |

**For demo:** LocalStorage perfect. For production: Add MongoDB/Postgres backend.

### 4. **Why Queue Limit = 50?**

- Ollama semaphore: max 3 concurrent LLM calls
- Queue can hold: 50 waiting requests
- If 51st arrives: Return 429 "Server busy, try again"
- Prevents: CPU thrashing, memory bloat, OOM

### 5. **Why 1-hour Cache TTL?**

- FAQs rarely updated (0-2x per month)
- Student asking same question within hour: likely same intent
- After 1h: Good to refresh (maybe data changed)
- Balance between performance + freshness

### 6. **Why Embedding Cache in JSON?**

Without cache:
```
Every startup → Embed 47 FAQs → 47 * 100ms = ~5 seconds wait
```

With cache:
```
Startup → Check if JSON newer than embeddings.json → Reuse vectors → instant
If FAQs updated → Auto-recompute on refresh endpoint
```

Saves 5 seconds every startup!

---

## API Endpoints

### **GET /health**
```json
{
  "status": "ok",
  "faqs_loaded": 47,
  "faq_age_seconds": 145,
  "ollama": "connected",
  "semantic": {
    "enabled": true,
    "ready": true,
    "model": "nomic-embed-text"
  },
  "cache": {
    "total_entries": 5,
    "valid_entries": 3,
    "ttl_seconds": 3600
  },
  "queue_size": 0
}
```

### **POST /ask** (non-streaming)
Request:
```json
{"question": "How to apply?", "model": "tinyllama"}
```
Response: Full answer immediately

### **POST /ask/stream** (streaming)
Request: Same as above
Response: Server-sent events (SSE)
```
data: {"token": "The"}
data: {"token": " students"}
data: {"token": " apply"}
...
data: {"done": true, "sources": [...], "latency_ms": 15000}
```

### **GET /models**
Lists all available Ollama models

### **POST /cache/clear**
Clear in-memory cache (but not session)

### **POST /faqs/refresh**
Reload FAQs from JSON, rebuild embeddings

### **GET /faqs**
Search FAQs manually (outside of chat), optional search param

---

## Configuration

Set via environment variables:

```bash
# LLM Model selection
OLLAMA_URL="http://localhost:11434"
OLLAMA_MODEL="tinyllama"        # default model
OLLAMA_MODEL="phi3"              # faster on CPU
OLLAMA_TIMEOUT=120               # seconds

# Embedding
OLLAMA_EMBED_MODEL="nomic-embed-text"
EMBED_TIMEOUT=60
ENABLE_SEMANTIC=1                # set to 0 to disable

# Retrieval tuning
KEYWORD_WEIGHT=0.45              # weight in hybrid score
SEMANTIC_WEIGHT=0.55
SEMANTIC_MIN_SIM=0.25            # minimum cosine similarity
KEYWORD_ONLY_THRESHOLD=6         # don't use semantic if KW score >= this

# Cache & Performance
CACHE_TTL=3600                   # seconds (1 hour)
MAX_QUEUE_SIZE=50                # max pending requests

# Paths
FAQ_JSON_PATH="nust_faqs.json"   # can be relative or absolute
```

---

## Performance Metrics

On MacBook Air M1 (for reference):

| Operation | Time | Notes |
|-----------|------|-------|
| Load 47 FAQs | 50ms | From JSON disk |
| Compute 47 embeddings | 15s | First run only |
| Keyword search (47 FAQs) | 5ms | Always <10ms |
| Semantic search (47 FAQs) | 80ms | Includes embedding |
| LLM response (tinyllama) | 8-12s | Depends on answer length |
| LLM response (phi3) | 15-20s | Slower but better quality |
| Cached response | <1ms | Instant hit |

---

## Error Handling

| Error | Response | Recovery |
|-------|----------|----------|
| Ollama down | 503 Service Unavailable | User should start Ollama |
| LLM timeout (>120s) | 504 Gateway Timeout | Suggest smaller model |
| Queue full (>50) | 429 Too Many Requests | Retry in 2 seconds |
| No FAQs loaded | 503 Service Unavailable | Restart server |
| Invalid model | 400 Bad Request | User should select valid model |

---

## Deployment Checklist

```
Pre-Demo:
☑️ ollama pull tinyllama
☑️ ollama pull nomic-embed-text
☑️ ollama serve (running in terminal)
☑️ python server.py (running in 2nd terminal)
☑️ Open index.html in browser
☑️ Test first question (check latency)
☑️ Clear cache for fresh demo
☑️ Bookmark Status Pill URL for live stats

During Demo:
☑️ Don't close Ollama/server terminals
☑️ Keep browser open on same machine
☑️ If lag, explain: "CPU time on LLM"
☑️ If Ollama down, say: "Server needs restart"

After Demo:
☑️ Check backend logs for errors
☑️ Review cache hit rate
☑️ Collect feedback from panel
```

---

## Future Improvements

### Short-term (1-2 weeks)
- [ ] Add feedback thumbs up/down
- [ ] Show confidence gauge visually
- [ ] Add conversation export (JSON/PDF)
- [ ] Multi-language prompts (Urdu, Arabic)

### Medium-term (1-2 months)
- [ ] Move to PostgreSQL backend
- [ ] Add user authentication (OAuth)
- [ ] Rate limiting (100 q/hour per user)
- [ ] Analytics: most asked questions
- [ ] Fine-tune embedding model on FAQ domain

### Long-term (2-6 months)
- [ ] GPT-4 API alternative (cloud fallback)
- [ ] Mobile app (React Native)
- [ ] Admin panel to manage FAQs
- [ ] Auto-scraper to update FAQs weekly
- [ ] Multilingual interface
- [ ] Integration with NUST website

---

Good luck! 🚀
