"""
Diagnostic script to isolate hybrid retrieval issue
"""

import sys
import json
import asyncio
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "backend"))

from server import (
    load_faqs, keyword_retrieve, semantic_retrieve, hybrid_retrieve,
    prepare_embeddings, state, _ensure_faq_ids
)

async def diagnose():
    """Step-by-step diagnosis"""
    print("="*80)
    print("HYBRID RETRIEVAL DIAGNOSIS")
    print("="*80)
    
    faqs = load_faqs()
    print(f"\n✓ Loaded {len(faqs)} FAQs")
    
    # Ensure IDs are set (required for merge logic)
    _ensure_faq_ids(faqs)
    print(f"✓ Ensured FAQ IDs (first FAQ id: {faqs[0].get('id', 'MISSING')})")
    
    # Step 1: Prepare embeddings
    print("\n[STEP 1] Preparing embeddings...")
    await prepare_embeddings(faqs)
    print(f"  embed_ready: {state['embed_ready']}")
    print(f"  embeddings loaded: {len([e for e in state['embeddings'] if e is not None])}/{len(state['embeddings'])}")
    
    # Step 2: Test query that's failing
    query = "Tell me about NET exam"
    print(f"\n[STEP 2] Testing query: '{query}'")
    
    # Test keyword retrieval
    print("\n  [2a] Keyword retrieval...")
    kw_results = keyword_retrieve(query, faqs, top_k=3)
    print(f"       Results: {len(kw_results)}")
    for r in kw_results:
        print(f"       - {r['question'][:60]} (score: {r.get('_score', 0)})")
    kw_top = kw_results[0].get('_score', 0) if kw_results else 0
    print(f"       kw_top score: {kw_top}")
    
    # Test semantic retrieval alone
    print("\n  [2b] Semantic retrieval (called alone)...")
    sem_results = await semantic_retrieve(query, faqs, top_k=3)
    print(f"       Results: {len(sem_results)}")
    for r in sem_results:
        print(f"       - {r['question'][:60]} (sem_score: {r.get('_sem_score', 0):.4f})")
    
    # Test hybrid retrieval
    print("\n  [2c] Hybrid retrieval (called through hybrid_retrieve)...")
    hybrid_results = await hybrid_retrieve(query, faqs, top_k=3)
    print(f"       Results: {len(hybrid_results)}")
    for r in hybrid_results:
        print(f"       - {r['question'][:60]} (score: {r.get('_score', 0)})")
    
    # Step 3: Check state during hybrid call
    print("\n[STEP 3] Debugging hybrid_retrieve flow...")
    print(f"  ENABLE_SEMANTIC: True") # hardcoded
    print(f"  KEYWORD_ONLY_THRESHOLD: 6")
    print(f"  kw_top >= KEYWORD_ONLY_THRESHOLD: {kw_top >= 6}")
    print(f"  not kw: {not kw_results}")
    print(f"  Decision path: {'keyword_only' if kw_top >= 6 else 'merge' if kw_results else 'semantic_fallback'}")
    
    # Step 4: Test if the issue is in semantic_retrieve when called from hybrid
    print("\n[STEP 4] Direct call simulation...")
    print(f"  state['embed_ready']: {state['embed_ready']}")
    print(f"  state['embeddings'] length: {len(state['embeddings'])}")
    print(f"  Check: not state['embed_ready'] or not state['embeddings']:")
    print(f"         {not state['embed_ready']} or {not state['embeddings']}")
    print(f"         Result: {not state['embed_ready'] or not state['embeddings']}")
    
    if not state["embed_ready"] or not state["embeddings"]:
        print("  ⚠️  Would return empty list in semantic_retrieve!")
    else:
        print("  ✓ Should work in semantic_retrieve")

if __name__ == "__main__":
    asyncio.run(diagnose())
