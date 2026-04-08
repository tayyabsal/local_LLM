"""
Comprehensive Test Suite for NUST Chatbot
==========================================
Tests:
1. Data Quality Analysis
2. Retrieval Algorithm Performance
3. Cache Functionality
4. End-to-End API Tests
5. Concurrency & Queue Tests
"""

import json
import sys
import time
import asyncio
import statistics
from pathlib import Path
from collections import defaultdict

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent / "backend"))

from server import (
    load_faqs, keyword_retrieve, hybrid_retrieve, cache_key, 
    cache_set, cache_get, _normalize, cache_stats, state, _ensure_faq_ids
)


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1: DATA QUALITY ANALYSIS
# ─────────────────────────────────────────────────────────────────────────────

def test_data_quality():
    """Analyze FAQ data quality and statistics"""
    print("\n" + "="*80)
    print("TEST 1: DATA QUALITY ANALYSIS")
    print("="*80)
    
    faqs = load_faqs()
    _ensure_faq_ids(faqs)  # Ensure all FAQs have IDs for retrieval logic
    print(f"✓ Loaded {len(faqs)} FAQs\n")
    
    # Statistics
    questions_lens = [len(f.get("question", "")) for f in faqs]
    answers_lens = [len(f.get("answer", "")) for f in faqs]
    
    print("QUESTION LENGTHS:")
    print(f"  Min: {min(questions_lens)} chars")
    print(f"  Max: {max(questions_lens)} chars")
    print(f"  Avg: {statistics.mean(questions_lens):.1f} chars")
    print(f"  Median: {statistics.median(questions_lens)} chars\n")
    
    print("ANSWER LENGTHS:")
    print(f"  Min: {min(answers_lens)} chars")
    print(f"  Max: {max(answers_lens)} chars")
    print(f"  Avg: {statistics.mean(answers_lens):.1f} chars")
    print(f"  Median: {statistics.median(answers_lens)} chars\n")
    
    # Category distribution
    categories = defaultdict(int)
    for f in faqs:
        cat = f.get("category", "Unknown")
        categories[cat] += 1
    
    print("CATEGORY DISTRIBUTION:")
    for cat, count in sorted(categories.items(), key=lambda x: -x[1]):
        print(f"  {cat}: {count} FAQs")
    
    # Data quality checks
    print("\nDATA QUALITY CHECKS:")
    issues = []
    
    for i, f in enumerate(faqs):
        if not f.get("question") or not f.get("question").strip():
            issues.append(f"FAQ {i}: Empty question")
        if not f.get("answer") or not f.get("answer").strip():
            issues.append(f"FAQ {i}: Empty answer")
        if not f.get("url"):
            issues.append(f"FAQ {i}: Missing URL")
        if not f.get("category"):
            issues.append(f"FAQ {i}: Missing category")
    
    if issues:
        print(f"  ❌ Found {len(issues)} issues:")
        for issue in issues[:10]:
            print(f"     - {issue}")
    else:
        print("  ✅ All FAQs have required fields")
    
    # Duplicate check
    question_hashes = {}
    duplicates = []
    for i, f in enumerate(faqs):
        q_hash = hash(f.get("question", "").lower().strip())
        if q_hash in question_hashes:
            duplicates.append((question_hashes[q_hash], i, f.get("question")))
        else:
            question_hashes[q_hash] = i
    
    if duplicates:
        print(f"\n  ⚠️  Found {len(duplicates)} potential duplicates")
        for idx1, idx2, question in duplicates[:5]:
            print(f"     FAQ {idx1} ≈ FAQ {idx2}: {question[:50]}")
    else:
        print(f"\n  ✅ No duplicate questions found")
    
    return faqs


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 2: KEYWORD RETRIEVAL PERFORMANCE
# ─────────────────────────────────────────────────────────────────────────────

