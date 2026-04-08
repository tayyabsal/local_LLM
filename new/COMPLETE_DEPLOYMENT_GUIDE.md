# 🎓 NUST FAQ Chatbot - Complete Setup & Deployment Guide

A production-grade local FAQ chatbot using semantic search and Ollama.

## System Architecture

```
┌─────────────────────────────────────────────────┐
│ USER INPUT (CLI Chat Loop)                      │
└────────────────────┬────────────────────────────┘
                     ↓
┌─────────────────────────────────────────────────┐
│ EMBEDDING LAYER (sentence-transformers)         │
│ - Convert query to 384-dim vector               │
│ - Model: all-MiniLM-L6-v2                       │
└────────────────────┬────────────────────────────┘
                     ↓
┌─────────────────────────────────────────────────┐
│ VECTOR DATABASE (ChromaDB)                      │
│ - Store 74 FAQ embeddings (persistent)          │
│ - Cosine similarity search                      │
│ - Threshold: 0.5 (configurable)                 │
└────────────────────┬────────────────────────────┘
                     ↓
              ┌──────┴──────┐
              ↓             ↓
        ┌─────────┐  ┌─────────────┐
        │ CACHE   │  │ SEMANTIC    │
        │ (1h TTL)│  │ SEARCH OK?  │
        │ HIT?    │  └──────┬──────┘
        └────┬────┘         │
             │              ├─ YES → PASS TO OLLAMA
             │              │
             └──────────────┴─ NO → REJECT QUERY
                     ↓
        ┌────────────────────────┐
        │ OLLAMA LLM             │
        │ - Model: mistral/llama3│
        │ - Rephrase answer      │
        │ - System prompt guard  │
        └────────┬───────────────┘
                 ↓
        ┌────────────────────────┐
        │ CACHE RESPONSE         │
        │ - Store for 1 hour     │
        │ - Track accuracy       │
        └────────┬───────────────┘
                 ↓
        ┌────────────────────────┐
        │ DISPLAY TO USER        │
        │ Ground + Rephrased     │
        └────────────────────────┘
```

---

## Installation

### Prerequisites

- Python 3.10+ (using anaconda3)
- Ollama running locally (`ollama serve`)
- 4GB+ RAM available

### Step 1: Clone/Extract Project

```bash
cd c:\Users\tayya\Downloads\NUST_LOCAL_CHATBOT
```

### Step 2: Create Virtual Environment (Optional but recommended)

```bash
# Using conda
conda create -n nust-faq python=3.10
conda activate nust-faq
```

### Step 3: Install Dependencies

```bash
# Option A: From requirements.txt
pip install -r requirements.txt

# Option B: Manual install
pip install sentence-transformers==2.2.2
pip install chromadb==0.3.21
pip install ollama==0.0.11
pip install python-dotenv==1.0.0
```

### Step 4: Verify Setup

```bash
python verify_setup.py
```

Expected output:
```
✅ nust_faqs.json: 74 FAQs
✅ sentence_transformers
✅ chromadb
✅ ollama
✅ Index files ready
```

### Step 5: Install Ollama

Download from https://ollama.ai and run:

```bash
# Terminal 1:
ollama serve

# Terminal 2 (ensure model is available):
ollama pull mistral
# or
ollama pull llama3
```

---

## Usage Guide

### One-Time Setup: Index FAQs

```bash
python index.py
```

**What it does:**
1. Loads 74 FAQs from nust_faqs.json
2. Embeds questions using sentence-transformers (384-dim vectors)
3. Stores in persistent ChromaDB collection
4. Creates metadata for incremental updates
5. Saves indexing timestamp

**Output:**
```
================================================================================
NUST FAQ INDEXING
================================================================================

📂 Loading FAQs from nust_faqs.json...
✅ Loaded 74 FAQs

🤖 Loading embedding model: all-MiniLM-L6-v2...
✅ Model loaded successfully

🔢 Embedding 74 questions...
✅ Embeddings created: shape (74, 384)

💾 Connecting to ChromaDB...
✅ Collection created: nust_faqs

📝 Adding embeddings to collection...
✅ Added 74 FAQs to collection

💾 Persisting ChromaDB...
✅ Data persisted to ./chroma_db

================================================================================
✅ SUCCESS: Indexed 74 FAQs successfully!
================================================================================
```

**Time:** ~15-30 seconds (first time loads model)
**Result:** Creates `./chroma_db/` directory with persistent DB

---

