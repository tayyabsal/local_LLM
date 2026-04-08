# NUST AI Chatbot - Demo Guide

## 🎯 Demo Talking Points (For Panel Tomorrow)

### 1. **Problem Statement**
- Students struggle to find NUST admission information scattered across websites
- Outdated FAQs, difficult navigation, no intelligent search
- This chatbot provides **instant, grounded answers** from official FAQs

---

## 2. **Technology Stack & Why These Choices**

### **Frontend: HTML5 + Vanilla JS**
**Why:** 
- Zero build process → instant deployment
- Works directly in browser → no server needed for UI
- Responsive design → works on phone/tablet
- Real-time streaming UI updates

### **Backend: FastAPI + Python**
**Why:**
- Async support essential for handling multiple concurrent users on CPU
- Type-safe with Pydantic → fewer runtime errors
- Fast startup, minimal dependencies
- Perfect for AI/ML integrations

### **LLM: Ollama (not cloud API)**
**Why:**
- ✅ Privacy - FAQs never leave your system
- ✅ Offline capability - works without internet
- ✅ Cost-free - no token limits or subscription
- ✅ CPU-optimized models (TinyLlama, Phi-3) for demos
- Cloud alternative (Claude/GPT) would require internet + API keys + cost per query

### **Retrieval: Hybrid (Keyword + Semantic)**
**Why:**
- **Keyword retrieval**: Fast, explainable, perfect for structured FAQ data
  - Title matches weighted 3x higher than body matches
  - Handles abbreviations and acronyms well
- **Semantic retrieval**: Understands intent and paraphrasing
  - Uses nomic-embed-text for cosine similarity
  - Catches questions written differently but meaning same
- **Hybrid approach**: Best of both worlds
  - Falls back to keyword if semantic confidence low
  - Ensures both precision AND recall

### **Vector Embeddings: Cached**
**Why:**
- Embeddings computed once on startup
- Stored in `faq_embeddings.json` for fast reuse
- Speeds up semantic search dramatically
- No need to recompute for every query

### **Chat History: LocalStorage (not database)**
**Why:**
- Single user, no backend persistence needed
- Fast, immediate, no latency
- Works offline
- Escalable: can migrate to IndexedDB (larger) or backend DB later

### **Caching: 1-hour TTL in-memory**
**Why:**
- Same question → instant cached answer (⚡ cached badge)
- Reduces load on Ollama (CPU-bound)
- Automatically expires old entries
- Configurable via `CACHE_TTL` env var

---

## 3. **Key Features to Demo**

### **A. Grounding with References**
Ask: *"How to apply for UG admission?"*
- ✅ Shows answer sourced from FAQs
- ✅ Displays each reference with:
  - Confidence score (0-100%)
  - Matched keywords highlighted
  - Direct link to nust.edu.pk FAQ
  - Excerpt showing context

### **B. Out-of-Domain Detection**
Ask: *"What's the weather?"* or *"Tell me about Pakistan's history"*
- ✅ Replies: "I don't have that specific information in NUST FAQs"
- ✅ Prevents hallucination/false information
- ✅ No sources shown (because not in domain)

### **C. Response Transparency**
Each response shows:
- **⏱ Latency**: How long LLM took to respond
- **🤖 Model**: Which model answered (tinyllama, phi3, etc)
- **🧭 Grounded**: Number of sources used
- **✅ Confidence**: Low/Medium/High based on top match score
- **⚡ Cached**: Shows if this is a cached response

### **D. Prompt Transparency**
Click "view prompt sent to LLM" to see:
- Exact system message to LLM
- Full FAQ context injected
- Why the LLM answered the way it did

### **E. Queue System**
Multiple concurrent questions show queue status:
- Prevents CPU overload
- Gracefully limits to 50 pending requests
- Shows "Server busy" message if queue full

### **F. Chat History Persistence**
- Saves all chats to browser LocalStorage
- Sidebar shows conversation list with timestamps
- Click any chat to reload it
- "New chat" button to start fresh

