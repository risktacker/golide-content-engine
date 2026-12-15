"""TRIAL: an explainer made the repos' way (owner 2026-12-15). Pages captured with ShotCraft's capture-template, each
named element shown with the crash-zoom-punch demo; a hand-written storyboard (trials are free). Long (16:9), the
format ShotCraft's demos are made for. Usage: python tools/explainer_trial.py out/ [chrome]"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from golide_engine.edit import shotcraft as sc  # noqa: E402

ROWS = [
    ({"kind": "title", "words": "I gave Claude *7* repos", "sub": "and asked for a video"}, 3.2),
    ({"kind": "crashzoom", "page": "remotion", "url": "https://github.com/remotion-dev/remotion",
      "eyebrow": "Repo 1 · Remotion", "big": "React",
      "line1": "videos written as code", "line2": "rendered frame by frame"}, 4.6),
    ({"kind": "crashzoom", "page": "shotcraft", "url": "https://github.com/Vincentwei1021/video-shotcraft",
      "eyebrow": "Repo 2 · Video ShotCraft", "big": "125",
      "line1": "ready-made shots", "line2": "real pages, beat sync, sound"}, 4.6),
    ({"kind": "title", "words": "Every tool it names, shown *for real*"}, 3.2),
    ({"kind": "crashzoom", "page": "golide", "url": "https://golidee.com/ai-tools", "selector": "main article",
      "eyebrow": "golidee.com", "big": "Free", "line1": "every tool we use", "line2": "logos, prices, workflows"}, 4.6),
]


def main(out: Path, browser: str | None) -> None:
    out = out.resolve(); out.mkdir(parents=True, exist_ok=True)
    rows = [r for r, _ in ROWS]
    # production's route: the capture-template twice (card-rule pick, then its own element cutout)
    found = sc.capture_targets({r["page"]: r["url"] for r in rows if r["kind"] == "crashzoom"}, out / "pages")
    layout = found
    for row in rows:
        if row["kind"] == "crashzoom" and row["page"] in found:
            p = found[row["page"]]
            row["data"] = {"src": sc._asset(p["full"], None), "pageH": p["pageH"], "card": p["card"],
                           "hires": sc._asset(p["hires"], None), "url": row["url"].split("//")[-1],
                           "eyebrow": row["eyebrow"], "big": row["big"], "line1": row["line1"], "line2": row["line2"]}
    t, lines, words = 0.0, [], []
    for row, secs in ROWS:
        lines.append({"start": t, "end": t + secs})
        text = row.get("words") or f"{row.get('eyebrow')}: {row.get('line1')}"
        ws = text.replace("*", "").split()
        for i, w in enumerate(ws):
            a = t + secs * i / len(ws)
            words.append({"word": w, "start": a, "end": a + secs / len(ws) * 0.9})
        t += secs
    props = sc.build(rows, lines, words, layout="long")
    (out / "layout.json").write_text(json.dumps(layout, indent=1))
    frames = [int(l["start"] * sc.FPS) + o for l in lines for o in (100,)]
    sc.render(props, out / "trial.mp4", browser=browser, stills=frames)
    sc.render(props, out / "trial.mp4", browser=browser)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else None)
