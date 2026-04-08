# Quick Demo Troubleshooting Guide

## Pre-Demo Checklist (Do 30 min before!)

### 1. **Pull Models** (Takes 5-15 min depending on internet)
```bash
ollama pull tinyllama
ollama pull nomic-embed-text
```
✅ Confirm: `ollama list` shows both models

### 2. **Start Services** (In two separate terminals)

**Terminal 1: Ollama**
```bash
ollama serve
```
✅ Should show: `Listening on 127.0.0.1:11434`

**Terminal 2: FastAPI Server**
```bash
cd backend
python server.py
```
✅ Should show: `Uvicorn running on 0.0.0.0:8000` + `Server ready. XX FAQs loaded.`

### 3. **Open Frontend**
```bash
open index.html
# or
explorer index.html  # Windows
```
✅ Status pill should show: "🟢 Connected · XX FAQs · tinyllama"

### 4. **Test First Question**
- Ask: "How to apply for UG admission?"
- ✅ Should get answer in 10-30 seconds
- ✅ Should show 3 sources with confidence scores

If all 4 ✅, you're ready to demo!

---

## Live Demo Issues & Fixes

### **Issue 1: Status shows "🔴 Offline"**

**Cause:** Backend not running or wrong port

**Fix:**
1. Check if backend terminal is running
   - If crashed: See message, fix error, restart with `python server.py`
   - If not started: Open new terminal, run command above

2. Verify port 8000 is free
   ```bash
   # Windows
   netstat -ano | findstr :8000
   
   # Mac/Linux
   lsof -i :8000
   ```

3. Check API directly
   ```bash
   curl http://localhost:8000/health
   ```
   Should return JSON. If fails, backend crashed.

4. **Nuclear option:** Kill everything and restart
   ```bash
   # Find Ollama/Python processes and kill them
   # Restart both terminals from scratch
   ```

---

### **Issue 2: Response "Server Error" or "Connection Failed"**

**Cause:** Ollama service died

**Fix:**
1. Check Ollama status
   ```bash
   curl http://localhost:11434/api/tags
   ```
   
2. If fails, Ollama crashed:
   - Go to Ollama terminal
   - Look for error message
   - Ctrl+C to stop, then `ollama serve` again

3. If still fails, restart completely
   ```bash
   killall ollama  # or kill from Task Manager
   ollama serve
   ```

---

### **Issue 3: Response is REALLY slow (>60 seconds)**

**Cause:** CPU is overloaded (happens more on older laptops)

**Solutions (in order):**
1. **Reduce model complexity**
   - Switch from Mistral (7B) to Phi-3 Mini or TinyLlama
   - Select in dropdown before asking

2. **Close other apps**
   - Close Chrome tabs, IDE, Spotify, etc.
   - Every app takes CPU

3. **Wait for embedding first use**
   - First semantic search is slower (computing 47 embeddings)
   - Ask a 2nd question → should be faster

4. **Skip semantic search**
   - Set `ENABLE_SEMANTIC=0` before starting server
   - Faster but less smart

5. **Tell panel the truth**
   - "This is a CPU-based demo. In production, we'd use GPU."
   - Shows you understand the trade-off

---

### **Issue 4: "Queue size: 50" appears**

**Cause:** Too many requests queued up

**Likely cause:** Panel asking questions faster than LLM can answer

**What to do:**
1. Tell panel: "System is busy processing. Try again in 5 seconds."
2. Let current requests finish
3. Clear cache if needed: Status Panel → "Clear Cache"

---

### **Issue 5: References panel shows wrong data**

**Cause:** Sources don't match the answer

**What happened:** Either
- Likely: You're looking at a cached answer from earlier test
- Unlikely: Bug in source ranking

**Fix:** Clear cache + ask fresh question
1. Status panel → "Clear Cache"
2. Refresh page (Cmd+R)
3. Ask the same question again

---

### **Issue 6: Chat history disappeared**

**Cause:** Browser cleared LocalStorage or you opened private/incognito window

**Fix:**
1. If private window: Just switch to regular window
2. If you cleared browser data:
   - You lost history (expected)
   - Can still use same session
   - New window will start fresh

---

### **Issue 7: "Model not found" error**

**Cause:** You selected model that's not pulled

**Fix:**
1. Pull the model: `ollama pull mistral` (for example)
2. Wait for download (~5 GB for Mistral)
3. Then try again

**Recommendation:** Stick to TinyLlama or Phi-3 for demo (already pulled)

---

## Panel Q&A Preparation

### **Q: Why is it slow compared to ChatGPT?**

**Answer:** 
- ChatGPT runs on GPU in data center → 2-3 seconds
- This runs on CPU on laptop → 15-30 seconds
- Trade-off: Privacy (local) vs Speed (cloud)
- In production, would deploy on cloud GPU → 3-4 seconds

