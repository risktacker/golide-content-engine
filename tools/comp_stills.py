"""Still frames of a composition straight from its bundle (owner 2026-12-01: a preview without waiting for filming).

Seeks the page to each time and saves a screenshot; the live 3D layers draw on the seek."""
import sys, tarfile, tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright


def main(bundle: str, out: str, w: int, h: int, times: list[float]) -> None:
    work = Path(tempfile.mkdtemp())
    with tarfile.open(bundle) as tf:
        tf.extractall(work)
    index = next(work.rglob("index.html"))
    Path(out).mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
        page = b.new_page(viewport={"width": w, "height": h})
        page.add_init_script("window.__timelines = {};")
        page.goto(index.as_uri())
        page.wait_for_function("() => !!(window.__timelines && window.__timelines.main)", timeout=300000)
        page.wait_for_function("() => !window.__liveWaits || window.__liveWaits.length === 0 || window.__g3dReady !== false", timeout=300000)
        page.evaluate("() => Promise.all(window.__liveWaits || [])")
        for t in times:
            page.evaluate("(t) => { window.__hf && window.__hf.seek ? window.__hf.seek(t) : window.__timelines.main.seek(t, false); }", t)
            page.wait_for_timeout(1500)
            page.screenshot(path=f"{out}/t{t:06.2f}.png")
            print("still", t, flush=True)
        b.close()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), [float(x) for x in sys.argv[5].split(",")])