### Interactive Chat: Start Chatbot

```bash
python chat.py
```

**What it does:**
1. Loads embedding model (cached after first run)
2. Connects to ChromaDB collection
3. Tests Ollama connection
4. Starts interactive chat loop

**Output:**
```
================================================================================
🎓 NUST FAQ CHATBOT
================================================================================
Ask me anything about NUST admissions, programs, fees, etc.
Type 'exit' to quit | 'cache' to view cached responses | 'stats' for stats
================================================================================

🤖 Loading embedding model: all-MiniLM-L6-v2...
✅ Embedding model loaded

💾 Connecting to ChromaDB...
✅ Connected to collection: nust_faqs (74 FAQs)

🧠 Testing Ollama connection (model: mistral)...
✅ Ollama is ready

You:
```

---

## Chat Interaction

### Example Query

```
You: How to apply for UG admission?

🤔 Searching NUST FAQs...

📋 Ground Truth Answer: 
To apply for UG admission at NUST, you need to have passed...

✨ Assistant Rephrased:

To pursue an undergraduate program at NUST, you'll need to meet the following requirements:
- Have completed your secondary education
- Score well on the NET examination
- Submit your application by the deadline

📊 Relevance: 87%
🔄 From Cache: No
📁 Category: UG Admissions
🎯 Original Question: What is the eligibility criteria for admission in different programmes?

---

You:
```

### Special Commands

| Input | Action |
|-------|--------|
| `exit` | Quit chatbot |
| `cache` | Show cache statistics |
| `stats` | Show ground truth accuracy |
| *Any text* | Ask a question |

### Expected Query Types

✅ "How to apply for UG admission?"
✅ "What are NET fees?"
✅ "Can I apply with FSC background?"
✅ "Tell me about MBBS eligibility"
✅ "What is the scholarship process?"
✅ "Do international students need visas?"
✅ "How to pay admission fee?"
✅ "What documents do I need?"

### Poor Matches

When a query doesn't match well:

```
You: Random garbage query

🤔 Searching NUST FAQs...

❌ I don't have information about that in the NUST FAQs.

   Similarity score was too low (0.78)
   Try rephrasing your question or provide more details.
```

---

## Configuration

### index.py Settings

```python
DEBUG = False                          # Verbose output
FAQ_JSON_PATH = "nust_faqs.json"      # Input file
CHROMADB_PATH = "./chroma_db"        # DB location
EMBEDDING_MODEL = "all-MiniLM-L6-v2" # Embedding model
COLLECTION_NAME = "nust_faqs"        # Collection name
```

### chat.py Settings

```python
DEBUG = False                          # Verbose output
CHROMADB_PATH = "./chroma_db"        # DB location  
EMBEDDING_MODEL = "all-MiniLM-L6-v2" # Embedding model
OLLAMA_MODEL = "mistral"              # LLM: "mistral" or "llama3"
SIMILARITY_THRESHOLD = 0.5            # Match threshold (lower = more lenient)
CACHE_TTL = 3600                      # Cache expiry in seconds
```

### Change LLM Model

```python
# In chat.py, change:
OLLAMA_MODEL = "llama3"     # For better quality (slower)
OLLAMA_MODEL = "neural-chat"  # For conversation-optimized
```

### Change Embedding Model

```python
# In index.py and chat.py, change:
EMBEDDING_MODEL = "all-mpnet-base-v2"     # Better but slower (768-dim)
EMBEDDING_MODEL = "paraphrase-MiniLM-L6-v2"  # Paraphrase-specific
```

### Adjust Similarity Threshold

```python
# In chat.py, change:
SIMILARITY_THRESHOLD = 0.4  # More lenient (more matches)
SIMILARITY_THRESHOLD = 0.6  # Stricter (fewer matches)
```

---

##  Performance Metrics

| Operation | Time | Notes |
|-----------|------|-------|
| Indexing (one-time) | 15-30s | Loads model once |
| First query | 2-5s | Loads model if not cached |
| Subsequent queries | 2-10s | Ollama rephrasing |
| **Cached query** | 100-200ms | Instant (from cache) |
| Vector search | ~50ms | Very fast |
| Embedding query | ~200ms | Model inference |
| Ollama streaming | ~1-5s | Stream as you go |

---

## File Structure

