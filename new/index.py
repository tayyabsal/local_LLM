"""
NUST FAQ Indexing Script
========================
Loads faq.json, embeds all questions using sentence-transformers,
and stores them in a persistent ChromaDB collection for fast retrieval.

Usage:
    python index.py

This is a one-time setup script. Run it once to initialize the vector database.
"""

import json
import os
import hashlib
import time
from pathlib import Path

from sentence_transformers import SentenceTransformer
import chromadb
from chromadb.config import Settings

# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURATION
# ─────────────────────────────────────────────────────────────────────────────
DEBUG = False
FAQ_JSON_PATH = "nust_faqs.json"
CHROMADB_PATH = "./chroma_db"
COLLECTION_NAME = "nust_faqs"
EMBEDDING_MODEL = "all-MiniLM-L6-v2"
INDEX_METADATA_FILE = ".index_metadata.json"

# ─────────────────────────────────────────────────────────────────────────────
# UTILITY FUNCTIONS
# ─────────────────────────────────────────────────────────────────────────────

def get_file_hash(filepath: str) -> str:
    """Calculate SHA256 hash of a file"""
    sha256_hash = hashlib.sha256()
    with open(filepath, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()


def read_index_metadata() -> dict:
    """Read metadata about last indexing"""
    if os.path.exists(INDEX_METADATA_FILE):
        try:
            with open(INDEX_METADATA_FILE, "r") as f:
                return json.load(f)
        except:
            return {}
    return {}


def save_index_metadata(metadata: dict) -> None:
    """Save metadata about indexing"""
    with open(INDEX_METADATA_FILE, "w") as f:
        json.dump(metadata, f, indent=2)


def load_faqs(filepath: str) -> list:
    """Load FAQs from JSON file"""
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"FAQ file not found: {filepath}")
    
    with open(filepath, "r", encoding="utf-8") as f:
        faqs = json.load(f)
    
    if not isinstance(faqs, list):
        raise ValueError("FAQ file must contain a JSON array")
    
    # Validate structure
    for i, faq in enumerate(faqs):
        if not isinstance(faq, dict):
            raise ValueError(f"FAQ item {i} is not a dictionary")
        if "question" not in faq or "answer" not in faq:
            raise ValueError(f"FAQ item {i} missing 'question' or 'answer' field")
    
    return faqs


def create_chromadb_client():
    """Create or connect to ChromaDB client"""
    settings = Settings(
        chroma_db_impl="duckdb+parquet",
        persist_directory=CHROMADB_PATH,
        anonymized_telemetry=False,
    )
    client = chromadb.Client(settings)
    return client


# ─────────────────────────────────────────────────────────────────────────────
# MAIN INDEXING FUNCTION
# ─────────────────────────────────────────────────────────────────────────────

def index_faqs():
    """
    Main indexing function:
    1. Load FAQs from JSON
    2. Embed all questions
    3. Store in ChromaDB
    4. Cache file hash for change detection
    """
    
    print("=" * 80)
    print("NUST FAQ INDEXING")
    print("=" * 80)
    
    # ─────────────────────────────────────────────────────────────────────────
    # STEP 1: CHECK IF RE-INDEXING IS NEEDED
    # ─────────────────────────────────────────────────────────────────────────
    current_hash = get_file_hash(FAQ_JSON_PATH)
    metadata = read_index_metadata()
    last_hash = metadata.get("faq_file_hash")
    
    if last_hash == current_hash and os.path.exists(COLLECTION_NAME):
        print(f"✅ FAQ file unchanged. Index is up-to-date.")
        print(f"   Last indexed: {metadata.get('timestamp', 'unknown')}")
        return True
    
    # ─────────────────────────────────────────────────────────────────────────
    # STEP 2: LOAD FAQs
    # ─────────────────────────────────────────────────────────────────────────
    print("\n📂 Loading FAQs from nust_faqs.json...")
    faqs = load_faqs(FAQ_JSON_PATH)
    print(f"✅ Loaded {len(faqs)} FAQs")
    
    if DEBUG:
        for i, faq in enumerate(faqs[:3]):
            print(f"   [{i}] Q: {faq['question'][:60]}...")
    
    # ─────────────────────────────────────────────────────────────────────────
    # STEP 3: INITIALIZE EMBEDDING MODEL
    # ─────────────────────────────────────────────────────────────────────────
    print(f"\n🤖 Loading embedding model: {EMBEDDING_MODEL}...")
    model = SentenceTransformer(EMBEDDING_MODEL)
    print(f"✅ Model loaded successfully")
    
    # ─────────────────────────────────────────────────────────────────────────
    # STEP 4: EMBED ALL QUESTIONS
    # ─────────────────────────────────────────────────────────────────────────
    print(f"\n🔢 Embedding {len(faqs)} questions...")
    questions = [faq["question"] for faq in faqs]
    embeddings = model.encode(questions, show_progress_bar=True)
    print(f"✅ Embeddings created: shape {embeddings.shape}")
    
    # ─────────────────────────────────────────────────────────────────────────
    # STEP 5: CREATE/CLEAR CHROMADB COLLECTION
    # ─────────────────────────────────────────────────────────────────────────
    print(f"\n💾 Connecting to ChromaDB...")
    client = create_chromadb_client()
    
    # Delete existing collection if it exists
    try:
        client.delete_collection(name=COLLECTION_NAME)
        if DEBUG:
            print(f"   (Cleared old collection)")
    except:
        pass
    
    # Create new collection
    collection = client.create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"}  # Cosine similarity
    )
    print(f"✅ Collection created: {COLLECTION_NAME}")
    
    # ─────────────────────────────────────────────────────────────────────────
    # STEP 6: ADD EMBEDDINGS TO CHROMADB
    # ─────────────────────────────────────────────────────────────────────────
    print(f"\n📝 Adding embeddings to collection...")
    
    ids = [f"faq_{i}" for i in range(len(faqs))]
    metadatas = [
        {
            "question": faq["question"],
            "answer": faq["answer"],
            "category": faq.get("category", "General"),
            "index": i
        }
        for i, faq in enumerate(faqs)
    ]
    
    collection.add(
        ids=ids,
        embeddings=embeddings.tolist(),
        metadatas=metadatas,
        documents=questions  # Store questions as documents too
    )
    print(f"✅ Added {len(faqs)} FAQs to collection")
    
    # ─────────────────────────────────────────────────────────────────────────
    # STEP 7: PERSIST AND SAVE METADATA
    # ─────────────────────────────────────────────────────────────────────────
    print(f"\n💾 Persisting ChromaDB...")
    client.persist()
    print(f"✅ Data persisted to {CHROMADB_PATH}")
    
    # Save indexing metadata
    metadata = {
        "faq_file_hash": current_hash,
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "faq_count": len(faqs),
        "embedding_model": EMBEDDING_MODEL,
        "collection_name": COLLECTION_NAME,
    }
    save_index_metadata(metadata)
    
    # ─────────────────────────────────────────────────────────────────────────
    # SUCCESS
    # ─────────────────────────────────────────────────────────────────────────
    print("\n" + "=" * 80)
    print(f"✅ SUCCESS: Indexed {len(faqs)} FAQs successfully!")
    print("=" * 80)
    print(f"\n💡 Next step: Run 'python chat.py' to start the chatbot.\n")
    
    return True


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    try:
        index_faqs()
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        exit(1)