### **G. Real-time Streaming**
- Enables streaming response (USE_STREAM = true)
- User sees text appearing word-by-word
- Better UX than waiting for full response
- Optional: disable for simpler endpoint

### **H. Cache Statistics**
Status panel shows:
- FAQs loaded: e.g., "47 FAQs"
- Cache hits: e.g., "3 cache hits"
- Queue size: e.g., "2 pending"
- Ollama connection status: 🟢 Connected / 🔴 Disconnected

---

## 4. **Demo Flow (5-10 minutes)**

```
1. START (0:00-0:30)
   - Show home page with hero section
   - Explain "Reliable, Grounded, Low-effort-to-read"
   - Point out quick chips (premade questions)

2. FIRST QUESTION (0:30-2:00)
   - Click chip: "How to apply for UG admission?"
   - Show streaming response appearing word-by-word
   - Highlight "🧭 grounded in 3 sources"
   - Click "📚 3 references used" to expand
   - Show each source with confidence score and URL

3. OUT OF DOMAIN (2:00-3:00)
   - Ask: "What's the weather?" or "Tell me a joke"
   - Show "out of domain" warning
   - Explain: "We prevent hallucination by refusing to guess"

4. PROMPT TRANSPARENCY (3:00-4:30)
   - Click "view prompt sent to LLM"
   - Show system instruction: "strict NUST FAQ assistant"
   - Show injected context (the 3 FAQs used)
   - Explain: "This is why the answer is grounded"

5. CACHE DEMO (4:30-5:30)
   - Ask same question again
   - Show ⚡ cached badge
   - Note: instant response (comparing to first time)
   - Check Status Panel → "Cache hits: 2"

6. STATS & STATUS (5:30-6:30)
   - Click status pill (top-right)
   - Show:
     - 47 FAQs loaded
     - 2 requests made
     - 1 cache hit
     - Ollama 🟢 Connected
     - Cache: 1 valid entry

7. TECHNOLOGY EXPLAINER (6:30-8:00)
   - Open README.md
   - Explain FastAPI/Ollama/Hybrid Retrieval
   - Show why NOT cloud API: privacy, offline, cost
   - Show queue system for concurrency

8. CLOSE (8:00+)
   - Answer panel questions about:
     - Scalability: Move to IndexedDB / backend DB
     - More FAQs: Add more to JSON, embeddings auto-update
     - Different models: Change OLLAMA_MODEL env var
     - Production: Add auth, rate limiting, monitoring
```

---

## 5. **Data Quality**

### **Current FAQs: 47 entries**
- ✅ From official nust.edu.pk/faqs
- ✅ Covers admissions, programs, fees, campus life
- ✅ Categories: General, International, MBBS, etc.
- ✅ Embeddings cached on first run

### **Embedding Cache**
- File: `faq_embeddings.json`
- Model: `nomic-embed-text` (384-dim vectors)
- Size: ~1.2 MB
- Updated automatically if FAQs file modified

### **Known Limitations**
- Only 47 FAQs → limited to admission/program info
- Solution: Web scraper in `backend/nust_faq_scraper.py` can refresh
- Run: `python backend/nust_faq_scraper.py` to re-scrape and update JSON

---

## 6. **How It Works (2-minute explanation)**

```
User Question
     ↓
1. HYBRID RETRIEVAL
   ├─ Keyword Search (fast, explicit matches)
   │  ├─ Remove stop words (what, is, the, etc)
   │  ├─ Search question & answer text
   │  └─ Weight title matches 3x higher
   │
   └─ Semantic Search (if high confidence not found)
      ├─ Embed query using nomic-embed-text
      ├─ Cache: yes → reuse saved embeddings
      ├─ Cosine similarity with each FAQ
      └─ Filter by min similarity threshold
     ↓
2. RETRIEVE TOP 3 FAQs + scores
     ↓
3. BUILD PROMPT
   - System: "You are strict NUST FAQ assistant"
   - Context: Inject top 3 FAQs full text
   - Question: User's question
     ↓
4. CALL OLLAMA (CPU-based LLM)
   - Model: tinyllama (1.5GB) or user selection
   - Options: temperature=0.2 (low hallucination)
   - Response: Only use context, refuse OOD
     ↓
5. CACHE RESULT (for 1 hour)
   - Key: MD5(question + model)
   - Value: {answer, sources, latency}
     ↓
6. RETURN WITH METADATA
   - Answer text
   - 3 sources with confidence/keywords
   - Latency (10-30s on CPU)
   - Which model used
   - Whether cached
```

