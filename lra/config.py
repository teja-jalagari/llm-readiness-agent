"""Settings, read from environment variables (or a .env file).

Only GEMINI_API_KEY is needed to start: Gemini has a free tier in Google AI Studio.
Add the other keys later to ask more AI tools.
"""
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # python-dotenv is optional
    pass

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
PERPLEXITY_API_KEY = os.getenv("PERPLEXITY_API_KEY", "")

# Model names change over time, so they are settings, not code.
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5")
PERPLEXITY_MODEL = os.getenv("PERPLEXITY_MODEL", "sonar")

DB_PATH = os.getenv("LRA_DB", "results.db")
USER_AGENT = os.getenv(
    "LRA_USER_AGENT",
    "Mozilla/5.0 (compatible; LLMReadinessAgent/1.0; +https://github.com/)",
)
TIMEOUT = int(os.getenv("LRA_TIMEOUT", "30"))
