#!/usr/bin/env python3
"""Debug the perfect pipeline to see what's happening"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

# Import components
from perfect_pipeline import PerfectKeywordMatcher

# Load FAQs
with open('nust_faqs.json') as f:
    faqs = json.load(f)

matcher = PerfectKeywordMatcher()

# Test tokenization
test_query = "How to apply for UG admission?"
print(f"Query: {test_query}")
print(f"Stopwords: {len(matcher.stop_words)}")

# Debug tokenization
tokens = matcher.tokenize(test_query)
print(f"Tokens after stopword removal: {tokens}")

expanded = matcher.expand_query(test_query)
print(f"Expanded query (with synonyms): {expanded}")

# Find matching FAQs
print(f"\nSearching through {len(faqs)} FAQs...")
scores = []
for i, faq in enumerate(faqs):
    score, terms = matcher.score_match(
        faq['question'],
        faq['answer'],
        expanded
    )
    if score > 0:
        scores.append((score, i, faq['question'], terms))

# Sort by score
scores.sort(reverse=True)

print(f"\nTop 5 matches:")
for score, idx, question, terms in scores[:5]:
    print(f"  {score:.2%} - {question[:60]}... (matched: {terms})")

if not scores:
    print("No matches found!")

# Show some FAQ examples
print(f"\nSample FAQs for reference:")
for i in range(3):
    print(f"  {i}: {faqs[i]['question']}")
