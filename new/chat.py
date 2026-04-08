"""
NUST FAQ Chatbot (CLI)
=====================
Interactive chatbot that answers questions from 74 NUST FAQs.
Uses ChromaDB for semantic search and Ollama for response rephrasing.

Features:
- Semantic search using all-MiniLM-L6-v2 embeddings
- Caching of responses (1-hour TTL)
- Ground truth answer tracking
- Similarity scoring and confidence metrics
- Streaming Ollama responses

Usage:
    python chat.py

Type "exit" to quit, "cache" to view cached responses.
"""

import json
import os
import time
import hashlib
from datetime import datetime, timedelta
from pathlib import Path

from sentence_transformers import SentenceTransformer
import chromadb
from chromadb.config import Settings
import ollama

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────────────────────────────────────
DEBUG = False
CHROMADB_PATH = "./chroma_db"
COLLECTION_NAME = "nust_faqs"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
OLLAMA_MODEL = "mistral"  # or "llama3"
SIMILARITY_THRESHOLD = 0.5  # Max distance (1 - cosine_similarity)
CACHE_FILE = "./chat_cache.json"
CACHE_TTL = 3600  # 1 hour in seconds

# System prompt for Ollama to rephrase FAQ answers
SYSTEM_PROMPT = """You are a helpful NUST university assistant. You will be given an official FAQ answer. 
Your job is to rephrase it clearly and politely for a student. 
Do NOT add any extra information. Do NOT make anything up. 
Only use the information provided in the FAQ answer below."""

# ─────────────────────────────────────────────────────────────────────────────
# GROUNDER TRUTH TRACKER (For evaluation)
# ─────────────────────────────────────────────────────────────────────────────

class GroundTruthTracker:
    """Track which answers are correct (ground truth)"""
    
    def __init__(self, filepath: str = "ground_truth.json"):
        self.filepath = filepath
        self.data = self._load()
    
    def _load(self) -> dict:
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r") as f:
                    return json.load(f)
            except:
                return {}
        return {}
    
    def save(self):
        with open(self.filepath, "w") as f:
            json.dump(self.data, f, indent=2)
    
    def mark_answer(self, query: str, faq_id: str, is_correct: bool):
        """Mark if an answer was correct"""
        query_hash = hashlib.md5(query.lower().encode()).hexdigest()
        if query_hash not in self.data:
            self.data[query_hash] = {}
        self.data[query_hash][faq_id] = {
            "correct": is_correct,
            "timestamp": datetime.now().isoformat()
        }
        self.save()
    
    def get_stats(self) -> dict:
        """Get ground truth statistics"""
        total = sum(len(v) for v in self.data.values())
        correct = sum(1 for v in self.data.values() for item in v.values() if item.get("correct"))
        return {
            "total_evaluated": total,
            "correct": correct,
            "accuracy": correct / total if total > 0 else 0,
        }


# ─────────────────────────────────────────────────────────────────────────────
# RESPONSE CACHE
# ─────────────────────────────────────────────────────────────────────────────

class ResponseCache:
    """Cache responses with TTL"""
    
    def __init__(self, filepath: str = CACHE_FILE):
        self.filepath = filepath
        self.data = self._load()
    
    def _load(self) -> dict:
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r") as f:
                    return json.load(f)
            except:
                return {}
        return {}
    
    def _make_key(self, query: str) -> str:
        """Create cache key from query"""
        return hashlib.md5(query.lower().encode()).hexdigest()
    
    def get(self, query: str) -> dict | None:
        """Get cached response if exists and not expired"""
        key = self._make_key(query)
        if key not in self.data:
            return None
        
        entry = self.data[key]
        created_at = datetime.fromisoformat(entry["created_at"])
        if datetime.now() - created_at > timedelta(seconds=CACHE_TTL):
            del self.data[key]
            self.save()
            return None
        
        return entry
    
    def set(self, query: str, faq_id: str, faq_question: str, ground_answer: str, 
            rephrased_answer: str, similarity_distance: float):
        """Cache a response"""
        key = self._make_key(query)
        self.data[key] = {
            "query": query,
            "faq_id": faq_id,
            "faq_question": faq_question,
            "ground_answer": ground_answer,
            "rephrased_answer": rephrased_answer,
            "similarity_distance": similarity_distance,
            "created_at": datetime.now().isoformat(),
        }
        self.save()
    
    def save(self):
        with open(self.filepath, "w") as f:
            json.dump(self.data, f, indent=2)
    
    def clear(self):
        """Clear all cache"""
        self.data = {}
        self.save()
    
    def stats(self) -> dict:
        """Get cache statistics"""
        return {
            "total_entries": len(self.data),
            "size_bytes": os.path.getsize(self.filepath) if os.path.exists(self.filepath) else 0,
        }


