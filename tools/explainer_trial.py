"""TRIAL: an explainer Short made with the repos (owner 2026-12-15). Real pages captured on the runner, a hand-written
storyboard (trials are free), Remotion renders stills and the silent cut. Usage: python tools/explainer_trial.py out/"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from golide_engine.edit import shotcraft as sc            # noqa: E402
from golide_engine.engine import source_capture as cap    # noqa: E402

PAGES = [
    {"url": "https://github.com/remotion-dev/remotion", "title": "Remotion", "claims": ["Make videos programmatically"]},
    {"url": "https://github.com/Vincentwei1021/video-shotcraft", "title": "Video ShotCraft", "claims": ["shot cards"]},
    {"url": "https://golidee.com/ai-tools", "title": "GOLIDE AI tools", "claims": ["AI tools"]},
]
LINES = [  # (text, seconds)
    ("I gave Claude 7 repos and asked for a video.", 3.2),
    ("The first one is Remotion: it makes videos programmatically.", 4.0),
    ("Video ShotCraft brings the shot cards.", 3.4),
    ("125 shots, ready to use.", 2.6),
    ("And every tool it names, it shows for real.", 3.6),
    ("Like our own page at golidee.com.", 3.4),
]


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    log = cap.capture({"claims": [], "title": ""}, out / "pages", leads=PAGES)
    got = {e["url"]: e for e in log if e.get("ok")}
    def page(url: str, focus: str, label: str) -> dict:
        e = got.get(url)
        if not e:
            return {"kind": "title", "words": label}
        return {"kind": "page", "focus": focus, "label": label,
                "source": dict(e, file=str(out / "pages" / e["full"]), width=1440)}
    rows = [
        {"kind": "title", "words": "I gave Claude *7* repos", "sub": "and asked for a video"},
        page(PAGES[0]["url"], "Make videos programmatically", "github.com/remotion-dev/remotion"),
        page(PAGES[1]["url"], "shot cards", "github.com/Vincentwei1021/video-shotcraft"),
        {"kind": "number", "value": "125", "label": "shots, ready to use"},
        {"kind": "title", "words": "Every tool it names, shown *for real*"},
        page(PAGES[2]["url"], "AI tools", "golidee.com/ai-tools"),
    ]
    t, lines, words = 0.0, [], []
    for text, secs in LINES:
        lines.append({"start": t, "end": t + secs})
        ws = text.split()
        for i, w in enumerate(ws):
            a = t + secs * i / len(ws)
            words.append({"word": w, "start": a, "end": a + secs / len(ws) * 0.9})
        t += secs
    goli = {"src": "assets/goli3d/full/talk/happy.png", "x": 300, "y": 1230, "h": 690}
    props = sc.build(rows, lines, words, layout="short", goli=goli)
    (out / "pages.json").write_text(json.dumps(log, indent=1))
    browser = sys.argv[2] if len(sys.argv) > 2 else None
    frames = [int((l["start"] + (l["end"] - l["start"]) * 0.6) * sc.FPS) for l in lines]
    sc.render(props, out / "trial.mp4", browser=browser, stills=frames)
    sc.render(props, out / "trial.mp4", browser=browser)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
