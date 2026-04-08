# ⚡ NUST Lightning-Fast Hybrid RAG System

**Ultra-fast FAQ retrieval powered by:**
- **FAISS** (Facebook AI Similarity Search) - Dense vector search
- **BM25** - Sparse keyword-based ranking
- **Qwen 2.5 0.5B** (Quantized) - Lightning-fast LLM inference
- **Multi-level intelligent caching** - 3 cache layers

---

## 🚀 Quick Start

### 1. Install Dependencies
```bash
cd backend
pip install -r requirements.txt
```

### 2. Download Ollama & Models
```bash
# Download Ollama from https://ollama.ai
ollama pull qwen2.5:0.5b-instruct-q4_0
ollama pull nomic-embed-text

# Start Ollama server
ollama serve
```

### 3. Start Backend (in another terminal)
```bash
cd backend
python server.py
```

The server will:
- Load FAQs from `nust_faqs.json`
- Build FAISS index (~30s for 1000 FAQs)
- Build BM25 corpus (instant)
- Start FastAPI on `http://localhost:8000`

### 4. Open Frontend
```
Open index.html in your browser
or simply: open file:///path/to/index.html
```

---

## ⚙️ System Architecture

### Backend (server.py)
```
Query Input
    ↓
Multi-Level Cache Check
    ├─ Query Cache (1hr TTL)
    ├─ Semantic Cache (identical queries)
    └─ Embedding Cache (per-text embeddings)
    ↓
Hybrid Retrieval
    ├─ BM25 Sparse Search (instant, local)
    └─ FAISS Dense Search (fast, after embedding)
    ↓
Score Combination
    (0.4 × BM25 + 0.6 × FAISS)
    ↓
LLM Prompt Building
    ├─ Context from top-3 FAQs
    └─ Qwen 2.5 0.5B inference
    ↓
Response + Sources + Metadata
```

### Frontend (index.html)
```
Clean, modern dark UI with:
- Real-time status indicators
- Model selector (swap LLMs)
- Per-message latency tracking
- Source citation with scores
- Cache hit indicators
```

---

## 🎯 Performance Features

### Speed Optimizations
1. **Quantized LLM** (0.5B params) - 10-50ms per query
2. **Batch Embedding** - Process multiple texts in parallel
3. **Hybrid Retrieval** - BM25 instant, FAISS <50ms
4. **Three-Layer Caching**:
   - Query Cache: &lt;5ms for repeated questions
   - Semantic Cache: Identical queries return instantly
   - Embedding Cache: Avoid re-embedding same texts

### Memory Efficient
- FAISS CPU-only (no GPU needed)
- BM25 sparse (minimal memory)
- Async operations (concurrent queries)

---

## 🔧 Configuration

Edit environment variables to customize:

```bash
# LLM Settings
export LLM_MODEL="qwen2.5:0.5b-instruct-q4_0"
export LLM_TEMP=0.2  # Lower = more deterministic
export LLM_TOKENS=200  # Max output length
export LLM_CTX=1024  # Context window

# Retrieval Settings  
export HYBRID_TOP_K=3  # Top-K results to use
export BM25_WEIGHT=0.4  # Weight for keyword matching
export FAISS_WEIGHT=0.6  # Weight for semantic matching
export MIN_RELEVANCE=0.3  # Minimum relevance threshold

# Cache Settings
export CACHE_TTL=3600  # Cache duration (seconds)

# Embedding Settings
export EMBED_MODEL="nomic-embed-text"
export BATCH_EMBED_SIZE=16  # Batch size for parallel embedding
```

---

## 📊 API Endpoints

### Query (Non-Streaming)
```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What are NUST admission requirements?",
    "model": "qwen2.5:0.5b-instruct-q4_0",
    "stream": false
  }'
```

**Response:**
```json
{
  "answer": "NUST admission requires...",
  "sources": [
    {
      "question": "What are admission requirements?",
      "score": 95,
      "bm25_score": 88,
      "faiss_score": 92,
      "category": "Admissions"
    }
  ],
  "latency_ms": 245,
  "retrieved_at_ms": 32,
  "cached": false,
  "method": "hybrid"
}
```

### Stream Query
```bash
curl -X POST http://localhost:8000/query/stream \
  -H "Content-Type: application/json" \
  -d '{"question": "...", "stream": true}'
```

### Health Check
```bash
curl http://localhost:8000/health
```

### Statistics
```bash
curl http://localhost:8000/stats
```

### Clear Cache
```bash
curl -X POST http://localhost:8000/cache/clear
```

---

## 🎓 How Hybrid Retrieval Works

### Step 1: BM25 Sparse Matching (Instant)
- Tokenize query: "admission requirements"
- Score against FAQ terms
- Returns: Top keyword matches with TF-IDF scores

### Step 2: FAISS Dense Matching (Fast)
- Convert query to embedding: `[768 floats]`
- L2 distance search in FAISS index
- Returns: Top semantically similar FAQs

### Step 3: Hybrid Score Combination
```
score = (0.4 × BM25_score) + (0.6 × FAISS_score)
```
- BM25: Handles exact keyword matching
- FAISS: Handles semantic similarity (paraphrases)

### Example
```
Query: "How do I apply?"
↓
BM25: Matches "apply" → Score: 0.85
FAISS: Matches similar docs → Score: 0.78
↓
Combined: 0.4×0.85 + 0.6×0.78 = 0.81
```

---

## 🚨 Troubleshooting

### "LLM not running"
```bash
# Start Ollama server
ollama serve
```

### "Model not found"
```bash
# Pull the model
ollama pull qwen2.5:0.5b-instruct-q4_0
```

### "FAQs not found"
- Place `nust_faqs.json` in project root or `backend/`
- Or set: `export FAQ_JSON_PATH="/path/to/nust_faqs.json"`

### "FAISS not available"
```bash
# Install FAISS
pip install faiss-cpu
```

### Slow responses
1. Check: `http://localhost:8000/health` - verify indexes built
2. Warm up: First query is slowest (index loading)
3. Check cache: `http://localhost:8000/stats` - verify cache hits

---

## 📈 Benchmarks (Approximate)

**On typical CPU (8 cores, 16GB RAM):**

| Operation | Time |
|-----------|------|
| BM25 Search | 5-10ms |
| Embed Query | 20-40ms |
| FAISS Search | 10-20ms |
| Hybrid Retrieve | 40-60ms |
| LLM Inference | 150-300ms |
| **Total (First Query)** | **250-400ms** |
| **Total (Cached)** | **<5ms** |

---

## 📝 Files

- **backend/server.py** - FastAPI backend with FAISS+BM25+Qwen
- **backend/requirements.txt** - Python dependencies
- **index.html** - Modern dark-mode frontend
- **nust_faqs.json** - FAQ database (load from backend/)

---

## 🔐 Security Notes

- CORS enabled for testing (restrict in production)
- Input validation on question length (500 chars max)
- Rate limiting via semaphore (3 concurrent LLM calls)
- Cache auto-eviction after 1000 entries

---

## 💡 Tips

1. **First query is slowest** - Index must load. Subsequent are instant.
2. **Use streaming** for progressive disclosure of long answers
3. **Adjust weights** if semantic/keyword balance needs tuning
4. **Monitor stats** endpoint to see cache hit rates
5. **Batch queries** during off-peak to build cache

---

**Happy querying! ⚡**
