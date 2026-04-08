"""
API Integration Tests
=====================
Tests the actual FastAPI endpoints
Requires: server.py running on localhost:8000
"""

import asyncio
import json
import aiohttp
import time
from typing import Dict, Any

API_URL = "http://localhost:8000"

# Test cases
TEST_CASES = [
    {
        "question": "How to apply for UG admission?",
        "category": "admission",
        "expect_sources": True
    },
    {
        "question": "What is NET exam?",
        "category": "exam",
        "expect_sources": True
    },
    {
        "question": "Fee structure at NUST",
        "category": "fees",
        "expect_sources": True
    },
    {
        "question": "Hostel facilities",
        "category": "campus",
        "expect_sources": True
    },
    {
        "question": "What's the weather today?",
        "category": "out_of_domain",
        "expect_sources": False
    },
]


class APITester:
    def __init__(self):
        self.results = []
        self.session = None
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, *args):
        await self.session.close()
    
    async def test_health(self):
        """Test /health endpoint"""
        print("\n" + "="*80)
        print("TEST: HEALTH ENDPOINT")
        print("="*80)
        
        try:
            async with self.session.get(f"{API_URL}/health") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    print(f"✅ Status: {resp.status}")
                    print(f"   FAQs loaded: {data.get('faqs_loaded')}")
                    print(f"   Ollama: {data.get('ollama')}")
                    print(f"   Cache entries: {data.get('cache', {}).get('valid_entries')}")
                    print(f"   Queue size: {data.get('queue_size')}")
                    return data
                else:
                    print(f"❌ Status: {resp.status}")
                    return None
        except Exception as e:
            print(f"❌ Connection failed: {e}")
            return None
    
    async def test_models(self):
        """Test /models endpoint"""
        print("\n" + "="*80)
        print("TEST: MODELS ENDPOINT")
        print("="*80)
        
        try:
            async with self.session.get(f"{API_URL}/models") as resp:
                if resp.status == 200:
                    data = await resp.json()
                    print(f"✅ Available models:")
                    for model in data.get('models', [])[:5]:
                        print(f"   - {model}")
                    if len(data.get('models', [])) > 5:
                        print(f"   ... and {len(data.get('models', [])) - 5} more")
                    return data
                else:
                    print(f"❌ Status: {resp.status}")
                    return None
        except Exception as e:
            print(f"❌ Connection failed: {e}")
            return None
    
    async def test_ask_endpoint(self):
        """Test /ask endpoint (non-streaming)"""
        print("\n" + "="*80)
        print("TEST: /ASK ENDPOINT (NON-STREAMING)")
        print("="*80)
        
        test_q = TEST_CASES[0]
        question = test_q["question"]
        
        payload = {
            "question": question,
            "model": "tinyllama",
            "stream": False
        }
        
        try:
            print(f"\n📝 Question: {question}")
            
            t0 = time.time()
            async with self.session.post(f"{API_URL}/ask", json=payload, timeout=aiohttp.ClientTimeout(total=180)) as resp:
                elapsed = time.time() - t0
                
                if resp.status == 200:
                    data = await resp.json()
                    print(f"✅ Status: {resp.status}")
                    print(f"   Latency: {elapsed:.2f}s ({data.get('latency_ms')}ms from server)")
                    print(f"   Model: {data.get('model')}")
                    print(f"   Cached: {data.get('cached')}")
                    print(f"   Sources: {len(data.get('sources', []))}")
                    print(f"\n📄 Answer:")
                    answer = data.get('answer', '')
                    if len(answer) > 200:
                        print(f"   {answer[:200]}...")
                    else:
                        print(f"   {answer}")
                    
                    if data.get('sources'):
                        print(f"\n📚 Sources:")
                        for i, src in enumerate(data.get('sources', []), 1):
                            print(f"   {i}. [{src.get('confidence')}%] {src.get('question')[:60]}")
                    
                    return data
                else:
                    print(f"❌ Status: {resp.status}")
                    text = await resp.text()
                    print(f"   Error: {text[:200]}")
                    return None
        except asyncio.TimeoutError:
            print(f"❌ Request timed out (>180s)")
            return None
        except Exception as e:
            print(f"❌ Error: {e}")
            return None
    
    async def test_streaming_endpoint(self):
        """Test /ask/stream endpoint"""
        print("\n" + "="*80)
        print("TEST: /ASK/STREAM ENDPOINT")
        print("="*80)
        
        test_q = TEST_CASES[1]
        question = test_q["question"]
        
        payload = {
            "question": question,
            "model": "tinyllama",
            "stream": True
        }
        
        try:
            print(f"\n📝 Question: {question}")
            
            t0 = time.time()
            full_answer = ""
            sources = []
            token_count = 0
            
            async with self.session.post(f"{API_URL}/ask/stream", json=payload, timeout=aiohttp.ClientTimeout(total=180)) as resp:
                if resp.status == 200:
                    print(f"✅ Streaming started")
                    
                    async for line in resp.content:
                        line_str = line.decode('utf-8').strip()
                        if line_str.startswith('data: '):
                            try:
                                chunk = json.loads(line_str[6:])
                                if chunk.get('token'):
                                    full_answer += chunk['token']
                                    token_count += 1
                                if chunk.get('done'):
                                    sources = chunk.get('sources', [])
                            except:
                                pass
                    
                    elapsed = time.time() - t0
                    print(f"   Streaming completed in {elapsed:.2f}s")
                    print(f"   Tokens streamed: {token_count}")
                    print(f"   Final answer length: {len(full_answer)} chars")
                    print(f"   Sources received: {len(sources)}")
                    print(f"\n📄 Answer (first 150 chars):")
                    print(f"   {full_answer[:150]}...")
                    
                    return {"answer": full_answer, "sources": sources}
                else:
                    print(f"❌ Status: {resp.status}")
                    return None
        except asyncio.TimeoutError:
            print(f"❌ Request timed out (>180s)")
            return None
        except Exception as e:
            print(f"❌ Error: {e}")
            return None
    
    async def test_cache(self):
        """Test cache on repeated queries"""
        print("\n" + "="*80)
        print("TEST: CACHE FUNCTIONALITY")
        print("="*80)
        
        question = "How many times have I asked this?"
        payload = {"question": question, "model": "tinyllama"}
        
        try:
            # First request - not cached
            print(f"\n📝 Question: {question}")
            print(f"   (Request 1 - should NOT be cached)")
            
            t1_start = time.time()
            async with self.session.post(f"{API_URL}/ask", json=payload, timeout=aiohttp.ClientTimeout(total=180)) as resp:
                first_data = await resp.json() if resp.status == 200 else None
                t1_elapsed = time.time() - t1_start
            
            if first_data:
                print(f"   ✅ Time: {t1_elapsed:.2f}s")
                print(f"   ✅ Cached: {first_data.get('cached')}")
            
            # Small delay
            await asyncio.sleep(1)
            
            # Second request - should be cached
            print(f"   (Request 2 - should be CACHED)")
            
            t2_start = time.time()
            async with self.session.post(f"{API_URL}/ask", json=payload, timeout=aiohttp.ClientTimeout(total=180)) as resp:
                second_data = await resp.json() if resp.status == 200 else None
                t2_elapsed = time.time() - t2_start
            
            if second_data:
                print(f"   ✅ Time: {t2_elapsed:.2f}s")
                print(f"   ✅ Cached: {second_data.get('cached')}")
                
                if second_data.get('cached'):
                    speedup = t1_elapsed / max(t2_elapsed, 0.001)
                    print(f"\n   🚀 Speedup: {speedup:.1f}x faster on cache hit")
        
        except Exception as e:
            print(f"❌ Error: {e}")
    
    async def test_out_of_domain(self):
        """Test out-of-domain detection"""
        print("\n" + "="*80)
        print("TEST: OUT-OF-DOMAIN DETECTION")
        print("="*80)
        
        test_q = [q for q in TEST_CASES if q["category"] == "out_of_domain"][0]
        question = test_q["question"]
        
        payload = {"question": question, "model": "tinyllama"}
        
        try:
            print(f"\n📝 Question: {question}")
            print(f"   (Should result in out-of-domain response)")
            
            async with self.session.post(f"{API_URL}/ask", json=payload, timeout=aiohttp.ClientTimeout(total=180)) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    answer = data.get('answer', '')
                    sources = data.get('sources', [])
                    
                    print(f"   Answer: {answer[:100]}...")
                    print(f"   Sources: {len(sources)} (should be 0)")
                    
                    if len(sources) == 0:
                        print(f"   ✅ Correctly rejected out-of-domain question")
                    else:
                        print(f"   ⚠️  Found sources for out-of-domain question")
        
        except Exception as e:
            print(f"❌ Error: {e}")


async def main():
    print("\n")
    print("╔" + "="*78 + "╗")
    print("║" + "NUST CHATBOT - API INTEGRATION TESTS".center(78) + "║")
    print("║" + f"Server: {API_URL}".center(78) + "║")
    print("╚" + "="*78 + "╝")
    
    async with APITester() as tester:
        # Check health first
        health = await tester.test_health()
        if not health:
            print("\n❌ Server is not running. Start with: python backend/server.py")
            return
        
        # Run tests
        await tester.test_models()
        await tester.test_ask_endpoint()
        await tester.test_streaming_endpoint()
        await tester.test_cache()
        await tester.test_out_of_domain()
    
    print("\n" + "="*80)
    print("✅ API TESTS COMPLETED")
    print("="*80 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
