"""GoClip's screen, pressed in a real browser at five sizes: nothing wider than the screen, no script error, every action reaches its address.
python3 tests/goclip_screen.py [folder for pictures] (needs playwright and chromium; the pictures are only for looking)"""
import json, pathlib, sys
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
STILLS = sorted(pathlib.Path(sys.argv[2]).glob("p*.jpg")) if len(sys.argv) > 2 else []
FONT = pathlib.Path(sys.argv[3]).read_bytes() if len(sys.argv) > 3 else b""
PAGE = (ROOT / "app/goclip.html").read_text()
SAAS = PAGE.replace("<head>", '<head><script>window.GOCLIP={base:"/goclip"}</script>')
TITLES = ["Who is Apple Home View for? #mkbhd #apple", "The smart home has 3 parts #mkbhd", "Apple is late, and that is the plan #apple", "Every old iPhone screen in one place", "The doorbell nobody asked for #mkbhd",
          "Why the clock faces you", "One wall, one screen", "The price is the real problem", "Home app, finally fixed"]


def clip(i, **k):
    meta = {"title": TITLES[i], "description": "MKBHD looks at Apple's new home screen and who it is really for.\nFull video by Marques Brownlee: https://youtube.com/watch?v=abc", "hashtags": ["#mkbhd", "#apple", "#smarthome"], "tags": ["mkbhd", "apple", "home view", "smart home"]}
    start = [62, 171, 322, 431, 540, 668, 751, 822, 905][i]
    return {**dict(id=f"c{i}", job_id="j1", n=i + 1, score=94 - 3 * i, duration=38 + i * 2, start_s=start, end_s=start + 38 + i * 2, title=TITLES[i], reason="Opens on a question people already ask, and answers it in 9 seconds.",
        grades='{"hook":92,"flow":88,"value":84,"trend":79}', meta=json.dumps(meta), video_key=f"x{i}-auto.mp4", cut_key=f"x{i}.mp4", thumb_key=f"t{i}.jpg", pro="done", pro_note="", branded="", project="1", fix="", fix_note="", undo="", pro_at="2026-12-23T05:00:00Z",
        shots=[{"at": 3.4, "what": "Apple logo"}], check=None), **k}


CLIPS = [clip(0, undo="[]"), clip(1), clip(2, video_key="x2.mp4"), clip(3, pro="editing", video_key="x3.mp4"), clip(4, fix="editing", fix_note="paper"), clip(5, pro="failed", video_key="x5.mp4"), clip(6), clip(7), clip(8)]
JOBS = [dict(id="j2", title="WVFRM podcast, episode 214.mp4", status="finding moments", note="", rules="{}", creator="", minutes=0),
        dict(id="j1", title="Apple HomeView review.mp4", status="done", note="", rules='{"hashtags":["#TJR"]}', creator="MKBHD", minutes=17),
        dict(id="j3", title="Studio tour.mov", status="failed", note="No speech was found in this video. Your minutes are back.", rules="{}", creator="", minutes=0)]
RES = [dict(id="r1", title="Who is Apple Home View for?", url="https://youtube.com/x", platform="youtube", account_label="Clips", views=1240, likes=31, kept_pct=61.5, edited=1), dict(id="r2", title="The smart home has 3 parts", url="", platform="youtube", account_label="Clips", views=None, likes=None, kept_pct=None, edited=0)]
CHECK = {"verdict": "fail", "items": [{"ok": "pass", "rule": "Hashtag #TJR", "why": ""}, {"ok": "fail", "rule": "At most 45 s long", "why": "the clip is 51 s"}]}


