"""The week's product films, one after another (owner 2026-12-24: 25 a week, without him).

A film waits when config/films/<name>.json has a "week" and golidee.com/films/<name> does not exist yet. Three are
made at a time, none started while a daily video's scenes or thumbnail are being written on the same plan. A film that failed twice is
left out; after 3 failures in a row the queue stops, because then it is the engine or the plan's limit, not the film.
"""
from __future__ import annotations

import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

BUSY = ("scene-edit.yml", "thumb-edit.yml")
AT_ONCE = 3          # owner 2026-12-24, 21:55: finish the week fast; each film has its own machine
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


def only_unsaved(jobs: list[dict], saves: list[str | None]) -> bool:
    """The film itself is finished and stored, only its page is missing: save it, never make it again (2026-12-24, posy).
    `saves`: how earlier saves of it ended; after 2 that failed the film is made again."""
    return any(j["name"] == "deliver" and j["conclusion"] == "success" for j in jobs) and sum(c != "success" for c in saves) < 2


def main() -> None:
    films = [(json.loads(p.read_text(encoding="utf-8")), p.stem) for p in sorted(Path("config/films").glob("*.json"))]
    films = [name for spec, name in sorted(films, key=lambda x: (x[0].get("week", ""), x[0].get("order", 99), x[1])) if spec.get("week")]
    for flow in BUSY:
        for state in ("in_progress", "queued"):
            if gh(f"workflows/{flow}/runs?status={state}&per_page=1")["total_count"]:
                return print(f"::notice::waiting: {flow} is {state}")
    made_runs = gh("workflows/product-film.yml/runs?per_page=100")["workflow_runs"]
    save_runs = gh("workflows/film-to-site.yml/runs?per_page=50")["workflow_runs"]
    film_of = lambda r: r["display_title"].removeprefix("Product film ").rsplit("/films/", 1)[-1]
    making = {film_of(r) for r in made_runs if r["status"] != "completed"}
    busy = making | {film_of(r) for r in save_runs if r["status"] != "completed"}
    done = [r for r in made_runs if r["status"] == "completed"]
    runs = [{"name": film_of(r), "conclusion": r["conclusion"]} for r in done]
    made = {n for n in films if n in busy or has_page(n)}
    room = AT_ONCE - len(making)
    while True:
        name, why = choose(films, made, runs)
        print(f"::notice::{name or 'none'}: {why}, {room} free")
        if not name:
            return
        made.add(name)
        last = next((r for r in done if film_of(r) == name), None)
        saves = [r["conclusion"] for r in save_runs if last and film_of(r) == name and r["status"] == "completed" and r["created_at"] > last["created_at"]]
        if last and only_unsaved(gh(f"runs/{last['id']}/jobs")["jobs"], saves):
            print(f"::notice::{name} is finished: only its page is made")
            subprocess.run(["gh", "workflow", "run", "film-to-site.yml", "-f", f"name={name}", "-f", f"r2=trials/film-{name}.mp4"], check=True)
        elif room > 0:
            subprocess.run(["gh", "workflow", "run", "product-film.yml", "-f", f"film={name}"], check=True)
            room -= 1
        else:
            return


if __name__ == "__main__":
    main()
