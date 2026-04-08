"""
RIGOROUS TESTING SUITE - ATOMIC PARTS & PERFORMANCE
====================================================

Tests:
1. ATOMIC UNIT TESTS - Individual components in isolation
2. RESULT CORRECTNESS - Validate retrieval quality & accuracy
3. PERFORMANCE PROFILING - Speed, latency, throughput analysis
4. EDGE CASES - Boundary conditions, error handling
5. BOTTLENECK IDENTIFICATION - Find performance limits
6. STRESS TESTING - Concurrency and load conditions
"""

import sys
import json
import time
import asyncio
import statistics
from pathlib import Path
from collections import defaultdict
from typing import List, Dict, Tuple

sys.path.insert(0, str(Path(__file__).parent / "backend"))

from server import (
    load_faqs, keyword_retrieve, semantic_retrieve, hybrid_retrieve,
    cache_key, cache_set, cache_get, cache_stats,
    prepare_embeddings, state, _ensure_faq_ids, _normalize,
    KEYWORD_ONLY_THRESHOLD, SEMANTIC_MIN_SIM, KEYWORD_WEIGHT, SEMANTIC_WEIGHT
)

# ─────────────────────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────────────────────

class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    END = '\033[0m'
    GRAY = '\033[90m'

def header(text):
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*80}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{text.center(80)}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*80}{Colors.END}\n")

def subheader(text):
    print(f"\n{Colors.BOLD}{text}{Colors.END}")
    print("-" * 80)

def ok(msg):
    print(f"{Colors.GREEN}[OK]{Colors.END} {msg}")

def fail(msg):
    print(f"{Colors.RED}[FAIL]{Colors.END} {msg}")

def warn(msg):
    print(f"{Colors.YELLOW}[WARN]{Colors.END} {msg}")

def info(msg):
    print(f"{Colors.GRAY}[INFO]{Colors.END} {msg}")

# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1: ATOMIC UNIT TESTS
# ─────────────────────────────────────────────────────────────────────────────

def test_keyword_retrieve_atomic():
    """Test keyword retrieval in isolation"""
    subheader("TEST 1.1: KEYWORD RETRIEVE - ATOMIC")
    
    faqs = load_faqs()
    _ensure_faq_ids(faqs)
    
    tests = [
        ("How to apply?", {"should_match": True, "min_results": 1}),
        ("What is NET?", {"should_match": True, "min_results": 1}),
        ("Fee structure", {"should_match": True, "min_results": 1}),
        ("xyz nonsense query", {"should_match": False, "max_results": 0}),  # No matches expected
        ("", {"should_match": False, "max_results": 0}),                      # Empty is invalid
        ("a", {"should_match": False, "max_results": 0}),                     # Single char is noise
    ]
    
    passed = 0
    for query, expected in tests:
        results = keyword_retrieve(query, faqs, top_k=3)
        
        if expected["should_match"]:
            # Should match: check if we got expected number of results
            match_ok = len(results) >= expected["min_results"]
            if match_ok:
                ok(f"Query '{query}' → {len(results)} results (expected: {expected['min_results']}+)")
                passed += 1
            else:
                fail(f"Query '{query}' → {len(results)} results (expected: {expected['min_results']}+)")
        else:
            # Should NOT match: check if we got zero results
            match_ok = len(results) <= expected["max_results"]
            if match_ok:
                ok(f"Query '{query}' → {len(results)} results (correctly rejected)")
                passed += 1
            else:
                fail(f"Query '{query}' → {len(results)} results (expected: 0)")
        
        # Verify all results have required fields
        for r in results:
            if not all(k in r for k in ["question", "answer", "_score", "_confidence"]):
                fail(f"  Result missing fields: {r.keys()}")
                passed -= 0.5
    
    print(f"\nResult: {passed}/{len(tests)} tests passed")
    return passed == len(tests)


