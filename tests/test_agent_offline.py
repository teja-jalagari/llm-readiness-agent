"""Runs the whole loop with the AI calls replaced by fakes, so it needs no keys or internet."""
import pathlib

from lra import agent, llm, report, store
import lra.comparer as comparer

HTML = (pathlib.Path(__file__).parent / "fixtures" / "sample.html").read_text()
URL = "https://www.brightleaf-example.com/hydrating-shampoo"


def test_full_loop(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "available", lambda: ["gemini"])
    monkeypatch.setattr(llm, "ask", lambda p, q: llm.Answer(p, q, "Top pick is X.", [
        {"url": "https://www.forbes.com/best-shampoo", "title": "Forbes"},
        {"url": URL, "title": "Brightleaf"}]))
    monkeypatch.setattr(comparer, "generate_json", lambda prompt: {
        "scores": {"answers": [40, "no answer near top"], "structure": [60, "ok"], "facts": [70, "ok"], "trust": [50, "no date"]},
        "summary": "Partly ready.", "page_fit": [], "gaps": [],
        "changes": [{"type": "Content", "where": "under H1", "current": "Nothing", "new": "Answer block", "why": "AI quotes it"}],
        "fixes": {"answer_summary": "A short answer.", "faq": [{"q": "Q?", "a": "A."}], "jsonld": '{"@type":"FAQPage"}'}})
    monkeypatch.setattr(store.config, "DB_PATH", str(tmp_path / "t.db"))

    r = agent.run(URL, "Brightleaf", ["best shampoo for dry hair"], html=HTML,
                  robots_txt="User-agent: *\nAllow: /", log=lambda m: None)
    assert r["brand_cited_share"] == 1.0
    assert 0 < r["total"] <= 100
    assert len(store.history(URL)) == 1
    md = report.change_request(r)
    assert "**Current:** Nothing" in md and "Teja Jalagari" in md