```
NUST_LOCAL_CHATBOT/
│
├── nust_faqs.json                    ← Your FAQ data (74 items)
├── index.py                          ← Indexing script
├── chat.py                           ← Chat interface
├── verify_setup.py                   ← Setup verification
├── requirements.txt                  ← Python dependencies
├── CHATBOT_SETUP_GUIDE.md            ← Extended guide
├── QUICKSTART.md                     ← Quick reference
│
├── chroma_db/                        ← Vector DB (auto-created)
│   ├── chroma.db
│   └── chroma_docs/
│
├── chat_cache.json                   ← Response cache (auto-created)
├── ground_truth.json                 ← Accuracy tracking (auto-created)
└── .index_metadata.json              ← Indexing metadata (auto-created)
```

---

## Troubleshooting

### "sentence-transformers not installed"

```bash
pip install sentence-transformers==2.2.2 --no-cache-dir
```

### "chromadb not installed"

```bash
pip install chromadb==0.3.21 --no-cache-dir
```

### "Ollama not responding"

```bash
# Terminal 1: Start Ollama server
ollama serve

# Terminal 2: Ensure model is available
ollama pull mistral
```

### "ChromaDB collection not found"

```bash
# Delete and re-index
rm -rf chroma_db
python index.py
python chat.py
```

### "Similarity score too low"

**Issue:** Queries return "I don't have information..."
**Solution:** 
```python
# Lower threshold in chat.py (line ~20):
SIMILARITY_THRESHOLD = 0.4  # Was 0.5
```

### "First query very slow (30+ seconds)"

**Reason:** Embedding model loads on first query (~100MB)
**Expected:** Subsequent queries are much faster
**Cache:** Responses cached for 1 hour

### "Ollama takes too long"

**Reason:** Model inference is slow on CPU
**Solution:** Use smaller model in chat.py:
```python
OLLAMA_MODEL = "neural-chat"  # Smaller/faster
```

---

## Advanced Usage

### Debug Mode

Enable verbose output:

```python
# In index.py or chat.py:
DEBUG = True  # Was False
```

Output includes:
- Similarity distances
- Confidence scores
- Cache hits/misses
- Model operations

### Custom System Prompt

Edit the exact Ollama prompt in chat.py (lines ~95-97):

```python
SYSTEM_PROMPT = """You are a helpful NUST university assistant..."""
```

### Batch Indexing

For larger FAQ sets, modify index.py:

```python
# Add batch processing in the add() call (line ~180)
batch_size = 10
for i in range(0, len(faqs), batch_size):
    collection.add(...)
```

### Custom Similarity Metric

ChromaDB supports different metrics:

```python
# In index.py, line ~85:
metadata={"hnsw:space": "cosine"}     # Current
metadata={"hnsw:space": "l2"}         # Euclidean
metadata={"hnsw:space": "ip"}         # Inner product
```

---

## Production Checklist

- ✅ FAQ data validated (74 items)
- ✅ Dependencies installed
- ✅ ChromaDB indexed
- ✅ Ollama running
- ✅ Cache mechanism tested
- ✅ Ground truth tracking ready
- ✅ Debug mode disabled
- ✅ Thresholds tuned

---

## Next Steps

1. **Setup:** Run `python index.py` (one-time)
2. **Start:** Run `python chat.py`
3. **Test:** Ask sample questions
4. **Monitor:** Check cache and stats
5. **Refine:** Adjust thresholds if needed
6. **Deploy:** Use as-is or integrate into larger system

---

## Support & Maintenance

### Updating FAQs

1. Edit `nust_faqs.json`
2. Run `python index.py` (auto-detects changes)
3. Chat continues to work immediately

### Clearing Cache

```python
# In chat.py:
chatbot.cache.clear()
```

### Performance Monitoring

Check cache stats in chat:
```
You: cache
📊 Cache Stats:
   • Total cached responses: 42
   • Cache file size: 15,234 bytes
```

---

## Key Features Summary

✅ **Semantic Search** - Finds contextually relevant FAQs
✅ **Local LLM** - No cloud services, all on your machine
✅ **Response Caching** - 1-hour TTL for instant responses
✅ **Ground Truth Tracking** - Accuracy metrics
✅ **Streaming** - Real-time response display
✅ **CLI Interface** - Simple, interactive chat
✅ **Persistent Storage** - ChromaDB persists data
✅ **Configuration** - Fully tunable thresholds
✅ **Debug Mode** - Verbose logging available
✅ **Well-Commented** - Production-grade code

---

**Ready to deploy? Run `python index.py` now!** 🚀

For detailed API reference, see code comments in index.py and chat.py.
