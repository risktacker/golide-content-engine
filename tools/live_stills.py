"""Screenshots of the live golidee.com front page's free 3D blocks (owner 2026-12-01 check)."""
import sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
    for name, vp in (("desktop", {"width": 1366, "height": 900}), ("phone", {"width": 390, "height": 844})):
        pg = b.new_page(viewport=vp)
        pg.on("pageerror", lambda e: print("pageerror:", str(e)[:200], flush=True))
        t0 = time.time(); pg.goto("https://golidee.com/", wait_until="domcontentloaded")
        pg.wait_for_function("() => !document.querySelector('.entry-splash')", timeout=15000)
        print(name, "splash gone after", round(time.time() - t0, 1), "s", flush=True)
        pg.screenshot(path=str(out / f"{name}-top.png"))
        pg.locator("#free-3d").scroll_into_view_if_needed(); time.sleep(12)
        pg.screenshot(path=str(out / f"{name}-blocks.png"))
        btn = pg.locator("#free-3d button", has_text="Padlock")
        if btn.count():
            btn.first.click(); time.sleep(10); pg.screenshot(path=str(out / f"{name}-picked.png"))
    b.close()
