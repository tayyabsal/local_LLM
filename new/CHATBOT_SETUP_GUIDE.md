# 🎓 NUST FAQ Chatbot - Setup & Usage Guide

A clean, local FAQ chatbot for NUST university using semantic search and Ollama rephrasing.

## Architecture

```
User Query
    ↓
[index.py] - One-time Setup
├─ Load nust_faqs.json (74 FAQs)
├─ Embed all questions (sentence-transformers)
└─ Store in ChromaDB (persistent vector DB)

[chat.py] - Interactive Chat
├─ Load ChromaDB collection
├─ Embed user query
├─ Find top-1 most similar FAQ (cosine similarity)
├─ Check similarity threshold (0.5)
│  ├─ If poor match → "I don't have information..."
│  └─ If good match → Continue...
├─ Rephrase with Ollama (streaming)
├─ Cache response (1-hour TTL)
└─ Display to user
```

## Installation

### 1. Install Python Dependencies

```bash
pip install -r requirements.txt
```

**Requirements:**
- sentence-transformers==2.2.2
- chromadb==0.3.21
- ollama==0.0.11
- python-dotenv==1.0.0

### 2. Ensure Ollama is Running

Make sure you have Ollama installed and running locally:

```bash
# Start Ollama (if not already running)
ollama serve

# In another terminal, pull a model:
ollama pull mistral
# or
ollama pull llama3
```

Default: Uses **mistral** model (change in chat.py if preferred)

### 3. Prepare Data

Make sure you have `nust_faqs.json` in the project root with this format:

```json
[
  {
    "question": "What is the eligibility criteria for UG admission?",
    "answer": "To apply for UG admission, you need...",
    "category": "UG Admissions"
  },
  ...
]
```

**Your file has 74 FAQs ready!** ✅

---

## Usage

### Step 1: Index the FAQs (One-time)

```bash
python index.py
```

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

💡 Next step: Run 'python chat.py' to start the chatbot.
```

**What it does:**
- Loads all 74 FAQs from nust_faqs.json
- Embeds each question using `all-MiniLM-L6-v2` (384-dim vectors)
- Stores embeddings in ChromaDB with question + answer as metadata
- Saves metadata about the indexing (for change detection)
- Creates persistent `./chroma_db/` directory

**Re-indexing:**
- Automatically detects if nust_faqs.json changed
- Only re-indexes if file hash differs
- Saves indexing timestamp for reference

---

### Step 2: Start the Chatbot

```bash
python chat.py
```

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

### Step 3: Ask Questions

```
You: How to apply for UG admission?

🤔 Searching NUST FAQs...

📋 Ground Truth Answer: To apply for UG admission at NUST, you need to have...

✨ Assistant Rephrased:

To pursue an undergraduate program at NUST, you'll need to meet the following requirements...

📊 Relevance: 87%
🔄 From Cache: No
📁 Category: UG Admissions
🎯 Original Question: What is the eligibility criteria for admission in different programmes?

---

You:
```

### Commands

**Available commands while chatting:**

| Command | Description |
|---------|-------------|
| `exit` | Quit the chatbot |
| `cache` | View cached responses statistics |
| `stats` | View ground truth accuracy stats |
| *any text* | Ask a question about NUST |

### Example Queries

```
You: What are NET fees?
You: Can I apply with FSC background?
You: Tell me about MBBS eligibility
You: What is the scholarship process?
You: Do international students need visas?
You: How to pay the admission fee?
You: What documents do I need for application?
```

---

## Features

### 1. **Semantic Search**
- Uses `all-MiniLM-L6-v2` model (384-dimensional embeddings)
- Finds the most relevant FAQ using cosine similarity
- Similarity threshold: 0.5 (configurable)

### 2. **Response Caching**
- Caches Q&A pairs with 1-hour TTL
- Reduces redundant Ollama calls
- Cache file: `./chat_cache.json`
- View stats with `cache` command

### 3. **Ollama Rephrasing**
- Uses Ollama for natural, student-friendly responses
- System prompt prevents hallucinations
- Streams responses in real-time
- Falls back to ground truth if Ollama unavailable

### 4. **Ground Truth Tracking**
- Logs which answers are correct/incorrect
- Accuracy statistics in `ground_truth.json`
- View stats with `stats` command

### 5. **Debug Mode**
- Set `DEBUG = True` in chat.py for verbose output
- Shows similarity distances and confidence scores
- Displays cache hits and model operations

---

## File Structure

```
NUST_LOCAL_CHATBOT/
├── nust_faqs.json              ← Input: 74 FAQs (you have this!)
├── index.py                    ← Indexing script
├── chat.py                     ← Chat interface
├── requirements.txt            ← Python dependencies
├── chroma_db/                  ← ChromaDB persistent storage (created)
│   ├── chroma.db
│   └── chroma_docs/
├── chat_cache.json             ← Response cache (created after use)
├── ground_truth.json           ← Accuracy tracking (created after use)
└── .index_metadata.json        ← Indexing metadata (created)
```

---

## Configuration

Edit these variables in the script files:

**index.py:**
```python
Debug = False                          # Set True for verbose output
FAQ_JSON_PATH = "nust_faqs.json"      # Input FAQ file
CHROMADB_PATH = "./chroma_db"        # Vector DB location
EMBEDDING_MODEL = "all-MiniLM-L6-v2" # Embedding model
```

**chat.py:**
```python
DEBUG = False                          # Set True for verbose output
CHROMADB_PATH = "./chroma_db"        # Vector DB location
EMBEDDING_MODEL = "all-MiniLM-L6-v2" # Embedding model
OLLAMA_MODEL = "mistral"              # "mistral" or "llama3"
SIMILARITY_THRESHOLD = 0.5            # Max distance (1 - cosine_similarity)
CACHE_TTL = 3600                      # Cache time-to-live (seconds)
```

---

## Troubleshooting

### "Indexed 74 FAQs successfully" but chat.py won't start

**Issue:** ChromaDB collection not found  
**Solution:**  
```bash
# Remove old ChromaDB and re-index
rm -rf chroma_db
python index.py
python chat.py
```

### Ollama not responding

**Issue:** ⚠️ WARNING: Ollama not responding  
**Solution:**
```bash
# Start Ollama in another terminal
ollama serve