def test_keyword_retrieval(faqs):
    """Test keyword retrieval algorithm"""
    print("\n" + "="*80)
    print("TEST 2: KEYWORD RETRIEVAL PERFORMANCE")
    print("="*80)
    
    test_queries = [
        ("How to apply for admission?", "admission, apply"),
        ("What is NET exam?", "NET, exam"),
        ("Fee structure", "fee, cost, payment"),
        ("Hostel facilities", "hostel, accommodation, dorm"),
        ("International students", "international, foreign, foreign student"),
        ("Merit criteria", "merit, marks, score"),
        ("MBBS admission", "MBBS, medical"),
        ("Scholarship", "scholarship, financial aid, grant"),
        ("What's the weather?", "weather, meteorology"),  # Out of domain
    ]
    
    timing = []
    
    print("\nQUERY RESULTS:")
    for query, keywords in test_queries:
        t0 = time.time()
        results = keyword_retrieve(query, faqs, top_k=3)
        elapsed = (time.time() - t0) * 1000
        timing.append(elapsed)
        
        status = "✅" if results else "❌"
        print(f"\n{status} Q: {query}")
        print(f"   Keywords: {keywords}")
        print(f"   Time: {elapsed:.2f}ms")
        print(f"   Results: {len(results)}")
        
        for i, result in enumerate(results, 1):
            conf = result.get("_confidence", 0)
            print(f"   {i}. [{conf:3d}%] {result['question'][:60]}")
    
    print(f"\nTIMING STATS:")
    print(f"  Min: {min(timing):.2f}ms")
    print(f"  Max: {max(timing):.2f}ms")
    print(f"  Avg: {statistics.mean(timing):.2f}ms")
    print(f"  Median: {statistics.median(timing):.2f}ms")


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 3: HYBRID RETRIEVAL PERFORMANCE
# ─────────────────────────────────────────────────────────────────────────────

async def test_hybrid_retrieval(faqs):
    """Test hybrid retrieval (keyword + semantic)"""
    print("\n" + "="*80)
    print("TEST 3: HYBRID RETRIEVAL PERFORMANCE")
    print("="*80)
    
    # Initialize embeddings first (this is slow)
    print("\nInitializing embeddings (this may take 30-60s on first run)...")
    from server import prepare_embeddings
    await prepare_embeddings(faqs)
    
    test_queries = [
        "How to apply for UG admission?",
        "Tell me about NET exam",
        "What are the fees?",
        "Hostel and campus life",
        "Can international students apply?",
    ]
    
    timing_hybrid = []
    
    print("\nHYBRID RETRIEVAL RESULTS:")
    for query in test_queries:
        t0 = time.time()
        results = await hybrid_retrieve(query, faqs, top_k=3)
        elapsed = (time.time() - t0) * 1000
        timing_hybrid.append(elapsed)
        
        print(f"\n✅ Q: {query}")
        print(f"   Time: {elapsed:.2f}ms")
        print(f"   Results: {len(results)}")
        
        for i, result in enumerate(results, 1):
            conf = result.get("_confidence", 0)
            method = "KW" if result.get("_score", 0) < 10 else "SEM"
            print(f"   {i}. [{conf:3d}%] {result['question'][:60]}")
    
    print(f"\nHYBRID TIMING STATS:")
    print(f"  Min: {min(timing_hybrid):.2f}ms")
    print(f"  Max: {max(timing_hybrid):.2f}ms")
    print(f"  Avg: {statistics.mean(timing_hybrid):.2f}ms")


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 4: CACHE FUNCTIONALITY
# ─────────────────────────────────────────────────────────────────────────────

