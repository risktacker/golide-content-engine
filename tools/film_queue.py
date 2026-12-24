"""The week's product films, one after another (owner 2026-12-24: 25 a week, without him).

A film waits when config/films/<name>.json has a "week" and golidee.com/films/<name> does not exist yet. One is started
at a time, never while a daily video's scenes or thumbnail are being written on the same plan. A film that failed twice is
left out; after 3 failures in a row the queue stops, because then it is the engine or the plan's limit, not the film.
From WEEKLY_STOP of the plan's week on, films wait for the reset: past the limit the daily videos would go to the paid API.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

BUSY = ("product-film.yml", "scene-edit.yml", "thumb-edit.yml")
WEEKLY_STOP = 0.85
FAILED = ("failure", "timed_out", "startup_failure")


def choose(films: list[str], made: set[str], runs: list[dict]) -> tuple[str | None, str]:
    """The next film, or None with the reason. `runs`: finished film runs, newest first, as {name, conclusion}."""
    ended = [r for r in runs if r["conclusion"] in (*FAILED, "success")]
    if len(ended) >= 3 and all(r["conclusion"] in FAILED for r in ended[:3]):
        return None, "stopped: the last 3 film runs failed"
    failed = {n: sum(r["name"] == n and r["conclusion"] in FAILED for r in ended) for n in films}
    waiting = [n for n in films if n not in made and failed[n] < 2]
    waiting.sort(key=lambda n: failed[n])
    return (waiting[0], f"{len(waiting)} waiting") if waiting else (None, "nothing waiting")


def week_used(log: str, now: float) -> float:
    """The plan's weekly usage as the last film's log tells it; 0 once that week has been reset."""
    seen = re.findall(r'"seven_day":\{"utilization":([\d.]+),"resetsAt":(\d+)', log)
    return float(seen[-1][0]) if seen and int(seen[-1][1]) > now else 0.0


def gh(path: str) -> dict:
    out = subprocess.run(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/{path}"], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def has_page(name: str) -> bool:
    ask = urllib.request.Request(f"https://golidee.com/films/{name}.jpg", method="HEAD", headers={"user-agent": "golide-film-queue"})
    try:
        with urllib.request.urlopen(ask, timeout=30) as r:
            return r.status == 200
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise


def main() -> None:
    films = [(json.loads(p.read_text(encoding="utf-8")), p.stem) for p in sorted(Path("config/films").glob("*.json"))]
    films = [name for spec, name in sorted(films, key=lambda x: (x[0].get("week", ""), x[0].get("order", 99), x[1])) if spec.get("week")]
    for flow in BUSY:
        for state in ("in_progress", "queued"):
            if gh(f"workflows/{flow}/runs?status={state}&per_page=1")["total_count"]:
                return print(f"::notice::waiting: {flow} is {state}")
    done = gh("workflows/product-film.yml/runs?status=completed&per_page=100")["workflow_runs"]
    if done:
        log = subprocess.run(["gh", "run", "view", str(done[0]["id"]), "--log"], capture_output=True, text=True).stdout
        used = week_used(log, time.time())
        print(f"::notice::the plan's week: {used:.0%} used after the last film")
        if used >= WEEKLY_STOP:
            return print("::notice::waiting for the weekly reset: the rest is kept for the daily videos")
    runs = [{"name": r["display_title"].removeprefix("Product film "), "conclusion": r["conclusion"]}
            for r in done]
    name, why = choose(films, {n for n in films if has_page(n)}, runs)
    print(f"::notice::{name or 'none'}: {why}")
    if name:
        subprocess.run(["gh", "workflow", "run", "product-film.yml", "-f", f"film={name}"], check=True)


if __name__ == "__main__":
    main()
