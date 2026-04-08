"""
Direct test of PerfectKeywordMatcher integrated in server.py
"""

import json
import sys
sys.path.insert(0, 'backend')

from server import keyword_retrieve

# Load FAQs
with open('nust_faqs.json') as f:
    faqs = json.load(f)

# Add IDs to FAQs
for i, faq in enumerate(faqs):
    faq['id'] = i

test_queries = [
    "How to apply for UG admission?",
    "What are NET fees?",
    "Can international students apply for MBBS?",
    "Tell me about hostel facilities",
    "What is MDCAT?",
    "Random xyz query that makes no sense",
]

print("\n" + "="*80)
print("PERFECT KEYWORD MATCHER - INTEGRATED TEST")
print("="*80 + "\n")

for query in test_queries:
    results = keyword_retrieve(query, faqs, top_k=1)
    
    print(f"Q: {query}")
    
    if results:
        r = results[0]
        print(f"Status: SUCCESS")
        print(f"Confidence: {r.get('_confidence', 0)}%")
        print(f"Matched Terms: {r.get('_matched_terms', [])}")
        print(f"Answer: {r['answer'][:150]}...")
    else:
        print(f"Status: NO_MATCH")
        print(f"Confidence: 0%")
    
    print("-" * 80 + "\n")
