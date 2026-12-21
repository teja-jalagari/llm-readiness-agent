"""Talking to the AI models.

Two jobs:
- ask(): send a customer question to an AI tool WITH web search, and record which pages it cites.
- generate_json(): ask a model for a structured JSON answer (used by the comparer step).

Each provider is one small function, so adding Gemini, Copilot or another tool later is a small change.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

import requests

from . import config


@dataclass
class Answer:
    provider: str
    question: str
    text: str = ""
    citations: list[dict] = field(default_factory=list)  # [{"url":..., "title":...}]
    error: str = ""
    brand_cited: bool = False


def _post(url: str, payload: dict, headers: dict) -> dict:
    r = requests.post(url, json=payload, headers=headers, timeout=120)
    r.raise_for_status()
    return r.json()


# ---------- Gemini model choice ----------
# Google retires model names over time. If the name in GEMINI_MODEL no longer exists (404),
# ask Google which models this key can use and pick the newest "flash" one.

_gemini_model = None


def _list_gemini_models() -> list[str]:
    r = requests.get("https://generativelanguage.googleapis.com/v1beta/models",
                     params={"pageSize": 200}, headers={"x-goog-api-key": config.GEMINI_API_KEY}, timeout=30)
    r.raise_for_status()
    return [m["name"].removeprefix("models/") for m in r.json().get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])]


def _pick_model(names: list[str]) -> str:
    def rank(n: str):
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", n)[:1]] or [0.0]
        bad = any(w in n for w in ("preview", "exp", "lite", "tts", "image", "live", "embedding", "audio", "thinking"))
        return ("flash" in n, not bad, nums[0], "latest" in n)
    return sorted(names, key=rank, reverse=True)[0]


def _gemini_post(payload: dict) -> dict:
    global _gemini_model
    model = _gemini_model or config.GEMINI_MODEL
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        return _post(url, payload, {"x-goog-api-key": config.GEMINI_API_KEY})
    except requests.HTTPError as e:
        if e.response is None or e.response.status_code != 404 or _gemini_model:
            raise
        _gemini_model = _pick_model(_list_gemini_models())
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{_gemini_model}:generateContent"
        return _post(url, payload, {"x-goog-api-key": config.GEMINI_API_KEY})


# ---------- asking each AI tool, with web search ----------

def ask_gemini(q: str) -> Answer:
    data = _gemini_post({"contents": [{"parts": [{"text": q}]}], "tools": [{"google_search": {}}]})
    cand = (data.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in cand.get("content", {}).get("parts", []))
    chunks = cand.get("groundingMetadata", {}).get("groundingChunks", []) or []
    cites = [{"url": c["web"].get("uri", ""), "title": c["web"].get("title", "")} for c in chunks if "web" in c]
    return Answer("gemini", q, text, cites)


def ask_openai(q: str) -> Answer:
    data = _post("https://api.openai.com/v1/responses",
                 {"model": config.OPENAI_MODEL, "tools": [{"type": "web_search"}], "input": q},
                 {"Authorization": f"Bearer {config.OPENAI_API_KEY}"})
    text, cites = "", []
    for item in data.get("output", []):
        for c in item.get("content", []) or []:
            text += c.get("text", "")
            for a in c.get("annotations", []) or []:
                if a.get("type") == "url_citation":
                    cites.append({"url": a.get("url", ""), "title": a.get("title", "")})
    return Answer("chatgpt", q, text, cites)


def ask_perplexity(q: str) -> Answer:
    data = _post("https://api.perplexity.ai/chat/completions",
                 {"model": config.PERPLEXITY_MODEL, "messages": [{"role": "user", "content": q}]},
                 {"Authorization": f"Bearer {config.PERPLEXITY_API_KEY}"})
    text = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    results = data.get("search_results") or [{"url": u} for u in data.get("citations", [])]
    cites = [{"url": r.get("url", ""), "title": r.get("title", "")} for r in results]
    return Answer("perplexity", q, text, cites)


def ask_anthropic(q: str) -> Answer:
    data = _post("https://api.anthropic.com/v1/messages",
                 {"model": config.ANTHROPIC_MODEL, "max_tokens": 1500,
                  "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}],
                  "messages": [{"role": "user", "content": q}]},
                 {"x-api-key": config.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01"})
    text, cites = "", []
    for block in data.get("content", []):
        if block.get("type") == "text":
            text += block.get("text", "")
            for c in block.get("citations", []) or []:
                if c.get("url"):
                    cites.append({"url": c["url"], "title": c.get("title", "")})
    return Answer("claude", q, text, cites)


PROVIDERS = {
    "gemini": (lambda: bool(config.GEMINI_API_KEY), ask_gemini),
    "chatgpt": (lambda: bool(config.OPENAI_API_KEY), ask_openai),
    "perplexity": (lambda: bool(config.PERPLEXITY_API_KEY), ask_perplexity),
    "claude": (lambda: bool(config.ANTHROPIC_API_KEY), ask_anthropic),
}


def available() -> list[str]:
    return [name for name, (has_key, _) in PROVIDERS.items() if has_key()]


def ask(provider: str, question: str) -> Answer:
    try:
        ans = PROVIDERS[provider][1](question)
        seen, unique = set(), []
        for c in ans.citations:  # drop duplicate URLs, keep order
            if c["url"] and c["url"] not in seen:
                seen.add(c["url"])
                unique.append(c)
        ans.citations = unique
        return ans
    except Exception as e:  # one tool failing should not stop the run
        return Answer(provider, question, error=str(e)[:300])


# ---------- structured JSON answers ----------

def extract_json(text: str):
    """AI replies are messy: strip code fences and find the JSON object inside."""
    if not text:
        return None
    text = re.sub(r"```(?:json)?", "", text)
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b <= a:
        return None
    chunk = text[a:b + 1]
    for candidate in (chunk, re.sub(r",\s*([}\]])", r"\1", chunk)):
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    return None


def _complete(prompt: str) -> str:
    if config.GEMINI_API_KEY:
        data = _gemini_post({"contents": [{"parts": [{"text": prompt}]}],
                             "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}})
        return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
    if config.OPENAI_API_KEY:
        data = _post("https://api.openai.com/v1/chat/completions",
                     {"model": config.OPENAI_MODEL, "temperature": 0.2,
                      "response_format": {"type": "json_object"},
                      "messages": [{"role": "user", "content": prompt}]},
                     {"Authorization": f"Bearer {config.OPENAI_API_KEY}"})
        return data["choices"][0]["message"]["content"]
    if config.ANTHROPIC_API_KEY:
        data = _post("https://api.anthropic.com/v1/messages",
                     {"model": config.ANTHROPIC_MODEL, "max_tokens": 6000, "temperature": 0.2,
                      "messages": [{"role": "user", "content": prompt}]},
                     {"x-api-key": config.ANTHROPIC_API_KEY, "anthropic-version": "2023-06-01"})
        return "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
    raise RuntimeError("No API key set. Add GEMINI_API_KEY to your .env file (free in Google AI Studio).")


def generate_json(prompt: str) -> dict:
    """Ask for JSON; if the reply can't be read, ask once more, more firmly."""
    for attempt in range(2):
        extra = "" if attempt == 0 else "\n\nIMPORTANT: reply with one JSON object only. No prose, no markdown."
        value = extract_json(_complete(prompt + extra))
        if isinstance(value, dict):
            return value
    raise RuntimeError("The model did not return readable JSON. Try again.")
