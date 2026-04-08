"""
Debug Script - Investigate Failures
====================================
Diagnoses the semantic retrieval issues
"""

import sys
import json
import asyncio
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "backend"))

from server import load_faqs, semantic_retrieve, hybrid_retrieve, state

async def debug_semantic():
    """Debug why semantic retrieval is failing"""
    print("\n" + "="*80)
    print("DEBUG: SEMANTIC RETRIEVAL ISSUES")
    print("="*80)
    
    faqs = load_faqs()
    
    print("\n1. EMBEDDING STATUS:")
    print(f"   Embeddings ready: {state['embed_ready']}")
    print(f"   Embeddings count: {len([e for e in state['embeddings'] if e])}")
    print(f"   Total FAQs: {len(faqs)}")
    
    if not state['embed_ready']:
        print("\n   ⚠️  Embeddings not ready! Running prepare_embeddings...")
        from server import prepare_embeddings, ENABLE_SEMANTIC
        print(f"   Semantic enabled: {ENABLE_SEMANTIC}")
        await prepare_embeddings(faqs)
        print(f"   After prepare: embed_ready={state['embed_ready']}")
    
    print("\n2. TESTING SEMANTIC RETRIEVAL ON DIFFERENT QUERIES:")
    
    queries = [
        "How to apply for admission?",
        "Tell me about NET exam",
        "What are the fees?",
        "NET exam schedule",
        "Scholarship opportunities",
    ]
    
    for query in queries:
        print(f"\n   Query: {query}")
        try:
            results = await semantic_retrieve(query, faqs, top_k=3)
            print(f"   Results: {len(results)}")
            if results:
                for i, r in enumerate(results[:3], 1):
                    score = r.get("_sem_score", 0)
                    print(f"     {i}. [score: {score:.4f}] {r['question'][:60]}")
            else:
                print(f"     → No results (all filtered by min_sim threshold)")
        except Exception as e:
            print(f"   ❌ Error: {e}")
    
    print("\n3. TESTING HYBRID RETRIEVAL WITH DEBUG:")
    
    for query in queries[:3]:
        print(f"\n   Query: {query}")
        try:
            results = await hybrid_retrieve(query, faqs, top_k=3)
            print(f"   Results: {len(results)}")
            if results:
                for i, r in enumerate(results, 1):
                    kw_score = r.get("_score", 0)
                    print(f"     {i}. [score: {kw_score:.4f}] {r['question'][:60]}")
        except Exception as e:
            print(f"   ❌ Error: {e}")


if __name__ == "__main__":
    asyncio.run(debug_semantic())
