#!/usr/bin/env python3
"""
Query system for: How to apply for UG admission?
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "backend"))
from server import load_faqs, keyword_retrieve, _ensure_faq_ids

faqs = load_faqs()
_ensure_faq_ids(faqs)

query = "How to apply for UG admission?"
results = keyword_retrieve(query, faqs, top_k=3)

print("\n" + "="*80)
print(f"QUERY: {query}")
print("="*80)
print(f"Found {len(results)} relevant FAQs\n")

for i, faq in enumerate(results, 1):
    print(f"Result {i}:")
    print(f"  Question: {faq['question']}")
    print(f"  Category: {faq['category']}")
    print(f"  Answer: {faq['answer']}\n")