### **Q: Can it handle 1000 concurrent users?**

**Answer:**
- Current: Queue limit 50, Ollama 3 concurrent
- For production:
  - Cloud deployment (AWS EC2 GPU)
  - Load balancer
  - Horizontal scaling
  - Could handle 1000+ concurrent

### **Q: What if NUST updates the FAQs?**

**Answer:**
- Option 1: Manually edit JSON
- Option 2: Status panel → "Reload JSON" button
- Option 3: Run scraper: `python backend/nust_faq_scraper.py`
- Embeddings auto-update when FAQs change

### **Q: Is it actually using the FAQs or making things up?**

**Answer:**
- YES, prove it:
  1. Click "view prompt sent to LLM"
  2. Show system instruction: "Use ONLY provided context"
  3. Show 3 FAQs injected into prompt
  4. Click "📚 references" → each answer cited with link

### **Q: Can you add more FAQs?**

**Answer:**
- Yes! Scale easily:
  - 47 FAQs now → 500 FAQs later
  - Semantic search still <100ms
  - Keyword search stays instant
  - Only embedding time increases (once at startup)

### **Q: What about privacy? Does data go to cloud?**

**Answer:**
- No. All inference on-device
- No internet needed after models downloaded
- No user data sent anywhere
- Chat history only stored locally in browser

---

## Emergency Eject Button

If demo completely breaks and you can't fix it:

**Story to tell:**
"This was a demo of the architecture. In a production scenario, we'd have monitoring and rollback procedures. Let me show you the code instead..."

**What to show:**
1. Open DEMO_GUIDE.md → Explain architecture
2. Open ARCHITECTURE.md → Show data flow diagram
3. Open backend/server.py → Highlight hybrid retrieval logic
4. Open index.html → Show streaming UI code

**Outcome:** Shift from broken demo to code walkthrough. Still shows competence.

---

## Victory Moments (To Highlight!)

### **Show Cache is Working**
1. Ask any question
2. Wait for result
3. Ask the EXACT same question again
4. Show ⚡ cached badge
5. Compare timings: "First: 15s. Cached: instant!"

### **Show Out-of-Domain Rejection**
1. Ask: "What's the capital of Pakistan?" (not in FAQs)
2. Get: "I don't have that specific information"
3. "Notice: No hallucination. LLM refused to guess."

### **Show Prompt Transparency**
1. Ask a question
2. Click "view prompt sent to LLM"
3. Show exact prompt, FAQs injected, system instruction
4. "This is why the answer is grounded and explainable"

### **Show References**
1. Any response with sources
2. Click "📚 source references"
3. Show each FAQ with:
   - Green confidence bar
   - Keywords highlighted
   - Direct link to nust.edu.pk
4. "Every answer comes with evidence"

---

## Before You Leave Demo Stand

Checklist:
- [ ] Close status panel (clean UI)
- [ ] Clear chat history (fresh for next demo)
- [ ] Clear cache (no cached responses)
- [ ] Refresh page (page looks pristine)
- [ ] Test /health endpoint works
- [ ] Note down any bugs to fix later

---

## Post-Demo: Collect Feedback

Ask panel:
1. "What was most impressive?"
   - Often: Transparency, grounding, privacy
   
2. "What would you want to see added?"
   - Often: More FAQs, multilingual, mobile app
   
3. "Any concerns?"
   - Often: Scalability, accuracy, maintenance
   
4. "Would you use this if we enhance it?"
   - Yes? → They're interested buyer/user
   - No? → Ask why, understand blocking issue

---

## File Structure to Present

If showing repo to panel:

```
NUST_LOCAL_CHATBOT/
├── index.html           ← Frontend (open in browser)
├── DEMO_GUIDE.md        ← 10-min demo plan (PRINT and KEEP)
├── ARCHITECTURE.md      ← System design details
├── README.md            ← Setup instructions
├── nust_faqs.json       ← Data (47 FAQs)
├── faq_embeddings.json  ← Embedding cache
└── backend/
    ├── server.py        ← Main backend (400 lines, well commented)
    ├── requirements.txt  ← Just 4 dependencies
    └── nust_faq_scraper.py  ← Web scraper (optional to show)
```

**Key files to open during tech Q&A:**
1. server.py → `hybrid_retrieve()` function (show algorithm)
2. server.py → `build_prompt()` function (show grounding)
3. server.py → cache logic (show performance)
4. index.html → streaming handler (show real-time UI)

---

Good luck tomorrow! You've got this! 🚀

Remember: **Confidence and storytelling matter more than perfection.**
Even if it's slightly slow, you can explain why and show you understand the trade-offs.
