"""Studio's "Your own video" form, pressed in a real browser (run by hand: python tests/own_video_screen.py [shot.png]). A large file goes up in parts, a dropped
part is sent again, and My video asks for nothing but the video."""
import glob
import json
import re
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

APP = Path(__file__).resolve().parents[1] / "app"
web = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(APP)))
threading.Thread(target=web.serve_forever, daemon=True).start()
sent, parts = [], []


def api(route):
    url, r = route.request.url, route.request
    if "/upload/start" in url:
        return route.fulfill(json={"key": "temp/goclip/source/k-phone.mov", "upload_id": "u", "part_size": 1000})
    if "/upload/part" in url:
        n = int(re.search(r"part=(\d+)", url)[1])
        parts.append(n)
        return route.fulfill(status=500, json={"error": "dropped"}) if parts.count(2) == 1 and n == 2 else route.fulfill(json={"part_number": n, "etag": f"e{n}"})
    if "/upload/complete" in url:
        assert [p["part_number"] for p in json.loads(r.post_data)["parts"]] == [1, 2, 3]
        return route.fulfill(json={"key": "temp/goclip/source/k-phone.mov"})
    if url.endswith("/api/external-videos"):
        sent.append(json.loads(r.post_data))
        return route.fulfill(json={"id": "x"})
    return route.fulfill(json={})


with sync_playwright() as p:
    found = glob.glob("/opt/pw-browsers/chromium-*/chrome-linux*/chrome")
    page = p.chromium.launch(executable_path=found[0] if found else None).new_page(viewport={"width": 420, "height": 1500})
    page.route("**/api/**", api)
    page.goto(f"http://127.0.0.1:{web.server_port}/index.html#production")
    page.wait_for_timeout(500)
    page.evaluate("document.querySelectorAll('.view').forEach(v => v.classList.toggle('active', v.contains(document.querySelector('#external-form'))))")
    page.evaluate("document.querySelector('#external-toggle').click()")
    pick = lambda name, value: page.evaluate(f"(() => {{ const i = document.querySelector('input[name=\"{name}\"][value=\"{value}\"]'); i.click(); }})()")
    shown = lambda s: page.evaluate(f"getComputedStyle(document.querySelector('{s}')).display !== 'none'")
    assert shown("#ext-script-row") and not shown("#ext-video-pick")
    pick("ext-voice-kind", "video")
    for gone in ("#ext-script-row", "#ext-ref-pick", "#ext-ref-link-row", "#ext-style", "#ext-looks", "#ext-voice-pick"):
        assert not shown(gone), gone
    assert shown("#ext-video-pick") and shown("#ext-video-note")
    submit = lambda: page.evaluate("document.querySelector('#external-form').requestSubmit()")
    submit()
    assert page.inner_text("#ext-status") == "Choose your video."
    page.set_input_files("#ext-video", {"name": "phone.mov", "mimeType": "video/quicktime", "buffer": b"x" * 2500})
    submit()
    assert "Choose the format" in page.inner_text("#ext-status")
    pick("ext-format", "long")
    if len(sys.argv) > 1:                          # the loading screen waits for the fonts and data this page does not have
        page.evaluate("document.querySelectorAll('body > *').forEach(e => { if (getComputedStyle(e).position === 'fixed') e.remove(); })")
        page.locator("#external-panel").screenshot(path=sys.argv[1])
    submit()
    page.wait_for_function("document.querySelector('#ext-status').textContent.startsWith('Building now')", timeout=15000)
    assert page.locator('#external-form').is_hidden() and page.get_attribute('#external-toggle','aria-expanded') == 'false' and page.locator('#ext-status').is_visible(), 'started: the panel folds, its line stays'
    assert parts == [1, 2, 2, 3] and sent[0]["voice"] == "video" and sent[0]["video_ref"] == "r2://temp/goclip/source/k-phone.mov" and sent[0]["format"] == "long"
    assert shown("#ext-script-row") and not shown("#ext-video-pick")        # the next video starts fresh
print("ok")