---

## 7. **Performance Notes**

| Metric | Value | Notes |
|--------|-------|-------|
| **FAQ Load** | ~2s | One-time on startup |
| **Embedding Build** | ~30s | First run only, then cached |
| **Semantic Search** | ~100ms | With cached embeddings |
| **LLM Response** | 10-30s | Depends on model (tinyllama faster) |
| **Cached Response** | <10ms | Instant retrieval |
| **Max Concurrent** | 50 | Queue limit, configurable |

---

## 8. **Improvements for Production**

1. **Database**: Replace LocalStorage with Postgres for multi-user
2. **Monitoring**: Add logging, error tracking (Sentry)
3. **More FAQs**: Scrape full nust.edu.pk, extend categories
4. **Fine-tuning**: Train embedding model on actual Q&A patterns
5. **Auth**: Add login, per-user chat isolation
6. **Rate Limiting**: Prevent abuse (e.g., 100 queries/hour)
7. **Multilingual**: Add Urdu/Arabic versions
8. **Mobile App**: React Native wrapper around same backend

---

## 9. **Common Panel Questions & Answers**

### **Q: What if the FAQ is wrong?**
A: Chat history lets users provide feedback. Could add thumbs-up/down to flag bad responses.

### **Q: How to add new FAQs?**
A: Three options:
1. Add to `nust_faqs.json` manually
2. Run scraper: `python backend/nust_faq_scraper.py`
3. Call `/faqs/refresh` endpoint to reload

### **Q: Can this handle 1000 concurrent users?**
A: No, limited by CPU. To scale:
- Move to cloud GPU (AWS EC2 g4dn)
- Use larger LLM API (Claude/GPT)
- Add load balancing across multiple instances

### **Q: Is it accurate?**
A: Only as accurate as source FAQs. Out-of-domain detection prevents lying.

### **Q: What about privacy?**
A: All data stays local. No cloud sync. Student queries never leave device.

---

## 10. **Setup for Demo**

### **Prerequisites**
```bash
# 1. Pull models (do this before demo!)
ollama pull tinyllama   # for LLM responses
ollama pull nomic-embed-text  # for semantic search

# 2. Start Ollama server
ollama serve

# 3. In new terminal, start backend
cd backend
pip install -r requirements.txt
python server.py

# 4. Open frontend
open index.html  # or just open in browser from file
```

### **Quick Test**
```bash
# Test endpoint
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"question": "How to apply?", "model": "tinyllama"}'
```

### **What to do if server crashes**
1. Check Ollama: `curl http://localhost:11434/api/tags`
2. Restart FastAPI: `python server.py`
3. Browser auto-reconnects on next question

---

## 11. **Files to Show**

If panel asks to see code:

1. **backend/server.py** - Main business logic
   - Hybrid retrieval algorithm
   - LLM integration
   - Cache management
   - Queue system

2. **index.html** - Frontend
   - Streaming UI
   - Chat history management
   - Transparency features

3. **nust_faqs.json** - Data
   - 47 FAQs
   - Question, answer, category, URL 

4. **faq_embeddings.json** - Cached vectors
   - Emergency backup of embeddings
   - Shows optimization approach

5. **README.md** - Setup guide
   - Installation steps
   - Model selection
   - Environment variables

---

## 12. **Memorable Soundbites**

- 🎯 **"No hallucination"** - Refuses to guess, only uses official FAQs
- 🔐 **"Privacy first"** - Local inference, data never leaves device
- ⚡ **"Instant on cache hits"** - Same question → instant answer
- 🧠 **"Hybrid smart"** - Keyword fast + semantic smart = best of both
- 📱 **"Works offline"** - No internet? No problem. No API limits? Ever.

---

Good luck with your demo! 🚀
