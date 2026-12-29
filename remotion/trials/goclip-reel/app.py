"""GoClip's screen, pressed in a real browser at five sizes: nothing wider than the screen, no script error, every action reaches its address.
python3 tests/goclip_screen.py [folder for pictures] (needs playwright and chromium; the pictures are only for looking)"""
import json, pathlib, sys
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path("/home/claude/golide-content-engine")
OUT = None
STILLS = sorted(pathlib.Path("p").glob("p*.jpg"))
FONT = b""
PAGE = (ROOT / "app/goclip.html").read_text()
SAAS = PAGE.replace("<head>", '<head><script>window.GOCLIP={base:"/goclip"}</script>')
TITLES = ["The watch face on your wall", "The smart home has 3 parts", "Is the new phone faster?", "What is new this year", "One screen for the home", "Your clock, your way", "The new design", "Fast is not new", "Works with LG"]
OLD = ["Who is Apple Home View for? #mkbhd #apple", "The smart home has 3 parts #mkbhd", "Apple is late, and that is the plan #apple", "Every old iPhone screen in one place", "The doorbell nobody asked for #mkbhd",
          "Why the clock faces you", "One wall, one screen", "The price is the real problem", "Home app, finally fixed"]


def clip(i, **k):
    meta = {"title": TITLES[i], "description": "MKBHD looks at Apple's new home screen and who it is really for.\nFull video by Marques Brownlee: https://youtube.com/watch?v=abc", "hashtags": ["#mkbhd", "#apple", "#smarthome"], "tags": ["mkbhd", "apple", "home view", "smart home"]}
    start = [62, 171, 322, 431, 540, 668, 751, 822, 905][i]
    return {**dict(id=f"c{i}", job_id="j1", n=i + 1, score=94 - 3 * i, duration=38 + i * 2, start_s=start, end_s=start + 38 + i * 2, title=TITLES[i], reason="Opens on a question people already ask, and answers it in 9 seconds.",
        grades='{"hook":92,"flow":88,"value":84,"trend":79}', meta=json.dumps(meta), video_key=f"x{i}-auto.mp4", cut_key=f"x{i}.mp4", thumb_key=f"t{i}.jpg", pro="done", pro_note="", branded="", project="1", fix="", fix_note="", undo="", pro_at="2026-12-23T05:00:00Z",
        shots=[{"at": 3.4, "what": "Apple logo"}], check=None), **k}


CLIPS = [clip(0, undo="[]"), clip(1, second="ready"), clip(2), clip(3), clip(4), clip(5), clip(6), clip(7), clip(8)]
JOBS = [dict(id="j2", title="WVFRM podcast, episode 214.mp4", status="finding moments", note="", rules="{}", creator="", minutes=0),
        dict(id="j1", title="Apple HomeView review.mp4", status="done", note="", rules='{"hashtags":["#TJR"]}', creator="MKBHD", minutes=17),
        dict(id="j3", title="Studio tour.mov", status="failed", note="No speech was found in this video. Your minutes are back.", rules="{}", creator="", minutes=0)]
RES = [dict(id="r1", title="Who is Apple Home View for?", url="https://youtube.com/x", platform="youtube", account_label="Clips", views=1240, likes=31, kept_pct=61.5, edited=1), dict(id="r2", title="The smart home has 3 parts", url="", platform="youtube", account_label="Clips", views=None, likes=None, kept_pct=None, edited=0)]
CHECK = {"verdict": "fail", "items": [{"ok": "pass", "rule": "Hashtag #TJR", "why": ""}, {"ok": "fail", "rule": "At most 45 s long", "why": "the clip is 51 s"}]}


PLANS = [dict(id="starter", name="Starter", price=15, minutes=150, longest=60, links=15, active=2, social=True), dict(id="pro", name="Pro", price=49, minutes=300, longest=90, links=30, active=5, social=True)]


