"""Fixed-rule scores for Access, Visibility and Schema.

The other four areas (Answers, Structure, Facts and proof, Freshness and trust)
need judgement, so the comparer step scores them with an AI model.
"""
from __future__ import annotations

import re

from .reader import PageFacts

AREAS = [
    ("access", "Access", 15),
    ("visibility", "Visibility", 15),
    ("answers", "Answers", 20),
    ("structure", "Structure", 10),
    ("schema", "Schema", 15),
    ("facts", "Facts and proof", 15),
    ("trust", "Freshness and trust", 10),
]

USEFUL_SCHEMA = {
    "FAQPage", "Product", "Article", "NewsArticle", "BlogPosting", "HowTo", "Organization",
    "Brand", "Review", "AggregateRating", "Offer", "BreadcrumbList", "QAPage", "WebPage",
}


def access(p: PageFacts, robots: dict[str, bool] | None) -> tuple[int, str]:
    score, why = 100, []
    if p.noindex:
        score -= 60
        why.append("the page has a noindex robots tag")
    if robots is None:
        score -= 10
        why.append("robots.txt could not be read, so 10 points held back")
    else:
        blocked = [b for b, ok in robots.items() if not ok]
        if blocked:
            score -= min(60, 12 * len(blocked))
            why.append("robots.txt blocks " + ", ".join(blocked))
        else:
            why.append("robots.txt lets all the main AI bots reach this page")
    if not p.canonical:
        score -= 5
        why.append("no canonical link")
    return max(0, score), "; ".join(why)


def visibility(p: PageFacts) -> tuple[int, str]:
    why = []
    if p.words < 150:
        score = 20 if p.scripts > 5 else 45
        why.append(f"only {p.words} words in the raw HTML"
                   + (f" and {p.scripts} scripts, so the content is probably drawn by JavaScript" if p.scripts > 5 else ""))
    elif p.words < 400:
        score = 75
        why.append(f"{p.words} words in the raw HTML, which is thin")
    else:
        score = 100
        why.append(f"{p.words} words readable without JavaScript")
    if p.fetch_mode == "browser":
        score = min(score, 90)
        why.append("page was read with a browser that runs JavaScript, so content that only "
                   "JavaScript shows can't be ruled out (some AI crawlers don't run it)")
    if not p.title:
        score -= 10
        why.append("no title")
    if not p.meta_description:
        score -= 10
        why.append("no meta description")
    return max(0, score), "; ".join(why)


def schema(p: PageFacts) -> tuple[int, str]:
    have = [t for t in p.schema_types if t in USEFUL_SCHEMA]
    score = min(100, len(have) * 22 + (12 if p.schema_types else 0))
    notes = []
    if p.schema_errors:
        score -= 20
        notes.append(f"{p.schema_errors} JSON-LD block(s) could not be read")
    if "FAQPage" in p.schema_types:
        total, shown = len(p.faq_schema_questions), p.faq_questions_visible
        if total and shown < total / 2:
            score -= 30
            notes.append(f"FAQ schema has {total} questions but only {shown} appear on the page")
        elif not total and p.visible_questions < 2:
            score -= 30
            notes.append("FAQ schema but no questions visible on the page")
    if "AggregateRating" in p.schema_types and not re.search(
        r"\d(\.\d)?\s*(out of|/)\s*5|\d+\s+reviews?|stars?", p.text, re.I
    ):
        score -= 15
        notes.append("rating schema but no rating or review count visible")
    found = f"found {', '.join(p.schema_types)}" if p.schema_types else "no JSON-LD schema found"
    return max(0, min(100, score)), "; ".join(notes + [found])


def rule_scores(p: PageFacts, robots: dict[str, bool] | None) -> dict[str, tuple[int, str]]:
    return {"access": access(p, robots), "visibility": visibility(p), "schema": schema(p)}


def total(scores: dict) -> int:
    return round(sum((scores.get(k, (0, ""))[0] or 0) * w for k, _, w in AREAS) / 100)