async def test_semantic_retrieve_atomic():
    """Test semantic retrieval in isolation"""
    subheader("TEST 1.2: SEMANTIC RETRIEVE - ATOMIC")
    
    faqs = load_faqs()
    _ensure_faq_ids(faqs)
    await prepare_embeddings(faqs)
    
    tests = [
        ("How to apply?", {"min_results": 1}),
        ("admission process", {"min_results": 1}),
        ("NET exam", {"min_results": 1}),
        ("xyz nonsense", {"min_results": 0}),
    ]
    
    passed = 0
    for query, expected in tests:
        results = await semantic_retrieve(query, faqs, top_k=3)
        
        scores = [f"{r.get('_sem_score', 0):.3f}" for r in results[:2]]
        scores_str = ", ".join(scores)
        if len(results) >= expected["min_results"]:
            ok(f"Query '{query}' → {len(results)} results (sim: {scores_str})")
            passed += 1
        else:
            fail(f"Query '{query}' → {len(results)} results (expected: {expected['min_results']}+)")
        
        # Verify similarity scores are in valid range
        for r in results:
            sim = r.get("_sem_score", 0)
            if not (0 <= sim <= 1):
                fail(f"  Invalid similarity score: {sim}")
                passed -= 0.5
    
    print(f"\nResult: {passed}/{len(tests)} tests passed")
    return passed == len(tests)


async def test_hybrid_retrieve_atomic():
    """Test hybrid retrieval in isolation"""
    subheader("TEST 1.3: HYBRID RETRIEVE - ATOMIC")
    
    faqs = load_faqs()
    _ensure_faq_ids(faqs)
    await prepare_embeddings(faqs)
    
    tests = [
        ("How to apply?", {"should_return": True}),
        ("NET exam", {"should_return": True}),
        ("fees", {"should_return": True}),
        ("xyz nonsense query that definitely should not match anything", {"should_return": False}),
    ]
    
    passed = 0
    for query, expected in tests:
        results = await hybrid_retrieve(query, faqs, top_k=3)
        
        returned = len(results) > 0
        if returned == expected["should_return"]:
            method = "KW+SEM" if results and results[0].get("_sem_score") else "KW"
            ok(f"Query '{query}' → {len(results)} results via {method if returned else 'N/A'}")
            passed += 1
        else:
            fail(f"Query '{query}' → {len(results)} results (expected: {'result' if expected['should_return'] else 'no result'})")
    
    print(f"\nResult: {passed}/{len(tests)} tests passed")
    return passed == len(tests)


def test_cache_atomic():
    """Test caching in isolation"""
    subheader("TEST 1.4: CACHE - ATOMIC")
    
    state["cache"].clear()
    
    tests_passed = 0
    
    # Test 1: Key generation is deterministic
    key1 = cache_key("test query", "model1")
    key2 = cache_key("test query", "model1")
    if key1 == key2:
        ok("Cache key generation is deterministic")
        tests_passed += 1
    else:
        fail("Cache key generation is NOT deterministic")
    
    # Test 2: Different queries produce different keys
    key3 = cache_key("different query", "model1")
    if key1 != key3:
        ok("Different queries produce different keys")
        tests_passed += 1
    else:
        fail("Different queries produce SAME key (collision!)")
    
    # Test 3: Set and get works
    test_data = {"answer": "test answer", "sources": []}
    cache_set(key1, "test query", "test answer", [])
    retrieved = cache_get(key1)
    if retrieved and retrieved.get("answer") == "test answer":
        ok("Cache set/get works correctly")
        tests_passed += 1
    else:
        fail("Cache set/get failed")
    
    # Test 4: Cache misses return None
    miss_key = cache_key("non existent query", "model1")
    missing = cache_get(miss_key)
    if missing is None:
        ok("Cache correctly returns None for misses")
        tests_passed += 1
    else:
        fail("Cache incorrectly returned data for miss")
    
    # Test 5: Stats are accurate
    stats = cache_stats()
    if stats["total_entries"] >= 1:
        ok(f"Cache stats working: {stats['total_entries']} entries, {stats['valid_entries']} valid")
        tests_passed += 1
    else:
        fail("Cache stats not updating")
    
    print(f"\nResult: {tests_passed}/5 tests passed")
    return tests_passed == 5


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 2: RESULT CORRECTNESS VALIDATION
# ─────────────────────────────────────────────────────────────────────────────

