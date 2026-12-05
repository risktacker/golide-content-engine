"""Preview of the thumbnail art director (owner 2026-12-03): 3 designs + the critic's fix for a title, from real pages
captured here. Writes preview/art-*.jpg, preview/final.jpg and preview/log.jsonl."""
import json
import sys
from pathlib import Path

from golide_engine.providers.registry import ProviderRegistry
from golide_engine.vector import thumb_art


def main() -> None:
    args = json.loads(sys.argv[1])
    out = Path("preview")
    out.mkdir(exist_ok=True)
    shots = []
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1280, "height": 800})
        for i, url in enumerate(args.get("pages") or []):
            try:
                pg.goto(url, wait_until="domcontentloaded", timeout=30000)
                pg.wait_for_timeout(3000)
                f = out / f"page-{i}.png"
                pg.screenshot(path=str(f))
                shots.append(f)
            except Exception as exc:  # noqa: BLE001
                print("page failed", url, exc)
        b.close()
    log = open(out / "log.jsonl", "w")

    def say(e):
        print(json.dumps(e))
        log.write(json.dumps(e) + "\n")

    art = thumb_art.art_story(args["title"], args.get("hook", ""), args.get("words", ""), args.get("brands") or [],
                              shots, outfit=args.get("outfit", "royal"), about=args.get("about"))
    if args.get("designs"):
        # hand-written designs (free, no model call): drawn in order, the first clean one is the thumbnail
        for i, d in enumerate(args["designs"]):
            img, hits = thumb_art.draw(d, art)
            img.save(out / f"art-{i + 1}.jpg", quality=90)
            say({"status": "hand_design", "design": i, "collisions": hits[:6]})
            if not hits and not (out / "final.jpg").exists():
                img.save(out / "final.jpg", quality=92)
                say({"picked": f"hand:{i}"})
        if not (out / "final.jpg").exists():
            raise SystemExit("every hand design collides")
        return
    text = ProviderRegistry(Path("config") / "providers.json").text(live=True)
    style = thumb_art.make(text, art, out / "final.jpg", model_url=args.get("model_url", ""),
                           model_title=args.get("model_title", ""), keep=out, log=say)
    say({"picked": style})


if __name__ == "__main__":
    main()
