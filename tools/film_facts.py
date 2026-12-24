"""A client film started in Studio from a website alone (2026-12-24): what he typed, and the facts read from the site.

    film_facts.py brief <brief.json>                      what Studio sent is usable
    film_facts.py check <facts.json>                      the reader's answer is complete (its own gate)
    film_facts.py join  <brief.json> <facts.json> <out>   the film's config, as config/films/<name>.json
"""
import json
import re
import sys
from pathlib import Path

NEED = ("product", "about", "kind", "for", "problem")


def brief(d):
    if not re.fullmatch(r"https://[^\s/]+\.[a-z]{2,}(/\S*)?", str(d.get("site", "")), re.I):
        return ["the brief has no website"]
    return []


def check(d):
    wrong = [f"{k} is missing" for k in NEED if not str(d.get(k, "")).strip()]
    facts = d.get("facts")
    if not isinstance(facts, list) or not 4 <= len(facts) <= 14 or not all(isinstance(f, str) and f.strip() for f in facts):
        wrong.append("facts must be a list of 4 to 10 sentences")
    if len(str(d.get("about", ""))) > 70:
        wrong.append("about is longer than 70 characters")
    return wrong


def join(b, f):
    note = str(b.get("note", "")).strip()
    return {"product": f["product"], "site": b["site"], "seconds": 20, "mood": "upbeat",
            **{k: str(f[k]).strip() for k in ("about", "kind", "for", "problem")},
            "contact": str(b.get("contact") or f.get("contact") or "").strip(),
            "facts": [x.strip() for x in f["facts"]] + ([f"What the owner wants shown: {note}"] if note else []), "pictures": []}


if __name__ == "__main__":
    load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
    what, *paths = sys.argv[1:]
    if what == "join":
        Path(paths[2]).write_text(json.dumps(join(load(paths[0]), load(paths[1])), indent=1, ensure_ascii=False), encoding="utf-8")
        raise SystemExit
    try:
        wrong = {"brief": brief, "check": check}[what](load(paths[0]))
    except (OSError, ValueError) as e:
        wrong = [f"{paths[0]}: {e}"]
    print("\n".join(wrong) or "ok")
    raise SystemExit(bool(wrong))