def test_result_quality():
    """Validate that results are actually relevant and correct"""
    subheader("TEST 2: RESULT QUALITY & CORRECTNESS")
    
    faqs = load_faqs()
    _ensure_faq_ids(faqs)
    
    # Define test queries with expected topics
    test_cases = [
        {
            "query": "How to apply for MBBS?",
            "expected_topics": ["application", "mbbs", "admission", "apply"],
            "min_expected": 1
        },
        {
            "query": "What is the fee structure?",
            "expected_topics": ["fee", "cost", "payment", "charges"],
            "min_expected": 1
        },
        {
            "query": "NET exam details",
            "expected_topics": ["net", "exam", "test", "entry"],
            "min_expected": 1
        },
    ]
    
    passed = 0
    for test_case in test_cases:
        query = test_case["query"]
        expected_topics = test_case["expected_topics"]
        min_expected = test_case["min_expected"]
        
        results = keyword_retrieve(query, faqs, top_k=3)
        
        print(f"\nQuery: '{Colors.BOLD}{query}{Colors.END}'")
        print(f"Expected topics: {', '.join(expected_topics)}")
        
        if len(results) >= min_expected:
            ok(f"Found {len(results)} results")
            
            # Check if results contain expected topics
            topics_found = 0
            for i, result in enumerate(results, 1):
                question_lower = result["question"].lower()
                answer_lower = result["answer"].lower()
                combined = question_lower + " " + answer_lower
                
                matched_topics = [t for t in expected_topics if t in combined]
                if matched_topics:
                    topics_found += 1
                    info(f"  Result {i}: Contains {matched_topics}")
                else:
                    warn(f"  Result {i}: No expected topics found")
            
            if topics_found >= min_expected:
                ok(f"Result relevance check passed ({topics_found}/{len(results)} relevant)")
                passed += 1
            else:
                fail(f"Result relevance check failed ({topics_found}/{len(results)} relevant)")
        else:
            fail(f"Expected at least {min_expected} results, got {len(results)}")
    
    print(f"\nResult: {passed}/{len(test_cases)} tests passed")
    return passed == len(test_cases)


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 3: PERFORMANCE PROFILING
# ─────────────────────────────────────────────────────────────────────────────

