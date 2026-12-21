"""Turn a result into a change request someone can follow to update the page and go live."""
from __future__ import annotations

import json
from datetime import date

from .scoring import AREAS

COPYRIGHT = "© 2026 Teja Jalagari. All rights reserved."


def change_request(r: dict) -> str:
    f = r.get("fixes") or {}
    L = [
        f"# Change request: LLM readiness – {r['brand']}",
        "",
        f"- **Page:** {r['url']}",
        f"- **Date:** {date.today().strftime('%d %b %Y')}",
        f"- **LLM readiness score:** {r['total']}/100",
        f"- **Brand cited in AI answers:** {int(r['brand_cited_share'] * 100)}%",
        f"- **Target questions:** {'; '.join(r['questions'])}",
        "",
        "## Why",
        r.get("summary") or "",
        "",
        "## Scores",
        "| Area | Score | Reason |",
        "|---|---|---|",
    ]
    for k, name, _ in AREAS:
        v = (r["scores"].get(k) or [0, ""])
        L.append(f"| {name} | {v[0]} | {str(v[1]).replace('|', '/')} |")

    L += ["", "## Changes in priority order",
          "Find each spot on the page, compare the current text with the new text, update it, then publish.", ""]
    for i, c in enumerate(r.get("changes") or [], 1):
        L += [f"### {i}. {c.get('type', '')}: {c.get('where', '')}",
              f"**Current:** {c.get('current', '')}", "",
              f"**Change to:** {c.get('new', '')}", "",
              f"*Why:* {c.get('why', '')}", ""]

    L += ["## Answer block (under the main heading)", f"> {f.get('answer_summary', '')}", "",
          "## FAQ to show on the page",
          "Keep useful existing questions and add these. Each question as a heading, answer underneath.", ""]
    for x in f.get("faq") or []:
        L += [f"**{x.get('q', '')}**", x.get("a", ""), ""]

    js = f.get("jsonld", "")
    try:
        js = json.dumps(json.loads(js) if isinstance(js, str) else js, indent=2, ensure_ascii=False)
    except (json.JSONDecodeError, TypeError):
        pass
    L += ["## Schema (JSON-LD)", "Replace every [add: ...] with real values before going live.",
          "```json", str(js), "```", "",
          "## Who the AI tools cited"]
    for a in r.get("answers") or []:
        if a.get("error"):
            L.append(f"- {a['provider']} – {a['question']}: error ({a['error'][:80]})")
            continue
        mark = "brand cited" if a.get("brand_cited") else "brand not cited"
        L.append(f"- **{a['provider']}** – {a['question']} ({mark})")
        L += [f"  - {c['url']}" for c in a.get("citations", [])[:5]]

    L += ["", "## Checks before sign-off",
          "- Nothing marked [add: ...] is left on the page or in the schema.",
          "- Schema passes the Schema.org validator and Google Rich Results Test.",
          "- FAQ questions in the schema are visible on the page, word for word.",
          "- After publishing, run the agent again in 1 to 2 weeks to measure the change.",
          "", "---", f"LLM Readiness Agent. {COPYRIGHT}"]
    return "\n".join(L)
