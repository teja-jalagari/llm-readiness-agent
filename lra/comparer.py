"""Steps 3 and 4 – Compare and Fix.

Takes the page facts, the rule scores and who the AI tools cited, and asks a model to:
score the four judgement areas, explain why the cited pages win, check page fit,
and draft a change list (Where / Current / Change to / Why) plus FAQ and schema.
"""
from __future__ import annotations

import json

from .llm import generate_json
from .reader import PageFacts

PROMPT = """You are the comparison and fix-drafting step of an LLM readiness agent.
Compare the brand's page with the pages that AI tools cite, and draft fixes a person will review.

Brand: {brand}
Page URL: {url}
Rule-based findings on the page (trust these): {facts}
Rule-based scores: {rules}
What the AI tools said and cited, per question: {cites}
{competitor}
The brand page's visible text: \"\"\"{text}\"\"\"

Score these four areas from 0 to 100, comparing the brand page with the cited pages:
- answers: does it answer the customer questions in short, clear sentences near the top?
- structure: headings that match questions, lists, tables, a visible FAQ section
- facts: specific facts that are easy to extract (prices, sizes, ingredients, specs) and proof (reviews, sources, tests)
- trust: last-updated date, author or brand info, sources, consistency with what AI already says

Rules: write in plain British English. Use only facts that appear in the page text; where a fact is missing,
write [add: what is needed]. Quote "current" text exactly from the page; never invent it.

Return one JSON object only:
{{"scores":{{"answers":[n,"reason under 25 words"],"structure":[n,"..."],"facts":[n,"..."],"trust":[n,"..."]}},
"summary":"two sentences: overall readiness and the single biggest reason the cited pages win",
"page_fit":[{{"q":"question","fit":"good, partial or poor","note":"can this type of page win this question?","recommendation":"what to do instead or as well"}}],
"gaps":[{{"area":"Access, Visibility, Answers, Structure, Schema, Facts and proof, or Freshness and trust","gap":"what is missing","winners":"what the cited pages do instead"}}],
"changes":[{{"priority":1,"type":"Content or Technical","where":"exact place on the page, quoting the nearby heading","current":"exact text or code there now, or Nothing","new":"exact new text or code","why":"one short sentence"}}],
"fixes":{{"answer_summary":"40 to 60 word answer block for under the main heading","faq":[{{"q":"","a":""}}],
"jsonld":"complete JSON-LD (no script tags) for FAQPage plus the page's main entity, matching visible content","technical":["..."],"content":["..."]}}}}
Give 4 to 6 gaps, 5 to 10 changes in priority order, and 4 to 6 FAQ entries."""


def compare(brand: str, url: str, page: PageFacts, rules: dict, answers: list, competitor_text: str = "") -> dict:
    cites = [
        {"provider": a.provider, "question": a.question, "answer": a.text[:600],
         "cited": [c["url"] for c in a.citations[:6]], "brand_cited": a.brand_cited}
        for a in answers if not a.error
    ]
    prompt = PROMPT.format(
        brand=brand, url=url or "not given",
        facts=json.dumps(page.summary(), ensure_ascii=False),
        rules=json.dumps(rules, ensure_ascii=False),
        cites=json.dumps(cites, ensure_ascii=False),
        competitor=f'One cited competitor page, text only: """{competitor_text[:6000]}"""' if competitor_text else "",
        text=page.text,
    )
    return generate_json(prompt)