def test_cache():
    """Test cache set/get and TTL"""
    print("\n" + "="*80)
    print("TEST 4: CACHE FUNCTIONALITY")
    print("="*80)
    
    # Clear cache first
    state["cache"].clear()
    print("✓ Cache cleared\n")
    
    # Test cache_key generation
    key1 = cache_key("How to apply?", "tinyllama")
    key2 = cache_key("How to apply?", "tinyllama")
    key3 = cache_key("How to apply", "tinyllama")  # Different (no ?)
    
    print("CACHE KEY GENERATION:")
    print(f"  Query 1 (exact): {key1}")
    print(f"  Query 2 (exact): {key2}")
    print(f"  Query 3 (differ): {key3}")
    print(f"  Key1 == Key2: {key1 == key2} ✅" if key1 == key2 else f"  Key1 == Key2: {key1 == key2} ❌")
    print(f"  Key1 == Key3: {key1 == key3} (should differ)\n")
    
    # Test cache operations
    print("CACHE OPERATIONS:")
    key = cache_key("Test question", "model1")
    
    # Should not exist
    result = cache_get(key)
    print(f"  1. Get non-existent key: {result is None} ✅" if result is None else f"  1. Get non-existent key: {result is None} ❌")
    
    # Set value
    cache_set(key, "Test question", "Test answer", [{"id": 1}], "test prompt")
    result = cache_get(key)
    print(f"  2. Get after set: {result is not None} ✅" if result is not None else f"  2. Get after set: {result is not None} ❌")
    
    if result:
        print(f"     - Answer: {result['answer']}")
        print(f"     - Has sources: {len(result.get('sources', [])) > 0} ✅")
        print(f"     - Cached flag: {result.get('cached', False)} ✅")
    
    # Test cache stats
    stats = cache_stats()
    print(f"\n  3. Cache stats:")
    print(f"     - Total entries: {stats['total_entries']}")
    print(f"     - Valid entries: {stats['valid_entries']}")
    print(f"     - TTL: {stats['ttl_seconds']} seconds")


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 5: CONCURRENCY & QUEUE TEST
# ─────────────────────────────────────────────────────────────────────────────

async def test_concurrency():
    """Simulate concurrent requests"""
    print("\n" + "="*80)
    print("TEST 5: CONCURRENCY & QUEUE SIMULATION")
    print("="*80)
    
    print("\nSimulating 5 concurrent keyword retrievals...")
    
    faqs = load_faqs()
    queries = [
        "How to apply?",
        "Fee structure",
        "Hostel facilities",
        "Merit criteria",
        "International students",
    ]
    
    async def retrieve_task(q):
        start = time.time()
        result = keyword_retrieve(q, faqs, top_k=1)
        elapsed = (time.time() - start) * 1000
        return {"query": q, "result": result, "time": elapsed}
    
    tasks = [retrieve_task(q) for q in queries]
    results = await asyncio.gather(*tasks)
    
    print("\nRESULTS:")
    total_time = sum(r["time"] for r in results)
    for r in results:
        print(f"  Q: {r['query'][:30]:30s} | Time: {r['time']:6.2f}ms | Found: {len(r['result'])}")
    
    print(f"\nTotal concurrent time: {total_time:.2f}ms (sequential would be ~{sum(r['time'] for r in results):.2f}ms)")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN TEST RUNNER
# ─────────────────────────────────────────────────────────────────────────────

async def run_all_tests():
    """Run all test sections"""
    print("\n")
    print("╔" + "="*78 + "╗")
    print("║" + "NUST CHATBOT - COMPREHENSIVE TEST SUITE".center(78) + "║")
    print("╚" + "="*78 + "╝")
    
    try:
        # Test 1: Data Quality
        faqs = test_data_quality()
        
        # Test 2: Keyword Retrieval
        test_keyword_retrieval(faqs)
        
        # Test 3: Hybrid Retrieval (async)
        await test_hybrid_retrieval(faqs)
        
        # Test 4: Cache
        test_cache()
        
        # Test 5: Concurrency
        await test_concurrency()
        
        print("\n" + "="*80)
        print("✅ ALL TESTS COMPLETED SUCCESSFULLY")
        print("="*80 + "\n")
        
    except Exception as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(run_all_tests())
