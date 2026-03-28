"""
NUST FAQ Scraper — Bootstrap Card Edition
==========================================
Debug revealed the exact structure:
  .card           → each FAQ wrapper
  .card-header    → contains the question (.btn-link)
  .card-body      → the answer text
  .collapsed      → still-closed items (aria-expanded="false")

Strategy: instead of clicking 72 items one by one (which causes
re-collapse race conditions), we use JavaScript to directly
show() all Bootstrap collapse panels instantly.

Install:
    pip install playwright
    playwright install chromium

Run:
    python nust_scraper.py
"""

import asyncio
import json
import logging
import re

from playwright.async_api import async_playwright, TimeoutError as PWTimeout

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("nust-scraper")

OUTPUT_FILE = "nust_faqs.json"

FAQ_PAGES = [
    {"url": "https://nust.edu.pk/faqs/",                               "category": "General FAQs"},
    {"url": "https://nust.edu.pk/faq-category/ug-admission/",          "category": "UG Admissions"},
    {"url": "https://nust.edu.pk/faq-category/mbbs-admissions-faqs/",  "category": "MBBS Admissions"},
    {"url": "https://nust.edu.pk/faq-category/bshnd-admissions-faqs/", "category": "BSHND Admissions"},
]

# Check for pagination — the /faqs/ archive has page/2/, page/3/ etc.
PAGINATED_BASE = [
    ("https://nust.edu.pk/faqs/page/{}/",          "General FAQs"),
    ("https://nust.edu.pk/faq-category/ug-admission/page/{}/",         "UG Admissions"),
    ("https://nust.edu.pk/faq-category/mbbs-admissions-faqs/page/{}/", "MBBS Admissions"),
    ("https://nust.edu.pk/faq-category/bshnd-admissions-faqs/page/{}/","BSHND Admissions"),
]
MAX_PAGES = 10  # safety limit per category

NAV_NOISE = [
    "quick links","in focus","address","faqs categories","follow us",
    "contact us","copyright","all rights reserved","trademark","footer",
    "navigation","menu","nust at a glance","academic calender",
    "student helplines","innovation","library","downloads","grievances",
    "tender","career development","distance learning","giving to nust",
    "office of rector","world political map","campus life",
]