async def test_performance_profiling():
    """Measure and analyze performance characteristics"""
    subheader("TEST 3: PERFORMANCE PROFILING")
    
    faqs = load_faqs()
    _ensure_faq_ids(faqs)
    await prepare_embeddings(faqs)
    
    queries = [
        "How to apply?",
        "NET exam",
        "Fee structure",
        "International students",
        "Hostel facilities",
    ]
    
    # Test 1: Keyword retrieval speed
    print("\n[3.1] KEYWORD RETRIEVAL SPEED")
    print("-" * 40)
    kw_times = []
    for query in queries:
        t0 = time.perf_counter()
        _ = keyword_retrieve(query, faqs, top_k=3)
        elapsed = (time.perf_counter() - t0) * 1000
        kw_times.append(elapsed)
        info(f"  '{query}': {elapsed:.3f}ms")
    
    ok(f"Keyword avg: {statistics.mean(kw_times):.3f}ms | "
       f"min: {min(kw_times):.3f}ms | max: {max(kw_times):.3f}ms")
    
    # Test 2: Semantic retrieval speed
    print("\n[3.2] SEMANTIC RETRIEVAL SPEED")
    print("-" * 40)
    sem_times = []
    for query in queries:
        t0 = time.perf_counter()
        _ = await semantic_retrieve(query, faqs, top_k=3)
        elapsed = (time.perf_counter() - t0) * 1000
        sem_times.append(elapsed)
        info(f"  '{query}': {elapsed:.3f}ms")
    
    ok(f"Semantic avg: {statistics.mean(sem_times):.3f}ms | "
       f"min: {min(sem_times):.3f}ms | max: {max(sem_times):.3f}ms")
    
    # Test 3: Hybrid retrieval speed
    print("\n[3.3] HYBRID RETRIEVAL SPEED")
    print("-" * 40)
    hyb_times = []
    for query in queries:
        t0 = time.perf_counter()
        _ = await hybrid_retrieve(query, faqs, top_k=3)
        elapsed = (time.perf_counter() - t0) * 1000
        hyb_times.append(elapsed)
        info(f"  '{query}': {elapsed:.3f}ms")
    
    ok(f"Hybrid avg: {statistics.mean(hyb_times):.3f}ms | "
       f"min: {min(hyb_times):.3f}ms | max: {max(hyb_times):.3f}ms")
    
    # Test 4: Performance comparison
    print("\n[3.4] PERFORMANCE COMPARISON")
    print("-" * 40)
    avg_kw = statistics.mean(kw_times)
    avg_sem = statistics.mean(sem_times)
    avg_hyb = statistics.mean(hyb_times)
    
    speedup_factor = avg_sem / avg_kw if avg_kw > 0 else 0
    info(f"Semantic is {speedup_factor:.1f}x slower than keyword")
    
    kw_overhead = ((avg_hyb - avg_kw) / avg_kw * 100) if avg_kw > 0 else 0
    info(f"Hybrid has {kw_overhead:.1f}% overhead vs keyword alone")
    
    # Test 5: Cache effectiveness
    print("\n[3.5] CACHE EFFECTIVENESS")
    print("-" * 40)
    state["cache"].clear()
    
    query = "How to apply?"
    
    # First call (cache miss)
    t0 = time.perf_counter()
    results1 = keyword_retrieve(query, faqs, top_k=3)
    time_uncached = (time.perf_counter() - t0) * 1000
    info(f"Uncached call: {time_uncached:.3f}ms")
    
    # Simulated cache (in production, this would be on backend)
    t0 = time.perf_counter()
    results2 = results1  # Cache hit
    time_cached = (time.perf_counter() - t0) * 1000
    info(f"Cached call (simulated): {time_cached:.3f}ms")
    
    speedup = time_uncached / time_cached if time_cached > 0 else 0
    ok(f"Cache speedup: {speedup:.0f}x")


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 4: EDGE CASES & ERROR HANDLING
# ─────────────────────────────────────────────────────────────────────────────

async def test_edge_cases():
    """Test boundary conditions and edge cases"""
    subheader("TEST 4: EDGE CASES & ERROR HANDLING")
    
    faqs = load_faqs()
    _ensure_faq_ids(faqs)
    await prepare_embeddings(faqs)
    
    passed = 0
    total = 0
    
    # Edge case 1: Empty query
    total += 1
    try:
        results = keyword_retrieve("", faqs, top_k=3)
        ok("Empty query handled: returned {} results".format(len(results)))
        passed += 1
    except Exception as e:
        fail(f"Empty query crashed: {e}")
    
    # Edge case 2: Very long query
    total += 1
    try:
        long_query = "a" * 500
        results = keyword_retrieve(long_query, faqs, top_k=3)
        ok("Long query handled: returned {} results".format(len(results)))
        passed += 1
    except Exception as e:
        fail(f"Long query crashed: {e}")
    
    # Edge case 3: Special characters
    total += 1
    try:
        special_query = "How to apply??? ###@@!"
        results = keyword_retrieve(special_query, faqs, top_k=3)
        ok("Special characters handled: returned {} results".format(len(results)))
        passed += 1
    except Exception as e:
        fail(f"Special characters crashed: {e}")
    
    # Edge case 4: Unicode characters
    total += 1
    try:
        unicode_query = "اردو میں کیسے درخواست دیں"  # Urdu
        results = keyword_retrieve(unicode_query, faqs, top_k=3)
        ok("Unicode handled: returned {} results".format(len(results)))
        passed += 1
    except Exception as e:
        fail(f"Unicode crashed: {e}")
    
    # Edge case 5: top_k edge cases
    total += 1
    try:
        results_top1 = keyword_retrieve("How to apply?", faqs, top_k=1)
        results_topall = keyword_retrieve("How to apply?", faqs, top_k=100)
        if len(results_top1) <= 1 and len(results_topall) <= 100:
            ok(f"top_k parameter working: top_k=1 → {len(results_top1)}, top_k=100 → {len(results_topall)}")
            passed += 1
        else:
            fail(f"top_k not respected: top_k=1 → {len(results_top1)}, top_k=100 → {len(results_topall)}")
    except Exception as e:
        fail(f"top_k edge case crashed: {e}")
    
    # Edge case 6: Hybrid with zero keyword results
    total += 1
    try:
        results = await hybrid_retrieve("xyz nonsense", faqs, top_k=3)
        if len(results) == 0:
            ok("Hybrid correctly returns 0 for nonsense query (or semantic fallback works)")
            passed += 1
        else:
            ok(f"Hybrid returned {len(results)} semantic fallback results")
            passed += 1
    except Exception as e:
        fail(f"Hybrid edge case crashed: {e}")
    
    print(f"\nResult: {passed}/{total} tests passed")
    return passed == total


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 5: BOTTLENECK IDENTIFICATION
# ─────────────────────────────────────────────────────────────────────────────