def run(browser, who, w, h, theme="dark"):
    saas, sent, errors = who == "customer", [], []
    state = dict(accounts=[] if saas else [dict(id="a", platform="youtube", label="Clips")], studio_hidden=[], jobs=JOBS, clips=[{**c, "check": CHECK if not saas and c["id"] == "c1" else None} for c in CLIPS], posts=[], brand=False, ai=True, dispatch=True,
        kit=dict(name="GOLIDE", lead="Edited by", color="#E8BC54", caption_color="", caption_look="", logo=0), learned=dict(count=2, need=6, lines=[]), results=RES,
        used=None if saas else dict(done=1, failed=0, minutes=17, on_plan=1, usd=0, rows=[dict(title="Who is it for?", kind="edit", ok=1, minutes=17, payer="plan", usd=None)]), usage=None if saas else dict(used=1e8, limit=3e9, full=False), keep_hours=72)
    acct = dict(name="Ada", email="ada@example.com", plan="starter", plan_name="Starter", terms=False, left=dict(minutes=112, edits=0), longest=60, gb=2, grants=[], spends=[dict(what="Clips: Apple HomeView review.mp4", amount=17, refunded=0, created_at="2026-12-23T09:00:00Z"), dict(what="Clips: Studio tour.mov", amount=6, refunded=1, created_at="2026-12-23T11:00:00Z")], links_on=False, waits=False)

    def answer(r):
        u = r.request.url
        if u.endswith("/goclip/app") or u.endswith("golidee.com/goclip"): return r.fulfill(body=SAAS if saas else PAGE, content_type="text/html")
        if u.endswith(".woff2") and FONT: return r.fulfill(body=FONT, content_type="font/woff2")
        if "/goclip/file" in u: return r.fulfill(body=STILLS[int(u.split("key=t")[1][0]) % len(STILLS)].read_bytes(), content_type="image/jpeg") if STILLS and "key=t" in u else r.fulfill(status=404, body="")
        if u.endswith("/goclip/state"): return r.fulfill(json=state)
        if u.endswith("/goclip/account"): return r.fulfill(json=acct)
        if "/api/" in u:
            sent.append((u.split("/api/goclip/")[1].split("?")[0], r.request.post_data if "upload/part" not in u else "bytes"))
            return r.fulfill(json=dict(ok=True, kit=state["kit"], check=CHECK, queued=1, skipped=0, blocked=[], key="k", upload_id="u", part_size=90 << 20, rewritten=1, clips=1, rules=dict(hashtags=["#A"], must=[], mentions=[], extra="", creator="")))
        return r.abort()

    ctx = browser.new_context(viewport=dict(width=w, height=h), has_touch=w < 1000, color_scheme=theme)
    pg = ctx.new_page(); pg.route("**/*", answer); pg.on("pageerror", lambda e: errors.append(str(e))); pg.on("dialog", lambda d: d.accept())
    pg.add_init_script(f"localStorage.setItem('golide-theme','{theme}')")
    small = []

    def look(name, full=False):
        pg.wait_for_timeout(260)
        assert pg.evaluate("document.documentElement.scrollWidth-innerWidth") <= 0, f"{who} {w} {name}: wider than the screen"
        if w < 1000: small.extend(pg.evaluate("[...document.querySelectorAll('button,a.btn,select,input')].filter(e=>e.offsetParent&&!['checkbox','file'].includes(e.type)&&e.getBoundingClientRect().height<38).map(e=>e.outerHTML.slice(0,90))"))
        if OUT: pg.screenshot(path=str(OUT / f"{who}-{theme}-{w}-{name}.png"), full_page=full)

    base = "https://golidee.com/goclip/app" if saas else "https://studio.golidee.com/goclip"
    pg.goto(base); pg.wait_for_selector(".vrow"); look("home", True)
    pg.click("#menu-open"); look("menu"); pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
    pg.click('.vrow[href="#v/j1"]'); pg.wait_for_selector(".tile"); look("video", w < 1000)
    assert pg.locator("#sheet").is_hidden(); pg.click('.tile .do a[href$="/c1"]')
    pg.wait_for_selector("#sheet h2"); pg.wait_for_timeout(350); look("clip")
    # a refresh keeps the player
    pg.evaluate("document.querySelector('.player video').dataset.same='1'"); pg.evaluate("load()"); pg.wait_for_timeout(200)
    assert pg.evaluate("document.querySelector('.player video').dataset.same") == "1", "the player was drawn again on a refresh"
    pg.click('[aria-label="Next clip"]'); pg.wait_for_timeout(120); assert pg.url.endswith("/c2")
    pg.click('[aria-label="Previous clip"]'); pg.wait_for_timeout(120); assert pg.url.endswith("/c1")
    pg.click('[data-plus="txt:c1"] summary'); look("text"); pg.locator("[data-copytext]").first.click(); pg.click('.seg [data-swap="c1"]'); pg.click('[data-brand="c1"]')
    want = {"clips/c1/swap", "clips/c1/brand"}
    if saas:
        pg.click('[data-plus="look:c1"] summary'); pg.click('[data-lookpick="paper"]'); pg.click('button[data-look="c1"]'); pg.wait_for_timeout(120); want.add("clips/c1/fix")
        assert ("clips/c1/fix", '{"look":"paper"}') in sent
    else:
        pg.click('[data-plus="fx:c1"] summary'); pg.check('[data-keep="h:c1"]'); pg.fill('[data-keep="t:c1"]', "bigger logos"); pg.click('[data-fix="c1"]'); pg.wait_for_timeout(120); want.add("clips/c1/fix")
        pg.click('[data-plus="ck:c1"] summary'); pg.click('[data-check="c1"]'); pg.wait_for_timeout(120); want.add("clips/c1/check")
    pg.click('[data-plus="ln:c1"] summary'); pg.fill('[data-keep="l:c1"]', "https://youtu.be/x"); pg.click('[data-link="c1"]'); pg.wait_for_timeout(120); want.add("clips/c1/link")
    pg.click("[data-close]"); pg.wait_for_timeout(450); assert pg.locator("#sheet").is_hidden() and pg.url.endswith("#v/j1")
    pg.go_back(); pg.wait_for_timeout(150); assert pg.locator(".vrow").first.is_visible(), "one Back from the clips goes home"
    pg.go_forward(); pg.wait_for_timeout(150)
    pg.click('.tile a[href$="/c0"]'); pg.wait_for_timeout(400); pg.mouse.click(3, h // 2); pg.wait_for_timeout(450); assert pg.locator("#sheet").is_hidden(), "a press beside the box closes it"
    pg.click('.tile a[href$="/c0"]'); pg.wait_for_timeout(400); pg.keyboard.press("Escape"); pg.wait_for_timeout(450); assert pg.locator("#sheet").is_hidden()
    pg.click("#video .more summary"); look("more"); pg.click('[data-rules="j1"]'); look("rules"); pg.fill("[data-rulebox] [data-camp]", "https://c"); pg.click("[data-rulebox] [data-readcamp]"); pg.wait_for_timeout(150); pg.click('[data-saverules="j1"]'); want |= {"campaign", "jobs/j1/rules"}
    pg.wait_for_timeout(150); pg.click("#video .more summary"); pg.click('[data-rerun="j1"]'); want.add("jobs/j1/run")
    if not saas:
        pg.click('.pick:has([data-pick="c0"])'); pg.click(".chip"); look("post"); pg.click("#post"); pg.wait_for_timeout(200); want.add("post")
    for v in ["results", "brand"] + (["minutes"] if saas else ["accounts", "used"]):
        pg.evaluate(f"location.hash='{v}'"); look(v)
        if v == "brand": pg.fill("[data-k=name]", "Mine"); pg.click("#kitsave"); pg.wait_for_timeout(100); want.add("kit")
    pg.evaluate("location.hash=''"); pg.wait_for_timeout(100)
    pg.set_input_files("#file", files=[dict(name="talk.mp4", mimeType="video/mp4", buffer=b"0" * 300000)]); look("picked")
    if saas:
        pg.click("#go"); pg.wait_for_timeout(100); assert not any(x[0] == "jobs" for x in sent), "started without the terms"
        pg.check("#terms"); want.add("account/terms")
    pg.click("#go"); pg.wait_for_function("document.querySelector('#go').textContent==='Find clips'"); pg.wait_for_timeout(200); want |= {"upload/start", "upload/part", "upload/complete", "jobs"}
    assert pg.locator("#drop").is_visible() and pg.locator("#chosen").is_hidden()
    pg.evaluate("location.hash='v/j1/c6'"); pg.wait_for_selector("#sheet h2"); pg.wait_for_timeout(350); pg.click('[data-drop="c6"]'); pg.wait_for_timeout(500); want.add("clips/c6/delete")
    assert pg.locator("#sheet").is_hidden()
    pg.click("#video .more summary"); pg.click('[data-del="j1"]'); pg.wait_for_timeout(200); want.add("jobs/j1/delete"); assert pg.locator("#drop").is_visible()
    missing = want - {x[0] for x in sent}
    assert not missing and not errors, (who, w, missing, errors)
    if small: print("low buttons:", who, w, set(small))
    print("ok", who, w, theme, len(want), "actions"); ctx.close()


if __name__ == "__main__":
    if OUT: OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        for who, w, h, theme in [("customer", 390, 844, "dark"), ("customer", 340, 640, "light"), ("customer", 820, 1180, "light"), ("customer", 1100, 760, "dark"), ("customer", 1440, 900, "light"), ("customer", 1440, 900, "dark"), ("owner", 390, 844, "dark"), ("owner", 1440, 900, "dark")]: run(b, who, w, h, theme)
        b.close()