# In chat terminal, verify model is available:
ollama pull mistral
```

### Slow first query

**Issue:** First query takes 30+ seconds  
**Reason:** Loading embedding model (384-dim, ~100MB)  
**Solution:** This is normal! Subsequent queries are cached.

### "I don't have information about that..."

**Issue:** Query returns "no match" for valid questions  
**Solution:**  
Lower similarity threshold (from 0.5 to 0.4) in chat.py:
```python
SIMILARITY_THRESHOLD = 0.4  # More lenient
```

---

## Performance

| Metric | Value | Notes |
|--------|-------|-------|
| Indexing Time | ~10-15 sec | One-time only |
| Query Embedding | ~200-500ms | First query loads model |
| Similarity Search | ~10-50ms | Very fast |
| Ollama Rephrasing | ~2-10 sec | Stream response |
| **Total Response** | ~2-15 sec | Streaming visible |
| **Cached Response** | ~100-200ms | Near instant |

---

## Architecture Details

### Similarity Matching

ChromaDB uses **cosine similarity** in vector space:

```
Similarity = dot_product(query_vector, faq_vector)
Distance = 1 - Similarity

If Distance > 0.5 (Similarity < 0.5):
    → Poor match, return "I don't have information..."
Else:
    → Good match, rephrase with Ollama
```

### Ollama System Prompt

The exact prompt used to rephrase answers:

```
You are a helpful NUST university assistant. You will be given an official FAQ answer. 
Your job is to rephrase it clearly and politely for a student. 
Do NOT add any extra information. Do NOT make anything up. 
Only use the information provided in the FAQ answer below.
```

This prevents hallucinations and keeps responses grounded in the FAQ data.

### Caching Strategy

- **Key:** MD5 hash of lowercased query
- **Value:** Cached ground answer + rephrased answer + metadata
- **TTL:** 1 hour (3600 seconds)
- **Benefit:** Reduces Ollama calls, instant responses for repeated queries

---

## Advanced Usage

### Change Embedding Model

Different models with different speeds/accuracy:

```python
# sentence-transformers options:
EMBEDDING_MODEL = "all-MiniLM-L6-v2"    # Fast, 384-dim (default)
EMBEDDING_MODEL = "all-mpnet-base-v2"   # Better, 768-dim (slower)
EMBEDDING_MODEL = "paraphrase-MiniLM-L6-v2"  # Paraphrase-specific
```

### Change LLM Model

```python
OLLAMA_MODEL = "mistral"     # Fast, 7B (default)
OLLAMA_MODEL = "llama3"       # Better, 8B or 70B
OLLAMA_MODEL = "neural-chat"  # Conversation-optimized
```

### Adjust Similarity Threshold

```python
# More lenient (returns more matches):
SIMILARITY_THRESHOLD = 0.4

# Stricter (returns fewer matches):
SIMILARITY_THRESHOLD = 0.6
```

---

## What Happens Behind the Scenes

1. **User asks:** "How to apply for UG admission?"

2. **Embedding:** Converts query to 384-dim vector

3. **Search:** Finds most similar FAQ using cosine similarity
   - FAQ: "I am in my final year of A Level..."
   - Distance: 0.35 (Good match!)

4. **Check Threshold:** 0.35 < 0.5 → Proceed

5. **Rephrase:** Sends to Ollama:
   ```
   System: "You are a helpful NUST assistant..."
   User: "FAQ Answer: To apply for UG...
          Student Question: How to apply for UG admission?"
   ```

6. **Stream:** Ollama streams back:
   ```
   "To pursue an undergraduate program at NUST, 
    you'll need to meet the following requirements..."
   ```

7. **Cache:** Stores Q&A pair with 1-hour expiry

8. **Display:** Shows ground truth + rephrased answer

---

## Next Steps

1. ✅ Install dependencies: `pip install -r requirements.txt`
2. ✅ Start Ollama: `ollama serve` (separate terminal)
3. ✅ Index FAQs: `python index.py`
4. ✅ Start chatting: `python chat.py`
5. 🎉 Enjoy perfect answers!

---

**Questions?** The code is well-commented and this guide covers common issues. Good luck! 🚀
