#!/usr/bin/env python3
"""
Execute every query in queries.sql against fake_reviews.db and capture the real
output. Writes results.json, which build_pdf.py renders into the report.

Usage: python3 run_queries.py
"""
import json
import os
import re
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "fake_reviews.db")
SQL_FILE = os.path.join(BASE, "queries.sql")
OUT = os.path.join(BASE, "results.json")

HEADER = re.compile(r"^-- Q(\d+) \| (.+?)\s*$")
RULE = re.compile(r"^--\s*-{3,}\s*$")


def parse(path):
    sections, cur = [], None
    with open(path, encoding="utf-8") as fh:
        for line in fh.read().splitlines():
            m = HEADER.match(line)
            if m:
                cur = {"n": int(m.group(1)), "title": m.group(2).strip(),
                       "answers": "", "why": [], "sql": []}
                sections.append(cur)
                continue
            if cur is None:
                continue
            if line.startswith("-- ANSWERS:"):
                cur["answers"] = line[len("-- ANSWERS:"):].strip()
            elif line.startswith("-- WHY+"):
                cur["why"].append(line[len("-- WHY+"):].strip())
            elif line.startswith("-- WHY:"):
                cur["why"].append(line[len("-- WHY:"):].strip())
            elif RULE.match(line) or line.startswith("-- ====="):
                continue
            else:
                cur["sql"].append(line)
    for s in sections:
        s["sql"] = "\n".join(s["sql"]).strip().rstrip(";").rstrip()
    return sections


def main():
    sections = parse(SQL_FILE)
    if len(sections) != 12:
        raise SystemExit(f"expected 12 queries, parsed {len(sections)}")

    conn = sqlite3.connect(DB)
    conn.execute("PRAGMA foreign_keys = ON")
    out = []
    for s in sections:
        cur = conn.execute(s["sql"])
        cols = [d[0] for d in cur.description]
        rows = cur.fetchall()
        out.append({**s, "columns": cols, "rows": rows})
        print(f"\n===== Q{s['n']}: {s['title']}")
        print(f"      {s['answers']}")
        print(f"      {len(rows)} rows x {len(cols)} cols")
        for r in rows[:4]:
            print("      " + " | ".join(str(v) for v in r))
        if len(rows) > 4:
            print(f"      ... {len(rows) - 4} more")
        if not rows:
            raise SystemExit(f"Q{s['n']} returned no rows")
    conn.close()

    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    print(f"\nwrote {OUT} with {len(out)} query results")


if __name__ == "__main__":
    main()
