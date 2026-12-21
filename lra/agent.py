"""The agent loop: Read -> Ask -> Compare -> Fix. A person approves before anything is published.

Each step lives in its own module, so any step can be improved or swapped without touching the others.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from urllib.parse import urlparse

import requests

from . import llm, reader, scoring, store
from .comparer import compare


def _domain(u: str) -> str:
    return urlparse(u).netloc.lower().removeprefix("www.")


def run(url: str, brand: str, questions: list[str], html: str | None = None,
        robots_txt: str | None = None, competitor_html: str | None = None,
        providers: list[str] | None = None, save: bool = True, log=print) -> dict:
    questions = [q.strip() for q in questions if q.strip()][:8]
    if not questions:
        raise ValueError("Add at least one customer question.")

    # Step 1 – Read (fixed rules, no AI)
    log("Step 1: reading the page and robots.txt")
    mode = "pasted" if html is not None else "direct"
    if html is None:
        try:
            html = reader.fetch(url)
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else 0
            if code not in (401, 403, 429):
                raise
            log(f"The site refused a plain request ({code}). Trying again with a real browser…")
            try:
                html, mode = reader.fetch_with_browser(url), "browser"
            except Exception as e2:
                raise RuntimeError(
                    f"The website refused the automatic fetch, even in browser mode ({str(e2)[:120]}). "
                    "Big sites often block automated visitors, or start blocking after a few quick requests. "
                    "Open the page in your browser, right-click > View page source, copy it all and paste it "
                    "into the optional HTML box, then run again. Worth noting: if the site blocks tools like "
                    "this, it may block some AI crawlers too, even when robots.txt allows them."
                ) from e2
    page = reader.read_html(html, url)
    page.fetch_mode = mode
    robots = reader.check_robots(url, robots_txt) if url else None
    rules = scoring.rule_scores(page, robots)

    # Step 2 – Ask every AI tool that has a key, in parallel
    providers = providers or llm.available()
    if not providers:
        raise RuntimeError("No API key set. Add GEMINI_API_KEY to your .env file (free in Google AI Studio).")
    log(f"Step 2: asking {', '.join(providers)} {len(questions)} question(s)")
    jobs = [(p, q) for q in questions for p in providers]
    with ThreadPoolExecutor(max_workers=6) as ex:
        answers = list(ex.map(lambda pq: llm.ask(*pq), jobs))
    brand_domain = _domain(url) if url else ""
    for a in answers:
        a.brand_cited = any(
            (brand_domain and brand_domain in _domain(c["url"])) or brand.lower() in c.get("title", "").lower()
            for c in a.citations
        )
    ok = [a for a in answers if not a.error]
    share = round(sum(a.brand_cited for a in ok) / len(ok), 2) if ok else 0.0

    # Steps 3 and 4 – Compare with the cited pages and draft fixes
    log("Step 3: comparing with the cited pages and drafting fixes")
    competitor_text = reader.read_html(competitor_html).text if competitor_html else ""
    ai = compare(brand, url, page, rules, answers, competitor_text)

    scores = {**{k: list(v) for k, v in rules.items()}, **(ai.get("scores") or {})}
    result = {
        "brand": brand, "url": url, "questions": questions,
        "total": scoring.total({k: tuple(v) for k, v in scores.items()}),
        "scores": scores,
        "brand_cited_share": share,
        "answers": [asdict(a) for a in answers],
        "robots": robots,
        "page": page.summary(),
        **{k: ai.get(k) for k in ("summary", "page_fit", "gaps", "changes", "fixes")},
    }
    if save:
        store.save(result)
    log(f"Done: {result['total']}/100, brand cited in {int(share * 100)}% of AI answers")
    return result
