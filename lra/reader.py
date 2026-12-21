"""Step 1 – Read. Fetch a page and robots.txt, and pull out the facts the rules need.

No AI here: the same page always gives the same result.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, asdict
from urllib.parse import urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

from . import config

AI_BOTS = [
    "GPTBot", "OAI-SearchBot", "ChatGPT-User",
    "ClaudeBot", "Claude-SearchBot",
    "PerplexityBot", "Google-Extended", "CCBot",
]


@dataclass
class PageFacts:
    url: str = ""
    title: str = ""
    meta_description: str = ""
    h1: int = 0
    h2: int = 0
    h3: int = 0
    lists: int = 0
    tables: int = 0
    schema_types: list[str] = field(default_factory=list)
    schema_errors: int = 0
    faq_schema_questions: list[str] = field(default_factory=list)
    faq_questions_visible: int = 0
    visible_questions: int = 0
    scripts: int = 0
    words: int = 0
    noindex: bool = False
    canonical: bool = False
    last_updated: str = ""
    fetch_mode: str = "direct"  # direct | browser | pasted
    text: str = ""

    def summary(self) -> dict:
        d = asdict(self)
        d.pop("text")
        return d


def fetch_with_browser(url: str) -> str:
    """Open the page in a real (headless) Chromium browser, the way a visitor's browser does.

    Used only when a site refuses the plain request. It runs JavaScript, waits for the page
    to settle, and returns the final HTML. No tricks: if the site still says no, we stop.
    Needs:  pip install playwright   and   python -m playwright install chromium
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as e:
        raise RuntimeError("Browser mode needs Playwright. Run: python -m pip install playwright "
                           "and then: python -m playwright install chromium") from e
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(locale="en-GB")
            resp = page.goto(url, wait_until="domcontentloaded", timeout=config.TIMEOUT * 1000)
            try:
                page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                pass  # some pages never go fully quiet; what has loaded is enough
            if resp is not None and resp.status >= 400:
                raise requests.HTTPError(f"{resp.status} from {url} (browser mode)",
                                         response=type("R", (), {"status_code": resp.status})())
            return page.content()
        finally:
            browser.close()


def fetch(url: str) -> str:
    r = requests.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=config.TIMEOUT)
    r.raise_for_status()
    return r.text


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def _walk_schema(obj, types: set, questions: list):
    if isinstance(obj, list):
        for o in obj:
            _walk_schema(o, types, questions)
        return
    if not isinstance(obj, dict):
        return
    t = obj.get("@type")
    tlist = t if isinstance(t, list) else ([t] if t else [])
    for x in tlist:
        types.add(str(x))
    if "Question" in tlist and obj.get("name"):
        questions.append(str(obj["name"]))
    for v in obj.values():
        _walk_schema(v, types, questions)


def read_html(html: str, url: str = "") -> PageFacts:
    soup = BeautifulSoup(html, "html.parser")
    types: set[str] = set()
    faq_qs: list[str] = []
    errors = 0
    for s in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            _walk_schema(json.loads(s.string or s.get_text() or ""), types, faq_qs)
        except (json.JSONDecodeError, TypeError):
            errors += 1

    scripts = len([s for s in soup.find_all("script") if s.get("type") != "application/ld+json"])
    robots_meta = (soup.find("meta", attrs={"name": "robots"}) or {}).get("content", "") if soup.find("meta", attrs={"name": "robots"}) else ""
    title = soup.title.get_text(strip=True) if soup.title else ""
    desc_tag = soup.find("meta", attrs={"name": "description"})
    time_tag = soup.find("time", attrs={"datetime": True})
    m = re.search(r'"dateModified"\s*:\s*"([^"]+)"', html)
    last_updated = (time_tag["datetime"] if time_tag else "") or (m.group(1) if m else "")

    for tag in soup(["script", "style", "noscript", "svg", "template"]):
        tag.decompose()
    body = soup.body or soup
    text = re.sub(r"\s+", " ", body.get_text(" ")).strip()
    body_norm = _norm(text)

    visible_qs = 0
    for el in body.find_all(["h2", "h3", "h4", "h5", "summary", "dt", "button", "strong", "b", "p", "li"]):
        t = el.get_text(" ", strip=True)
        if 8 < len(t) < 160 and t.endswith("?"):
            visible_qs += 1

    return PageFacts(
        url=url,
        title=title,
        meta_description=desc_tag.get("content", "") if desc_tag else "",
        h1=len(body.find_all("h1")),
        h2=len(body.find_all("h2")),
        h3=len(body.find_all("h3")),
        lists=len(body.find_all(["ul", "ol"])),
        tables=len(body.find_all("table")),
        schema_types=sorted(types),
        schema_errors=errors,
        faq_schema_questions=faq_qs,
        faq_questions_visible=sum(1 for q in faq_qs if _norm(q) and _norm(q) in body_norm),
        visible_questions=visible_qs,
        scripts=scripts,
        words=len(text.split()) if text else 0,
        noindex="noindex" in robots_meta.lower(),
        canonical=soup.find("link", attrs={"rel": "canonical"}) is not None,
        last_updated=last_updated,
        text=text[:14000],
    )


def robots_url(page_url: str) -> str:
    p = urlparse(page_url)
    return urlunparse((p.scheme, p.netloc, "/robots.txt", "", "", ""))


def check_robots(page_url: str, robots_txt: str | None = None) -> dict[str, bool] | None:
    """Return {bot: allowed} for this exact page, or None if robots.txt could not be read."""
    if robots_txt is None:
        try:
            robots_txt = fetch(robots_url(page_url))
        except requests.RequestException:
            return None
    rp = RobotFileParser()
    rp.parse(robots_txt.splitlines())
    return {bot: rp.can_fetch(bot, page_url) for bot in AI_BOTS}