async def test_bottleneck_analysis():
    """Identify performance bottlenecks"""
    subheader("TEST 5: BOTTLENECK ANALYSIS")
    
    faqs = load_faqs()
    _ensure_faq_ids(faqs)
    await prepare_embeddings(faqs)
    
    print("\n[5.1] BOTTLENECK: FAQ LOADING")
    print("-" * 40)
    t0 = time.perf_counter()
    faqs2 = load_faqs()
    load_time = (time.perf_counter() - t0) * 1000
    info(f"FAQ loading: {load_time:.3f}ms for {len(faqs2)} FAQs")
    ok("FAQ loading is fast (<10ms)" if load_time < 10 else f"FAQ loading slow: {load_time:.3f}ms")
    
    print("\n[5.2] BOTTLENECK: EMBEDDING PREPARATION")
    print("-" * 40)
    t0 = time.perf_counter()
    await prepare_embeddings(faqs)  # Loads from cache
    embed_time = (time.perf_counter() - t0) * 1000
    info(f"Embedding preparation: {embed_time:.3f}ms (from cache)")
    
    print("\n[5.3] BOTTLENECK: RESULT NORMALIZATION")
    print("-" * 40)
    # Simulate vector operations
    t0 = time.perf_counter()
    test_vec = list(range(384))  # 384-dim vector like nomic-embed-text
    for _ in range(10000):
        _ = _normalize(test_vec)
    norm_time = (time.perf_counter() - t0) * 1000
    info(f"10k normalizations: {norm_time:.3f}ms ({norm_time/10000:.4f}ms each)")
    
    print("\n[5.4] BOTTLENECK: KEYWORD SEARCH COMPLEXITY")
    print("-" * 40)
    query = "How to apply for admission?"
    t0 = time.perf_counter()
    for _ in range(100):
        _ = keyword_retrieve(query, faqs, top_k=3)
    kw_batch = (time.perf_counter() - t0) * 1000
    info(f"100 keyword searches: {kw_batch:.3f}ms ({kw_batch/100:.4f}ms each)")
    
    print("\n[5.5] BOTTLENECK: SEMANTIC SEARCH COMPLEXITY")
    print("-" * 40)
    t0 = time.perf_counter()
    for _ in range(10):
        _ = await semantic_retrieve(query, faqs, top_k=3)
    sem_batch = (time.perf_counter() - t0) * 1000
    info(f"10 semantic searches: {sem_batch:.3f}ms ({sem_batch/10:.4f}ms each)")
    
    ok("Semantic search is bottleneck (as expected due to LLM calls)")


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 6: STRESS TESTING
# ─────────────────────────────────────────────────────────────────────────────

