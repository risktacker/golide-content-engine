"""Preview of the thumbnail pipeline (owner 2026-12-02, approved to build, not live): the same three videos, each
scanned from its model thumbnail and assembled layer by layer. OUT/new-N.png, OUT/compare-N.png, OUT/plan-N.json,
OUT/report.json (the numbers each one passed or failed)."""
import json
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from golide_engine.goli3d.kits import KITS, current  # noqa: E402
from golide_engine.providers.openai_text import OpenAITextProvider  # noqa: E402
from golide_engine.thumbs import pipeline as P  # noqa: E402
from golide_engine.thumbs import scan as S  # noqa: E402
from golide_engine.vector import thumb3d as T3  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "thumbs-out")
OUT.mkdir(parents=True, exist_ok=True)
TMP = T3.workdir()
KIT = {"outfit": current(), "glasses": KITS[current()]}

MAIN_LOGO = {1: "Claude", 2: "Claude", 3: "DeepSeek"}
JOBS = [
    ("5Qzx2lgvnn4", "q_xzWupunSY",
     "OUR TITLE: How a Faceless Channel Makes $120/Day (Built in 2 Hours with AI)\nOUR BIG WORDS: FACELESS\n"
     "OUR LOGOS: Claude, YouTube\nOUR FACTS: Alan Becker's stickman videos: 28 million views, 20 million views, every "
     "video of the last year over 10 million views; $120 a day reported by the creator."),
    ("Er6IZWoVGnc", "O_-QoxNBDX0",
     "OUR TITLE: Claude Artifacts Just Got a Huge Upgrade (artifacts install as desktop apps)\nOUR BIG WORDS: Claude "
     "apps\nOUR LOGOS: Claude, Apple\nOUR FACTS: artifacts install as apps on Mac and Windows."),
    ("h4QY7d-OFe0", "ihElfZhR-eI",
     "OUR TITLE: DeepSeek + REA Cloned Claude Code for FREE (Full Build)\nOUR BIG WORDS: CLAUDE CODE / CLONED / FREE\n"
     "OUR LOGOS: Claude, DeepSeek\nOUR FACTS: an open clone of Claude Code running on DeepSeek, free."),
]

writer = OpenAITextProvider("gpt-5.6-sol", "medium")
only = [int(a) for a in sys.argv[2:]] or [1, 2, 3]
report = []
for i, (ours, model_id, story) in enumerate(JOBS, 1):
    if i not in only:
        continue
    url = f"https://i.ytimg.com/vi/{model_id}/maxresdefault.jpg"
    model = S.fetch(url)
    plan_file = OUT / f"plan-{i}.json"
    plan = json.loads(plan_file.read_text()) if plan_file.exists() else S.scan(writer, url, story)
    plan_file.write_text(json.dumps(plan, indent=1))
    if os.environ.get("SCAN_ONLY"):
        continue
    img, problems = P.make(json.loads(json.dumps(plan)), model, KIT, OUT / f"new-{i}.png", TMP, main_logo=MAIN_LOGO[i])
    try:
        old = S.fetch(f"https://i.ytimg.com/vi/{ours}/maxresdefault.jpg")
    except Exception:  # noqa: BLE001 - that video is gone
        old = Image.new("RGB", (1280, 720), (40, 40, 40))
    sheet = Image.new("RGB", (1960, 400), (12, 12, 12))
    d = ImageDraw.Draw(sheet)
    for k, (label, im) in enumerate((("MODEL", model), ("OURS (old)", old), ("NEW", img))):
        sheet.paste(im.resize((640, 360)), (k * 660, 34))
        d.text((k * 660 + 8, 10), label, fill="white")
    sheet.save(OUT / f"compare-{i}.png")
    report.append({"n": i, "problems": problems, "why": plan.get("why_it_works"), "weakness": plan.get("weakness")})
    print(json.dumps(report[-1]), flush=True)
    for f in list(OUT.glob("*.raw.png*")):
        f.unlink()
(OUT / "report.json").write_text(json.dumps(report, indent=1))
