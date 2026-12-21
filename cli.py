"""Command line.

  python cli.py check --url https://www.example.com/page --brand Example -q "best x for y" -q "is x good for y"
  python cli.py batch pages.csv          # columns: url,brand,questions (questions separated by |)
  python cli.py history https://www.example.com/page
"""
import argparse
import csv
import json
import pathlib
import re

from lra import agent, store
from lra.report import COPYRIGHT, change_request


def _save_report(result: dict, out_dir: str) -> pathlib.Path:
    out = pathlib.Path(out_dir)
    out.mkdir(exist_ok=True)
    name = re.sub(r"[^a-z0-9]+", "-", (result["brand"] + "-" + result["url"]).lower()).strip("-")[:80]
    path = out / f"{name}.md"
    path.write_text(change_request(result), encoding="utf-8")
    (out / f"{name}.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def main():
    ap = argparse.ArgumentParser(description=f"LLM Readiness Agent. {COPYRIGHT}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="check one page")
    c.add_argument("--url", required=True)
    c.add_argument("--brand", required=True)
    c.add_argument("-q", "--question", action="append", required=True)
    c.add_argument("--out", default="reports")

    b = sub.add_parser("batch", help="check many pages from a CSV file")
    b.add_argument("csv")
    b.add_argument("--out", default="reports")

    h = sub.add_parser("history", help="show past scores for a page")
    h.add_argument("url")

    a = ap.parse_args()
    if a.cmd == "check":
        r = agent.run(a.url, a.brand, a.question)
        print("Change request saved to", _save_report(r, a.out))
    elif a.cmd == "batch":
        with open(a.csv, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        for i, row in enumerate(rows, 1):
            print(f"\n[{i}/{len(rows)}] {row['url']}")
            try:
                r = agent.run(row["url"], row["brand"], row["questions"].split("|"))
                print("Saved", _save_report(r, a.out))
            except Exception as e:  # keep going if one page fails
                print("Failed:", e)
    elif a.cmd == "history":
        for run in store.history(a.url):
            print(f"{run['run_at']}  score {run['total']:>3}/100  brand cited {int(run['brand_cited_share'] * 100)}%")


if __name__ == "__main__":
    main()