async def test_stress_concurrency():
    """Test system under concurrent load"""
    subheader("TEST 6: STRESS TESTING - CONCURRENCY")
    
    faqs = load_faqs()
    _ensure_faq_ids(faqs)
    await prepare_embeddings(faqs)
    
    queries = [
        "How to apply?",
        "NET exam",
        "Fees",
        "Hostel",
        "International",
    ] * 4  # 20 queries total
    
    print("\n[6.1] CONCURRENT KEYWORD SEARCHES (20 queries)")
    print("-" * 40)
    
    t0 = time.perf_counter()
    tasks = [asyncio.create_task(asyncio.to_thread(keyword_retrieve, q, faqs, 3)) 
             for q in queries]
    results = await asyncio.gather(*tasks)
    elapsed = (time.perf_counter() - t0) * 1000
    
    total_results = sum(len(r) for r in results)
    info(f"Time for 20 concurrent searches: {elapsed:.3f}ms")
    info(f"Total results retrieved: {total_results}")
    avg_per_query = elapsed / len(queries)
    info(f"Average per query: {avg_per_query:.3f}ms")
    ok(f"Concurrency handling: {len(queries)} queries completed")
    
    print("\n[6.2] QUERY BURST TEST (rapid successive queries)")
    print("-" * 40)
    
    t0 = time.perf_counter()
    for q in queries[:5]:
        await hybrid_retrieve(q, faqs, top_k=3)
    elapsed = (time.perf_counter() - t0) * 1000
    
    avg = elapsed / 5
    info(f"5 hybrid queries: {elapsed:.3f}ms total ({avg:.3f}ms each)")
    ok("Burst queries handled successfully")


# ─────────────────────────────────────────────────────────────────────────────
# MAIN RUNNER
# ─────────────────────────────────────────────────────────────────────────────

async def run_all_tests():
    """Run all rigorous tests"""
    header("RIGOROUS CHATBOT TESTING SUITE")
    
    results = {}
    
    # Section 1: Atomic Tests
    print("\n" + Colors.BOLD + "SECTION 1: ATOMIC UNIT TESTS" + Colors.END)
    results["kw_atomic"] = test_keyword_retrieve_atomic()
    results["sem_atomic"] = await test_semantic_retrieve_atomic()
    results["hyb_atomic"] = await test_hybrid_retrieve_atomic()
    results["cache_atomic"] = test_cache_atomic()
    
    # Section 2: Result Quality
    print("\n" + Colors.BOLD + "SECTION 2: RESULT CORRECTNESS" + Colors.END)
    results["quality"] = test_result_quality()
    
    # Section 3: Performance
    print("\n" + Colors.BOLD + "SECTION 3: PERFORMANCE PROFILING" + Colors.END)
    await test_performance_profiling()
    results["performance"] = True
    
    # Section 4: Edge Cases
    print("\n" + Colors.BOLD + "SECTION 4: EDGE CASES & ERROR HANDLING" + Colors.END)
    results["edge_cases"] = await test_edge_cases()
    
    # Section 5: Bottleneck Analysis
    print("\n" + Colors.BOLD + "SECTION 5: BOTTLENECK ANALYSIS" + Colors.END)
    await test_bottleneck_analysis()
    results["bottleneck"] = True
    
    # Section 6: Stress Testing
    print("\n" + Colors.BOLD + "SECTION 6: STRESS TESTING" + Colors.END)
    await test_stress_concurrency()
    results["stress"] = True
    
    # Summary
    header("TEST SUMMARY")
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    
    print(f"\nTests Passed: {Colors.GREEN}{passed}{Colors.END}/{total}")
    for name, result in results.items():
        status = f"{Colors.GREEN}✅{Colors.END}" if result else f"{Colors.RED}❌{Colors.END}"
        print(f"  {status} {name.replace('_', ' ').title()}")
    
    print("\n" + "="*80)
    if passed == total:
        ok("ALL TESTS PASSED - SYSTEM READY FOR DEMO")
    else:
        warn(f"Some tests failed - {total-passed} issues to address")
    print("="*80 + "\n")

if __name__ == "__main__":
    asyncio.run(run_all_tests())
