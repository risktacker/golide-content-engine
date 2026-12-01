"""Stills of the free library pages served locally as on marketplace.golidee.com (owner 2026-12-01 preview)."""
import functools, http.server, sys, threading, time
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from free_library_export import export


def main(out: str) -> None:
    site = Path("/tmp/site"); free = site / "free"
    export(free)
    (free / "block").mkdir(exist_ok=True)
    (free / "block" / "index.html").write_text((free / "block.html").read_text())
    import urllib.request
    (site / "marketplace-assets").mkdir(exist_ok=True)
    for f in ("tokens.css", "golide-logo.png"):
        try:
            (site / "marketplace-assets" / f).write_bytes(urllib.request.urlopen(f"https://marketplace.golidee.com/marketplace-assets/{f}", timeout=20).read())
        except Exception as e:
            print("asset", f, e)
    (site / "fonts").mkdir(exist_ok=True)
    try:
        (site / "fonts" / "Geist-Variable.woff2").write_bytes(urllib.request.urlopen("https://marketplace.golidee.com/fonts/Geist-Variable.woff2", timeout=20).read())
    except Exception as e:
        print("font", e)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(site))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8765), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    Path(out).mkdir(parents=True, exist_ok=True)
    shots = []
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
        pg = b.new_page(viewport={"width": 1280, "height": 900})
        pg.on("console", lambda m: print("console:", m.text[:300], flush=True))
        pg.on("pageerror", lambda e: print("pageerror:", str(e)[:300], flush=True))
        for bid in ("metaphor-scales", "metaphor-funnel", "metaphor-stack", "metaphor-cycle", "metaphor-iceberg", "metaphor-transform"):
            pg.goto(f"http://127.0.0.1:8765/free/block/?id={bid}")
            time.sleep(9)
            p = Path(out) / f"block-{bid}.png"; pg.screenshot(path=str(p)); shots.append(p)
            print("shot", bid, flush=True)
        pg.set_viewport_size({"width": 1280, "height": 2600})
        pg.goto("http://127.0.0.1:8765/free/index.html")
        time.sleep(5)
        p = Path(out) / "library.png"; pg.screenshot(path=str(p), full_page=True); shots.append(p)
        b.close()
    print("done", [s.name for s in shots])


if __name__ == "__main__":
    main(sys.argv[1])
