import pathlib

from lra import reader, scoring
from lra.llm import extract_json

HTML = (pathlib.Path(__file__).parent / "fixtures" / "sample.html").read_text()
URL = "https://www.brightleaf-example.com/hydrating-shampoo"


def test_reader_finds_schema_and_faq():
    p = reader.read_html(HTML, URL)
    assert {"Product", "FAQPage", "AggregateRating"} <= set(p.schema_types)
    assert p.faq_schema_questions == ["Is it sulfate-free?", "Is it good for curly hair?"]
    assert p.faq_questions_visible == 1
    assert p.canonical and p.title.startswith("Hydrating")


def test_robots_blocks_gptbot_only():
    robots = "User-agent: *\nAllow: /\n\nUser-agent: GPTBot\nDisallow: /\n"
    r = reader.check_robots(URL, robots)
    assert r["GPTBot"] is False and r["ClaudeBot"] is True
    score, why = scoring.access(reader.read_html(HTML, URL), r)
    assert score == 88 and "GPTBot" in why


def test_dove_style_robots_allows_ai_bots():
    robots = "User-agent: *\nAllow: /za/*search*\nDisallow: /*search*\nDisallow: /content/dove/\n"
    r = reader.check_robots("https://www.dove.com/uk/hair-care/shampoo/x.html", robots)
    assert all(r.values())


def test_schema_penalised_when_faq_not_shown():
    p = reader.read_html(HTML, URL)  # 1 of 2 FAQ questions visible -> exactly half, no penalty
    s, _ = scoring.schema(p)
    p.faq_questions_visible = 0
    s2, why = scoring.schema(p)
    assert s2 == s - 30 and "only 0 appear" in why


def test_thin_js_page_scores_low_visibility():
    html = "<html><head>" + "<script src='a.js'></script>" * 8 + "</head><body><div id='root'></div></body></html>"
    s, why = scoring.visibility(reader.read_html(html))
    assert s <= 20 and "JavaScript" in why


def test_extract_json_handles_messy_replies():
    assert extract_json('Here you go:\n```json\n{"a": [1, 2,],}\n```') == {"a": [1, 2]}
    assert extract_json("no json here") is None
