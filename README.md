# NUST FAQ AI Assistant — Setup Guide

## Project Structure
```
nust-faq-ai/
├── backend/
│   ├── server.py          ← FastAPI backend
│   └── requirements.txt
├── frontend/
│   └── index.html         ← Standalone frontend (open directly in browser)
└── README.md
```

---

## Step 1 — Install Ollama (local LLM engine)

### Windows
Download from: https://ollama.com/download/windows

### macOS
```bash
brew install ollama
```

### Linux
```bash
curl -fsSL https://ollama.com/install.sh | sh
```

---

## Step 2 — Pull a CPU-friendly model

Pick ONE based on your RAM:

| Model         | RAM needed | Speed (CPU) | Command                        |
|---------------|------------|-------------|--------------------------------|
| TinyLlama     | ~1.5 GB    | ⚡ Fastest  | `ollama pull tinyllama`        |
| Phi-3 Mini    | ~2.5 GB    | ⚡ Fast     | `ollama pull phi3`             |
| Llama 3.2 3B  | ~2.5 GB    | 🔥 Good     | `ollama pull llama3.2`         |
| Mistral 7B    | ~5 GB      | 🐢 Slower   | `ollama pull mistral`          |

**Recommended for most machines:** `ollama pull phi3`

## Step 2b — Pull an embedding model (for RAG search)

```bash
ollama pull nomic-embed-text
```

---

## Step 3 — Start Ollama

```bash
ollama serve
```

Keep this terminal open.

---

## Step 4 — Run the backend

```bash
cd backend
pip install -r requirements.txt
python server.py
```

The server:
- Loads FAQs from `nust_faqs.json` (place it in the project root or backend folder)
- Serves on `http://localhost:8000`
- Caches query results for 1 hour
- Handles up to 50 concurrent requests (3 parallel LLM calls)

---

## Step 5 — Open the frontend

Just open `frontend/index.html` in your browser. No server needed for the frontend.

---

## API Endpoints

| Method | Endpoint        | Description                        |
|--------|-----------------|------------------------------------|
| GET    | /health         | Server + Ollama status             |
| GET    | /models         | List available Ollama models       |
| POST   | /ask            | Ask a question (JSON response)     |
| POST   | /ask/stream     | Ask with streaming tokens (SSE)    |
| GET    | /faqs           | Browse/search FAQs                 |
| GET    | /stats          | Request + cache statistics         |
| POST   | /cache/clear    | Clear the 1-hour cache             |
| POST   | /faqs/refresh   | Force re-scrape NUST FAQs          |

---

## Environment Variables

```bash
OLLAMA_URL=http://localhost:11434   # default
OLLAMA_MODEL=phi3                   # override default model
OLLAMA_EMBED_MODEL=nomic-embed-text # embedding model for semantic search
ENABLE_SEMANTIC=1                   # set to 0 to disable semantic search
FAQ_JSON_PATH=nust_faqs.json         # optional: custom path to your JSON
```

---

## Troubleshooting

**"Ollama not running"** → Run `ollama serve` first

**"FAQ JSON not found"** → Place `nust_faqs.json` in project root or backend, or set `FAQ_JSON_PATH`

**"Request timed out"** → Switch to a smaller model (TinyLlama or Phi-3)

**CORS error in browser** → Backend already has CORS enabled for all origins

**Port in use** → `python server.py --port 8001` and update `API` in index.html
