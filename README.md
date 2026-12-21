# LLM Readiness Agent

**Why aren't AI tools quoting my page, and exactly what should I change?**

An AI agent that checks whether a web page can be found, read, trusted and quoted by AI answer engines (ChatGPT, Gemini, Claude, Perplexity). It asks those tools real customer questions, records which pages they cite, compares your page with the winners, and drafts a change list a person reviews before anything goes live.

## How it works

```
Read  ->  Ask  ->  Compare  ->  Fix  ->  Approve  ->  Re-measure
```

| Step | What happens | How |
|---|---|---|
| 1. Read | Fetches the page and robots.txt; checks AI bot access, content visible without JavaScript, schema, FAQ | Fixed rules, no AI: same page, same result |
| 2. Ask | Sends each customer question to every AI tool you have a key for, with web search on | Gemini, ChatGPT, Claude, Perplexity APIs |
| 3. Compare | Scores your page against the pages the AI tools cite, and checks whether this type of page can win the question at all | AI model, structured JSON |
| 4. Fix | Change list in priority order: Where, Current, Change to, Why. Plus answer block, FAQ, JSON-LD | AI model, facts only from the page |
| 5. Approve | A person reviews the change request before anything is published | Markdown export |
| 6. Re-measure | Every run is saved, so you can see the score and AI citations change over time | SQLite |

### LLM readiness score (0–100)

| Area | Weight | Scored by |
|---|---|---|
| Access – AI bots allowed, no noindex | 15% | rules |
| Visibility – content in raw HTML, title, description | 15% | rules |
| Answers – short, clear answers near the top | 20% | AI |
| Structure – question headings, lists, tables, visible FAQ | 10% | AI |
| Schema – useful types, FAQ and ratings match the visible page | 15% | rules |
| Facts and proof – specs, prices, reviews, sources | 15% | AI |
| Freshness and trust – dates, author, consistency | 10% | AI |

Measurable things use fixed rules, so scores are repeatable. Judgement calls use AI.

## Quick start

```bash
git clone https://github.com/<your-username>/llm-readiness-agent.git
cd llm-readiness-agent
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                     # then add GEMINI_API_KEY (free at aistudio.google.com)
```

Web screen (works on phones too):

```bash
streamlit run app.py
```

Command line:

```bash
python cli.py check --url https://www.example.com/product --brand Example -q "best shampoo for dry hair"
python cli.py batch pages.example.csv     # many pages at once
python cli.py history https://www.example.com/product
```

Each run writes a change request (`reports/*.md`) and the full result (`reports/*.json`).

## Project structure

```
lra/reader.py    Step 1: fetch page and robots.txt, extract facts
lra/scoring.py   Rule-based scores and the weighted total
lra/llm.py       One small function per AI tool; JSON handling for messy replies
lra/comparer.py  Steps 3-4: compare with cited pages, draft the change list
lra/agent.py     The loop that ties the steps together
lra/store.py     SQLite history for re-measuring
lra/report.py    Change request export
app.py           Streamlit web screen
cli.py           Command line, including batch runs
tests/           Offline tests (no keys or internet needed): python -m pytest
```

## Built to scale

- Each step is a separate module, so it can be improved or swapped on its own.
- Adding an AI tool means adding one function to `lra/llm.py`.
- Batch mode runs a list of pages; history tracks every page over time.
- The core works with any public page and isn't tied to one CMS.

## Limits

- AI answers change from run to run. Run important checks more than once and compare.
- A better score makes a page easier to quote, but it can't guarantee that an AI tool will cite it.
- Pages that block bots can be checked by pasting their HTML into the web screen.

---

© 2026 Teja Jalagari. All rights reserved. See [LICENSE](LICENSE).