def customer(pg, look, sent, acct, want):
    """What only a customer has: the link with its part, posting one clip, and the card at a limit (owner 2026-12-25)."""
    pg.fill("#link", "https://youtu.be/abcdefghijk"); pg.wait_for_selector("#part:visible"); look("link")
    assert pg.inner_text("#partsay") == "Clip 0:00 to 1:00:00" and "Uses 60 of your 112" in pg.inner_text("#partuse")
    pg.evaluate("document.querySelector('#pto').value=5400;document.querySelector('#pto').oninput()")
    assert pg.inner_text("#partsay") == "Clip 30:00 to 1:30:00", "the part moves, it never grows past the plan"
    assert "1 hour 30 minutes long" in pg.inner_text("#partwhy")
    pg.fill("#tfrom", "10:00"); pg.press("#tfrom", "Enter"); assert pg.inner_text("#partsay") == "Clip 10:00 to 1:10:00" and pg.input_value("#tto") == "1:10:00", "a typed time moves the part"
    pg.fill("#tto", "1:30:00"); pg.press("#tto", "Enter"); assert pg.inner_text("#partsay") == "Clip 30:00 to 1:30:00"
    pg.click("#partmore"); look("upgrade"); assert pg.locator("#up a").count() == 1 and pg.locator('#up a[href="/checkout/goclip-pro"]').count() == 1, "only a plan that clips more at once"
    pg.keyboard.press("Escape"); assert pg.locator("#up").is_hidden()
    pg.check("#terms"); pg.click("#go"); pg.wait_for_function("document.querySelector('#go').textContent==='Find clips'"); pg.wait_for_timeout(150)
    job = json.loads([b for a, b in sent if a == "jobs"][-1]); assert job["part"] == {"from": 1800, "to": 5400} and job["source_url"].endswith("abcdefghijk"); sent[:] = [x for x in sent if x[0] != "jobs"]
    pg.evaluate("location.hash='v/j1/c1'"); pg.wait_for_selector("#sheet h2"); pg.wait_for_timeout(350); pg.locator("#sheet .chip").first.check() if not pg.locator("#sheet .chip input").first.is_checked() else None
    n = len(sent); pg.click('[data-postone="c1"]'); pg.wait_for_timeout(150); assert any(a == "post" and '"c1"' in b and "mine:youtube" in b for a, b in sent[n:])
    # the same person on Free: posting and more minutes open the card, never a login
    keep = dict(acct); acct.update(plan="free", plan_name="Free", price=0, minutes_month=20, bought=False, paid_until="", payments=[], social=False, longest=20, gb=1, links=2, links_left=0, left=dict(minutes=0, edits=0)); pg.evaluate("load()"); pg.wait_for_timeout(300)
    pg.click("[data-topost]"); look("free-post"); assert pg.locator("#up a").count() == 2; pg.click("[data-upclose]"); pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
    pg.evaluate("location.hash=''"); pg.wait_for_timeout(200); pg.fill("#link", "https://youtu.be/abcdefghij2"); pg.wait_for_timeout(600); n = len(sent); pg.check("#terms") if pg.locator("#terms").is_visible() else None
    pg.click("#go"); pg.wait_for_selector("#up:visible"); look("free-minutes"); assert pg.locator("#up a").count() == 3 and not any(a == "jobs" for a, _ in sent[n:])
    pg.mouse.click(3, 300); assert pg.locator("#up").is_hidden()
    acct.update(keep); pg.uncheck("#terms"); pg.fill("#link", ""); pg.evaluate("load()"); pg.wait_for_timeout(250)


