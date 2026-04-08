#!/usr/bin/env python3
"""Verify setup: Check that all data and dependencies are correct"""

import json
import sys

print("\n" + "="*80)
print("NUST FAQ CHATBOT - SETUP VERIFICATION")
print("="*80 + "\n")

# Check FAQ JSON
try:
    with open("nust_faqs.json", "r") as f:
        faqs = json.load(f)
    print(f"✅ nust_faqs.json: {len(faqs)} FAQs")
    print(f"   First FAQ: Q has {len(faqs[0]['question'])} chars")
    print(f"             A has {len(faqs[0]['answer'])} chars")
except Exception as e:
    print(f"❌ nust_faqs.json: {e}")
    sys.exit(1)

# Check dependencies
deps = [
    "sentence_transformers",
    "chromadb",
    "ollama",
    "dotenv"
]

print(f"\n📦 Checking Python dependencies...")
missing = []
for dep in deps:
    try:
        __import__(dep if dep != "dotenv" else "dotenv")
        print(f"   ✅ {dep}")
    except ImportError:
        print(f"   ❌ {dep} (not installed)")
        missing.append(dep)

if missing:
    print(f"\n❌ Install missing dependencies:")
    print(f"   pip install -r requirements.txt")
    sys.exit(1)

# Check files
import os
files = ["index.py", "chat.py", "requirements.txt", "nust_faqs.json"]
print(f"\n📁 Checking required files...")
for f in files:
    if os.path.exists(f):
        size = os.path.getsize(f)
        print(f"   ✅ {f} ({size:,} bytes)")
    else:
        print(f"   ❌ {f} (missing)")

print("\n" + "="*80)
print("✅ SETUP VERIFICATION COMPLETE")
print("="*80)
print("\nNext steps:")
print("  1. Ensure Ollama is running: ollama serve")
print("  2. Index FAQs: python index.py")
print("  3. Start chatbot: python chat.py")
print()