# ─────────────────────────────────────────────────────────────────────────────
# CHATBOT ENGINE
# ─────────────────────────────────────────────────────────────────────────────

class NUSTFAQChatbot:
    """Main chatbot engine"""
    
    def __init__(self):
        """Initialize chatbot components"""
        self.model = None
        self.client = None
        self.collection = None
        self.cache = ResponseCache()
        self.ground_truth = GroundTruthTracker()
        self.query_history = []
        
    def initialize(self) -> bool:
        """Initialize embedding model and ChromaDB"""
        try:
            # Load embedding model
            print(f"🤖 Loading embedding model: {EMBEDDING_MODEL}...")
            self.model = SentenceTransformer(EMBEDDING_MODEL)
            print(f"✅ Embedding model loaded")
            
            # Connect to ChromaDB
            print(f"💾 Connecting to ChromaDB...")
            settings = Settings(
                chroma_db_impl="duckdb+parquet",
                persist_directory=CHROMADB_PATH,
                anonymized_telemetry=False,
            )
            self.client = chromadb.Client(settings)
            self.collection = self.client.get_collection(name=COLLECTION_NAME)
            count = self.collection.count()
            print(f"✅ Connected to collection: {COLLECTION_NAME} ({count} FAQs)")
            
            # Test Ollama
            print(f"🧠 Testing Ollama connection (model: {OLLAMA_MODEL})...")
            try:
                response = ollama.generate(model=OLLAMA_MODEL, prompt="test", stream=False)
                print(f"✅ Ollama is ready")
            except Exception as e:
                print(f"⚠️  WARNING: Ollama not responding: {e}")
                print(f"   (Chat will work but responses won't be rephrased)")
            
            return True
            
        except Exception as e:
            print(f"❌ Initialization failed: {e}")
            return False
    
    def search_faq(self, query: str) -> tuple[dict | None, float]:
        """
        Search for most relevant FAQ
        
        Returns:
            (faq_data, similarity_distance)
        """
        # Embed query
        query_embedding = self.model.encode(query)
        
        # Query ChromaDB (top-1 result)
        results = self.collection.query(
            query_embeddings=[query_embedding.tolist()],
            n_results=1,
            include=["metadatas", "distances"]
        )
        
        if not results["ids"] or not results["ids"][0]:
            return None, 1.0
        
        # Extract result
        faq_id = results["ids"][0][0]
        distance = results["distances"][0][0]
        metadata = results["metadatas"][0][0]
        
        faq_data = {
            "faq_id": faq_id,
            "question": metadata["question"],
            "answer": metadata["answer"],
            "category": metadata.get("category", "General"),
            "distance": distance,
            "confidence": 1 - distance,  # Convert to confidence (1 - distance)
        }
        
        if DEBUG:
            print(f"   [DEBUG] Distance: {distance:.4f}, Confidence: {faq_data['confidence']:.1%}")
        
        return faq_data, distance
    
    def rephrase_with_ollama(self, ground_answer: str, user_query: str) -> str:
        """
        Use Ollama to rephrase FAQ answer
        
        Returns:
            Rephrased answer
        """
        try:
            user_message = f"""FAQ Answer: {ground_answer}

Student Question: {user_query}

Please rephrase the FAQ answer clearly for the student."""
            
            # Stream response
            response_text = ""
            for chunk in ollama.generate(
                model=OLLAMA_MODEL,
                prompt=user_message,
                system=SYSTEM_PROMPT,
                stream=True
            ):
                text = chunk.get("response", "")
                print(text, end="", flush=True)
                response_text += text
            print()  # Newline after streaming
            
            return response_text
            
        except Exception as e:
            print(f"\n⚠️  Error with Ollama: {e}")
            print(f"Returning ground truth answer instead.\n")
            return ground_answer
    
    def process_query(self, user_query: str) -> dict:
        """
        Process user query and return answer
        
        Returns:
            {
                "status": "success" | "no_match",
                "user_query": str,
                "ground_answer": str,
                "rephrased_answer": str,
                "faq_question": str,
                "category": str,
                "confidence": float,
                "from_cache": bool,
            }
        """
        user_query = user_query.strip()
        if not user_query:
            return {"status": "empty_query"}
        
        # Add to history
        self.query_history.append({
            "query": user_query,
            "timestamp": datetime.now().isoformat()
        })
        
        # Check cache first
        cached = self.cache.get(user_query)
        if cached:
            if DEBUG:
                print(f"   [DEBUG] Cache hit!")
            return {
                "status": "success",
                "user_query": user_query,
                "ground_answer": cached["ground_answer"],
                "rephrased_answer": cached["rephrased_answer"],
                "faq_question": cached["faq_question"],
                "confidence": 1 - cached["similarity_distance"],
                "from_cache": True,
            }
        
        # Search FAQ
        faq_data, distance = self.search_faq(user_query)
        
        # Check threshold
        if faq_data is None or distance > SIMILARITY_THRESHOLD:
            return {
                "status": "no_match",
                "user_query": user_query,
                "message": "I don't have information about that in the NUST FAQs.",
                "confidence": 0,
                "distance": distance,
            }
        
        # Rephrase with Ollama
        rephrased = self.rephrase_with_ollama(faq_data["answer"], user_query)
        
        # Cache the response
        self.cache.set(
            query=user_query,
            faq_id=faq_data["faq_id"],
            faq_question=faq_data["question"],
            ground_answer=faq_data["answer"],
            rephrased_answer=rephrased,
            similarity_distance=distance,
        )
        
        return {
            "status": "success",
            "user_query": user_query,
            "ground_answer": faq_data["answer"],
            "rephrased_answer": rephrased,
            "faq_question": faq_data["question"],
            "category": faq_data["category"],
            "confidence": faq_data["confidence"],
            "from_cache": False,
        }


