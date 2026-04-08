# Quick Start Guide

## 🚀 3-Step Setup

### Step 1: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 2: Index FAQs (One-time)
```bash
python index.py
```
✅ Output: `Indexed 74 FAQs successfully!`

### Step 3: Start Chatbot
```bash
python chat.py
```
✅ Then start asking questions!

---

## ⚡ Before You Start

**Make sure Ollama is running:**
```bash
# Terminal 1:
ollama serve

# Terminal 2:
ollama pull mistral
```

---

## 💬 Example Chat

```
You: How to apply for UG admission?

🤔 Searching NUST FAQs...

📋 Ground Truth: To apply for UG admission at NUST, you need...

✨ Assistant Rephrased:
To pursue an undergraduate program at NUST, you'll need...

You: What are NET fees?

🤔 Searching NUST FAQs...

✨ Assistant Rephrased:
The NET examination fees are...
```

---

## 📋 Files

- **index.py** - One-time indexing (creates ChromaDB)
- **chat.py** - Interactive chatbot interface
- **requirements.txt** - Python dependencies
- **nust_faqs.json** - Your 74 FAQs (use this!)

---

## 🎯 Key Features

✅ Semantic search (finds relevant FAQs)
✅ Ollama rephrasing (student-friendly responses)
✅ Response caching (1-hour TTL)
✅ Ground truth tracking (accuracy metrics)
✅ Debug mode (set DEBUG=True for details)

---

## 🆘 Troubleshooting

**"Ollama not responding"** → Start `ollama serve` in another terminal
**"No matches found"** → Lower SIMILARITY_THRESHOLD from 0.5 to 0.4
**"Slow first query"** → Normal! Model loads (~30s), then cache kicks in
**"CommandNotFound"** → Use `python` instead of `python3`

---

## 📊 Commands in Chat

| Command | Action |
|---------|--------|
| Any text | Ask a question |
| `cache` | View cache stats |
| `stats` | View accuracy stats |
| `exit` | Quit chatbot |

---

**Ready? Run `python index.py` now!** 🎓
