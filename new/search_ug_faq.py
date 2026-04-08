import json

with open('nust_faqs.json') as f:
    faqs = json.load(f)

print("\nSearching for UG admission FAQs...\n")
print("="*80)

count = 0
for faq in faqs:
    category = faq.get('category', '')
    if 'UG' in category and count < 5:
        print("Q: {}".format(faq['question']))
        print("Category: {}".format(faq['category']))
        print("A: {}".format(faq['answer']))
        print("-"*80 + "\n")
        count += 1

if count == 0:
    print("No UG Admissions category FAQs found. Showing all categories:")
    categories = set(f.get('category', 'Unknown') for f in faqs)
    for cat in sorted(categories):
        print("  - {}".format(cat))
