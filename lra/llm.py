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


# ---------- asking each AI tool, with web search ----------

def ask_gemini(q: str) -> Answer:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent"
    data = _post(url, {"contents": [{"parts": [{"text": q}]}], "tools": [{"google_search": {}}]},
                 {"x-goog-api-key": config.GEMINI_API_KEY})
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
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{config.GEMINI_MODEL}:generateContent"
        data = _post(url, {"contents": [{"parts": [{"text": prompt}]}],
                           "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2}},
                     {"x-goog-api-key": config.GEMINI_API_KEY})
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