def clean(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()

def is_real_faq(q: str, a: str) -> bool:
    q_lower = q.lower()
    if any(noise in q_lower for noise in NAV_NOISE): return False
    if len(q) < 10 or len(q) > 500:                 return False
    if a.count(">") > 3:                             return False
    if len(a.strip()) < 8:                           return False
    if q.strip()[:40] == a.strip()[:40]:             return False
    return True


# ─────────────────────────────────────────────────────────────────────────────
# FORCE-OPEN ALL BOOTSTRAP CARDS VIA JS (no clicking needed)
# ─────────────────────────────────────────────────────────────────────────────
async def force_open_all_cards(page) -> int:
    """
    Use JS to directly manipulate Bootstrap collapse state.
    This is instant and avoids the click-animation race condition.
    """
    count = await page.evaluate("""() => {
        let opened = 0;

        // ── Method A: Bootstrap 4 jQuery .collapse('show') ────────────────
        if (typeof jQuery !== 'undefined' && jQuery.fn.collapse) {
            jQuery('.collapse').collapse('show');
            // Update aria attributes on buttons
            jQuery('.btn-link, [data-toggle="collapse"], [data-bs-toggle="collapse"]')
                .attr('aria-expanded', 'true')
                .removeClass('collapsed');
            opened = jQuery('.card-body, .collapse').length;
            return opened;
        }

        // ── Method B: Bootstrap 5 JS API ──────────────────────────────────
        if (typeof bootstrap !== 'undefined' && bootstrap.Collapse) {
            document.querySelectorAll('.collapse').forEach(el => {
                try {
                    const inst = bootstrap.Collapse.getOrCreateInstance(el, {toggle: false});
                    inst.show();
                    opened++;
                } catch(e) {}
            });
            if (opened > 0) return opened;
        }

        // ── Method C: Brute-force DOM manipulation (no jQuery/BS needed) ──
        // 1. Add 'show' class to all .collapse elements (Bootstrap uses this)
        document.querySelectorAll('.collapse').forEach(el => {
            el.classList.add('show');
            el.style.display = 'block';
            el.style.height  = 'auto';
            el.style.overflow = 'visible';
            opened++;
        });

        // 2. Update toggle buttons to reflect open state
        document.querySelectorAll(
            '.btn-link, [data-toggle="collapse"], [data-bs-toggle="collapse"], .accordion-icon'
        ).forEach(btn => {
            btn.setAttribute('aria-expanded', 'true');
            btn.classList.remove('collapsed');
        });

        return opened;
    }""")

    log.info("  Force-opened %d collapse panels", count)
    await page.wait_for_timeout(500)
    return count


# ─────────────────────────────────────────────────────────────────────────────
# EXTRACT — Bootstrap .card → .card-header + .card-body
# ─────────────────────────────────────────────────────────────────────────────
async def extract_faqs(page, url: str, category: str) -> list[dict]:
    raw = await page.evaluate("""() => {
        const results = [];
        const seen    = new Set();

        const txt = el => (el ? (el.innerText || el.textContent || '') : '').trim();

        function add(q, a) {
            q = q.trim(); a = a.trim();
            const k = q.slice(0,70).toLowerCase();
            if (q && a && q !== a && a.length > 8 && !seen.has(k)) {
                seen.add(k);
                results.push({q, a});
            }
        }

        // ── PRIMARY: Bootstrap .card pattern (confirmed from debug) ───────
        // Structure: .card > .card-header > .btn-link  +  .card > .card-body
        for (const card of document.querySelectorAll('.card')) {
            const qEl = card.querySelector('.card-header .btn-link, .card-header button, .card-header a');
            const aEl = card.querySelector('.card-body');
            if (qEl && aEl) {
                add(txt(qEl), txt(aEl));
                continue;
            }
            // Fallback: header text + body text
            const header = card.querySelector('.card-header');
            const body   = card.querySelector('.card-body');
            if (header && body) add(txt(header), txt(body));
        }

        // ── SECONDARY: aria-expanded (catches anything Bootstrap missed) ──
        for (const btn of document.querySelectorAll('[aria-expanded]')) {
            const q = txt(btn);
            if (!q) continue;

            const cid = btn.getAttribute('aria-controls');
            if (cid) {
                const panel = document.getElementById(cid);
                if (panel) { add(q, txt(panel)); continue; }
            }
            // next sibling
            if (btn.nextElementSibling) { add(q, txt(btn.nextElementSibling)); continue; }
            if (btn.parentElement?.nextElementSibling)
                add(q, txt(btn.parentElement.nextElementSibling));
        }

        // ── TERTIARY: any other accordion-like wrappers ───────────────────
        for (const sel of [
            '.accordion-item', '.faq-item', '[class*="faq-"]',
            'details', 'dl dt',
        ]) {
            for (const el of document.querySelectorAll(sel)) {
                if (sel === 'details') {
                    const s = el.querySelector('summary');
                    if (!s) continue;
                    const clone = el.cloneNode(true);
                    clone.querySelector('summary')?.remove();
                    add(txt(s), (clone.innerText||'').trim());
                } else if (sel === 'dl dt') {
                    const dd = el.nextElementSibling;
                    if (dd?.tagName === 'DD') add(txt(el), txt(dd));
                } else {
                    const qEl = el.querySelector('h2,h3,h4,h5,button,a,[class*="title"],[class*="question"]');
                    const aEl = el.querySelector('p,[class*="content"],[class*="body"],[class*="answer"]');
                    if (qEl && aEl) add(txt(qEl), txt(aEl));
                }
            }
        }

        return results;
    }""")

    faqs = []
    for item in raw:
        q = clean(item["q"])
        a = clean(item["a"])
        if is_real_faq(q, a):
            faqs.append({"question": q, "answer": a, "category": category, "url": url})
    return faqs


# ─────────────────────────────────────────────────────────────────────────────
# SCRAPE ONE URL
# ─────────────────────────────────────────────────────────────────────────────
async def scrape_url(browser, url: str, category: str) -> list[dict]:
    ctx = await browser.new_context(
        viewport={"width": 1280, "height": 900},
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
        locale="en-US",
        extra_http_headers={
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://nust.edu.pk/",
        },
    )
    page = await ctx.new_page()

    # Block media for speed
    await page.route(
        "**/*.{png,jpg,jpeg,gif,webp,svg,woff,woff2,ttf,eot,mp4,mp3}",
        lambda r: r.abort()
    )

    try:
        await page.goto(url, wait_until="networkidle", timeout=40000)
    except PWTimeout:
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=25000)
            await page.wait_for_timeout(3000)
        except Exception as e:
            log.error("  Load failed: %s", e)
            await ctx.close()
            return []

    title = await page.title()
    if "not found" in title.lower() or "404" in title or "403" in title:
        log.info("  '%s' → page not found, stopping pagination", title)
        await ctx.close()
        return None  # signals end of pagination

    log.info("  '%s' — %s", title, url)

    # Force-open all Bootstrap cards via JS (no clicking)
    await force_open_all_cards(page)

    # Extract
    faqs = await extract_faqs(page, url, category)
    log.info("  Extracted %d FAQ(s)", len(faqs))

    await ctx.close()
    return faqs


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────
async def main():
    all_faqs = []

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-blink-features=AutomationControlled",
                "--lang=en-US",
            ],
        )

        # Scrape page 1 of each category, then follow pagination
        for entry in FAQ_PAGES:
            url      = entry["url"]
            category = entry["category"]
            log.info("━━ [%s]", category)

            # Page 1
            faqs = await scrape_url(browser, url, category)
            if faqs is None:
                continue
            all_faqs.extend(faqs)

            # Pages 2, 3, … until 404
            for page_num in range(2, MAX_PAGES + 1):
                # Find the pagination URL pattern for this category
                page_url = None
                for base_tpl, cat in PAGINATED_BASE:
                    if cat == category:
                        page_url = base_tpl.format(page_num)
                        break
                if not page_url:
                    break

                await asyncio.sleep(1)
                faqs = await scrape_url(browser, page_url, category)
                if faqs is None:  # 404 = no more pages
                    log.info("  No page %d — category complete", page_num)
                    break
                if not faqs:
                    log.info("  Page %d had 0 FAQs — stopping", page_num)
                    break
                all_faqs.extend(faqs)

            await asyncio.sleep(2)

        await browser.close()

    # Deduplicate
    seen, unique = set(), []
    for faq in all_faqs:
        k = faq["question"].lower().strip()[:80]
        if k not in seen:
            seen.add(k); unique.append(faq)
    all_faqs = unique

    print(f"\n{'='*70}")
    print(f"  TOTAL UNIQUE FAQs SCRAPED: {len(all_faqs)}")
    print(f"{'='*70}\n")

    if not all_faqs:
        print("⚠  Still 0 FAQs. The JS force-open may have failed.")
        print("   Check if jQuery is loaded on the page (it should be — WordPress).")
        return

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(all_faqs, f, ensure_ascii=False, indent=2)
    print(f"✓ Saved {len(all_faqs)} FAQs → {OUTPUT_FILE}\n")

    for i, faq in enumerate(all_faqs, 1):
        print(f"Q{i} [{faq['category']}]: {faq['question']}")
        print(f"A{i}: {faq['answer'][:300]}{'…' if len(faq['answer'])>300 else ''}")
        print("-" * 60)


if __name__ == "__main__":
    asyncio.run(main())