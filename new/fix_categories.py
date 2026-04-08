"""
FAQ Category Migration Script
=============================
Fixes unbalanced category distribution
"""

import json

def infer_category(faq: dict) -> str:
    """Infer category based on FAQ content"""
    q = faq.get("question", "").lower()
    a = faq.get("answer", "").lower()
    text = q + " " + a
    
    # Check for MBBS program
    if any(word in text for word in ["mbbs", "medical", "nshs", "mdcat", "nums"]):
        return "MBBS Admissions"
    
    # Check for BSHND program
    if any(word in text for word in ["bshnd", "nutrition", "dietetics", "hnd"]):
        return "BSHND Admissions"
    
    # Check for UG Engineering/Computing (ICS, FSc, etc.)
    if any(word in text for word in ["ug ", "undergrad", "ics", "engineering", "computing", "bs computer", "undergraduate"]):
        return "UG Admissions"
    
    # Default
    return "General FAQs"


def migrate_categories():
    """Load, recategorize, and save FAQs"""
    print("Loading FAQs...")
    with open("nust_faqs.json", "r", encoding="utf-8") as f:
        faqs = json.load(f)
    
    print(f"\nBefore migration:")
    categories = {}
    for faq in faqs:
        cat = faq.get("category", "Unknown")
        categories[cat] = categories.get(cat, 0) + 1
    
    for cat, count in sorted(categories.items(), key=lambda x: -x[1]):
        print(f"  {cat}: {count}")
    
    # Recategorize
    print(f"\nRecategorizing {len(faqs)} FAQs...")
    changes = 0
    for faq in faqs:
        old_cat = faq.get("category", "Unknown")
        new_cat = infer_category(faq)
        if old_cat != new_cat:
            faq["category"] = new_cat
            changes += 1
            if changes <= 10:  # Show first 10 changes
                print(f"  {old_cat} → {new_cat}: {faq['question'][:50]}")
    
    print(f"\nChanged: {changes} FAQs")
    
    print(f"\nAfter migration:")
    categories = {}
    for faq in faqs:
        cat = faq.get("category", "Unknown")
        categories[cat] = categories.get(cat, 0) + 1
    
    for cat, count in sorted(categories.items(), key=lambda x: -x[1]):
        print(f"  {cat}: {count}")
    
    # Save
    print(f"\nSaving to nust_faqs.json...")
    with open("nust_faqs.json", "w", encoding="utf-8") as f:
        json.dump(faqs, f, indent=2, ensure_ascii=False)
    
    print("✅ Migration complete!")


if __name__ == "__main__":
    migrate_categories()