# ─────────────────────────────────────────────────────────────────────────────
# CLI INTERFACE
# ─────────────────────────────────────────────────────────────────────────────

def print_header():
    """Print chatbot header"""
    print("\n" + "=" * 80)
    print("🎓 NUST FAQ CHATBOT")
    print("=" * 80)
    print("Ask me anything about NUST admissions, programs, fees, etc.")
    print("Type 'exit' to quit | 'cache' to view cached responses | 'stats' for stats")
    print("=" * 80 + "\n")


def chat_loop():
    """Main chat loop"""
    # Initialize
    chatbot = NUSTFAQChatbot()
    if not chatbot.initialize():
        print("❌ Failed to initialize chatbot")
        return
    
    print_header()
    
    # Chat loop
    while True:
        try:
            user_input = input("You: ").strip()
            
            if not user_input:
                continue
            
            # Handle special commands
            if user_input.lower() == "exit":
                print("\n👋 Goodbye! Thanks for using NUST FAQ Chatbot.\n")
                break
            
            elif user_input.lower() == "cache":
                stats = chatbot.cache.stats()
                print(f"\n📊 Cache Stats:")
                print(f"   • Total cached responses: {stats['total_entries']}")
                print(f"   • Cache file size: {stats['size_bytes']} bytes")
                print(f"   • TTL: {CACHE_TTL} seconds ({CACHE_TTL/60:.0f} min)\n")
                continue
            
            elif user_input.lower() == "stats":
                gt_stats = chatbot.ground_truth.get_stats()
                print(f"\n📈 Ground Truth Stats:")
                print(f"   • Total evaluated: {gt_stats['total_evaluated']}")
                print(f"   • Correct: {gt_stats['correct']}")
                print(f"   • Accuracy: {gt_stats['accuracy']:.1%}\n")
                continue
            
            # Process query
            print("\n🤔 Searching NUST FAQs...\n")
            result = chatbot.process_query(user_input)
            
            if result["status"] == "success":
                print(f"\n📋 Ground Truth Answer: {result['ground_answer'][:100]}...")
                print(f"\n✨ Assistant Rephrased:\n")
                # Note: Response was already streamed during Ollama call
                print(f"\n📊 Relevance: {result['confidence']:.1%}")
                print(f"🔄 From Cache: {'Yes' if result['from_cache'] else 'No'}")
                print(f"📁 Category: {result['category']}")
                print(f"🎯 Original Question: {result['faq_question'][:70]}...")
            
            elif result["status"] == "no_match":
                print(f"\n❌ {result['message']}")
                print(f"\n   Similarity score was too low ({result['distance']:.2f})")
                print(f"   Try rephrasing your question or provide more details.\n")
            
            elif result["status"] == "empty_query":
                print("⚠️  Please enter a non-empty query.\n")
            
            print("-" * 80 + "\n")
        
        except KeyboardInterrupt:
            print("\n\n👋 Chatbot interrupted. Goodbye!\n")
            break
        
        except Exception as e:
            print(f"\n❌ Error: {e}\n")


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    try:
        chat_loop()
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        import traceback
        traceback.print_exc()