def run(browser, who, w, h, theme="dark"):
    saas, sent, errors, tracked = who == "customer", [], [], []
    state = dict(accounts=[dict(id="mine:youtube", platform="youtube", label="Ada Talks")] if saas else [dict(id="a", platform="youtube", label="Clips")], studio_hidden=[], jobs=JOBS, clips=[{**c, "check": CHECK if not saas and c["id"] == "c1" else None} for c in CLIPS], posts=[], brand=False, ai=True, dispatch=True,
        kit=dict(name="GOLIDE", lead="Edited by", color="#E8BC54", caption_color="", caption_look="", logo=0), pictures=[dict(id="ab12", name="Shop page")], learned=dict(count=2, need=6, lines=[]), results=RES,
        used=None if saas else dict(done=1, failed=0, minutes=17, on_plan=1, usd=0, rows=[dict(title="Who is it for?", kind="edit", ok=1, minutes=17, payer="plan", usd=None)]), usage=None if saas else dict(used=1e8, limit=3e9, full=False), keep_hours=72)
    acct = dict(name="Ada", email="ada@example.com", plan="starter", plan_name="Starter", price=15, minutes_month=150, bought=True, paid_until="2027-01-14T09:00:00Z", payments=[dict(at="2026-12-15T09:00:00Z", what="Starter plan", usd=15), dict(at="2026-12-20T09:00:00Z", what="100 more minutes", usd=10)], terms=False, left=dict(minutes=112, edits=0), longest=60, gb=2, source_max=180, links=15, links_left=9, social=True, socials=[dict(id="youtube", label="Ada Talks"), dict(id="instagram", label=""), dict(id="tiktok", label="")], plans=PLANS, grants=[], spends=[dict(what="Clips: Apple HomeView review.mp4", amount=17, refunded=0, created_at="2026-12-23T09:00:00Z"), dict(what="Clips: Studio tour.mov", amount=6, refunded=1, created_at="2026-12-23T11:00:00Z")], links_on=True, waits=False)

    def answer(r):
        u = r.request.url
        if u.endswith("/goclip/app") or u.endswith("golidee.com/goclip"): return r.fulfill(body=SAAS if saas else PAGE, content_type="text/html")
        if "googletagmanager.com" in u or "facebook.net" in u: tracked.append(u); return r.fulfill(body="", content_type="text/javascript")
        if u.endswith(".woff2") and FONT: return r.fulfill(body=FONT, content_type="font/woff2")
        if "/goclip/file" in u: return r.fulfill(body=STILLS[int(u.split("key=t")[1][0]) % len(STILLS)].read_bytes(), content_type="image/jpeg") if STILLS and "key=t" in u else r.fulfill(status=404, body="")
        if u.endswith("/goclip/state"): return r.fulfill(json=state)
        if u.endswith("/goclip/account"): return r.fulfill(json=acct)
        if "/goclip/length" in u: return r.fulfill(json=dict(seconds=5400))
        if "/connect/instagram" in u: sent.append(("connect/instagram", "")); return r.fulfill(body="instagram", content_type="text/html")
        if u.endswith("/upload/start") and acct["plan"] == "free" and r.request.post_data and "big.mp4" in r.request.post_data: return r.fulfill(status=413, json=dict(error="Free takes files up to 1 GB.", upgrade="size"))
        if "/api/" in u:
            sent.append((u.split("/api/goclip/")[1].split("?")[0], r.request.post_data if "upload/part" not in u else "bytes"))
            return r.fulfill(json=dict(ok=True, kit=state["kit"], pictures=state["pictures"], check=CHECK, queued=1, skipped=0, blocked=[], key="k", upload_id="u", part_size=90 << 20, rewritten=1, clips=1, rules=dict(hashtags=["#A"], must=[], mentions=[], extra="", creator="")))
        return r.abort()

    ctx = browser.new_context(viewport=dict(width=w, height=h), device_scale_factor=2.5, has_touch=w < 1000, color_scheme=theme)
    pg = ctx.new_page(); pg.route("**/*", answer); pg.on("pageerror", lambda e: errors.append(str(e))); pg.on("dialog", lambda d: d.accept())
    pg.add_init_script(f"localStorage.setItem('golide-theme','{theme}')")
    small = []

    def look(name, full=False):
        pg.wait_for_timeout(260)
        assert pg.evaluate("document.documentElement.scrollWidth-innerWidth") <= 0, f"{who} {w} {name}: wider than the screen"
        if w < 1000: small.extend(pg.evaluate("[...document.querySelectorAll('button,a.btn,select,input')].filter(e=>e.offsetParent&&!['checkbox','file'].includes(e.type)&&e.getBoundingClientRect().height<38).map(e=>e.outerHTML.slice(0,90))"))
        if OUT: pg.screenshot(path=str(OUT / f"{who}-{theme}-{w}-{name}.png"), full_page=full)

    pg.goto("https://golidee.com/goclip/app"); pg.wait_for_selector(".vrow"); pg.wait_for_timeout(1400); pg.click('[data-cookies="no"]')
    pg.click('.vrow[href="#v/j1"]'); pg.wait_for_selector(".tile"); pg.wait_for_timeout(900); pg.screenshot(path="a/grid.png")
    pg.click('.tile .do a[href$="/c2"]'); pg.wait_for_selector("#sheet h2"); pg.wait_for_timeout(700)
    pg.screenshot(path="a/clip.png")
    print(pg.evaluate("""()=>{const r=(e)=>{const b=e.getBoundingClientRect();return [e.tagName,(e.textContent||'').trim().slice(0,30),Math.round(b.x),Math.round(b.y),Math.round(b.width),Math.round(b.height)]};return JSON.stringify([...document.querySelectorAll('#sheet video,#sheet button,#sheet summary,#sheet a')].map(r))}"""))
    for d in pg.locator("#sheet summary").all():
        if "look" in d.inner_text().lower(): d.click(); d.scroll_into_view_if_needed(); pg.wait_for_timeout(600); pg.screenshot(path="a/look.png")
    print(pg.evaluate("""()=>JSON.stringify([...document.querySelectorAll('#sheet [data-look],#sheet [data-paper],#sheet button')].map(e=>{const b=e.getBoundingClientRect();return [(e.textContent||'').trim().slice(0,20),Math.round(b.x),Math.round(b.y),Math.round(b.width),Math.round(b.height)]}))"""))
with sync_playwright() as p:
    run(p.chromium.launch(), "customer", 390, 800, "light")
