"""GoClip's screen, pressed in a real browser at five sizes: nothing wider than the screen, no script error, every action reaches its address.
python3 tests/goclip_screen.py [folder for pictures] (needs playwright and chromium; the pictures are only for looking)"""
import json, pathlib, sys
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
STILLS = sorted(pathlib.Path(sys.argv[2]).glob("p*.jpg")) if len(sys.argv) > 2 else []
FONT = pathlib.Path(sys.argv[3]).read_bytes() if len(sys.argv) > 3 else b""
PAGE = (ROOT / "app/goclip.html").read_text()
SAAS = PAGE.replace("<head>", '<head><script>window.GOCLIP={base:"/goclip",id:"u1"}</script>')
TITLES = ["Who is Apple Home View for? #mkbhd #apple", "The smart home has 3 parts #mkbhd", "Apple is late, and that is the plan #apple", "Every old iPhone screen in one place", "The doorbell nobody asked for #mkbhd",
          "Why the clock faces you", "One wall, one screen", "The price is the real problem", "Home app, finally fixed"]


def clip(i, **k):
    meta = {"title": TITLES[i], "description": "MKBHD looks at Apple's new home screen and who it is really for.\nFull video by Marques Brownlee: https://youtube.com/watch?v=abc", "hashtags": ["#mkbhd", "#apple", "#smarthome"], "tags": ["mkbhd", "apple", "home view", "smart home"]}
    start = [62, 171, 322, 431, 540, 668, 751, 822, 905][i]
    return {**dict(id=f"c{i}", job_id="j1", n=i + 1, score=94 - 3 * i, duration=38 + i * 2, start_s=start, end_s=start + 38 + i * 2, title=TITLES[i], reason="Opens on a question people already ask, and answers it in 9 seconds.",
        grades='{"hook":92,"flow":88,"value":84,"trend":79}', meta=json.dumps(meta), video_key=f"x{i}-auto.mp4", cut_key=f"x{i}.mp4", thumb_key=f"t{i}.jpg", pro="done", pro_note="", branded="", project="1", fix="", fix_note="", undo="", pro_at="2026-12-23T05:00:00Z",
        shots=[{"at": 3.4, "what": "Apple logo"}], check=None), **k}


CAPS = dict(look="block", colour="#ffd60a", variant="", state="", n=0)
LAYER = dict(v=1, duration=40, captions=[{"from": 0.2, "to": 2, "size": 0, "words": [dict(text="Who", at=0.2), dict(text="is", at=0.5), dict(text="Apple", at=0.8, key=True)]}], pictures=[], cards=[], without=[])
CLIPS = [clip(0, undo="[]"), clip(1, second="ready", caps=CAPS), clip(2, video_key="x2.mp4"), clip(3, pro="editing", video_key="x3.mp4"), clip(4, fix="editing", fix_note="paper"), clip(5, pro="failed", video_key="x5.mp4"), clip(6), clip(7), clip(8)]
JOBS = [dict(id="j2", title="WVFRM podcast, episode 214.mp4", status="finding moments", note="", rules="{}", creator="", minutes=0),
        dict(id="j1", title="Apple HomeView review.mp4", status="done", note="", rules='{"hashtags":["#TJR"]}', creator="MKBHD", minutes=17),
        dict(id="j3", title="Studio tour.mov", status="failed", note="No speech was found in this video. Your minutes are back.", rules="{}", creator="", minutes=0)]
RES = [dict(id="r1", title="Who is Apple Home View for?", url="https://youtube.com/x", platform="youtube", account_label="Clips", views=1240, likes=31, kept_pct=61.5, edited=1), dict(id="r2", title="The smart home has 3 parts", url="", platform="youtube", account_label="Clips", views=None, likes=None, kept_pct=None, edited=0)]
CHECK = {"verdict": "fail", "items": [{"ok": "pass", "rule": "Hashtag #TJR", "why": ""}, {"ok": "fail", "rule": "At most 45 s long", "why": "the clip is 51 s"}]}


PLANS = [dict(id="starter", name="Starter", price=15, minutes=150, longest=60, links=15, active=2, social=True), dict(id="pro", name="Pro", price=49, minutes=300, longest=90, links=30, active=5, social=True)]


def customer(pg, look, sent, acct, want):
    """What only a customer has: the link with its part, posting one clip, and the card at a limit (owner 2026-12-25)."""
    pg.fill("#link", "https://youtu.be/abcdefghijk"); pg.wait_for_selector("#part:visible"); look("link"); assert pg.is_visible("#ytcard"), "a YouTube link says upload is the better way"
    with pg.expect_file_chooser(): pg.click("#ytup")
    pg.fill("#link", "https://drive.google.com/file/d/abc/view"); assert pg.is_hidden("#ytcard"); pg.fill("#link", "https://youtu.be/abcdefghijk"); pg.wait_for_timeout(600)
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
    # the clips are cut: one short card says which edit comes now, in the words of the plan, once a video
    for plan, words in (("free", "free edit"), ("starter", "Starter edit"), ("pro", "Pro edit")):
        pg.evaluate("p=>{location.hash='';localStorage.removeItem('goclip.cut');acct.plan=p;const c=data.clips[0];c.pro='soon';data.jobs.find(j=>j.id===c.job_id).status='polishing';}", plan)
        pg.wait_for_timeout(450); pg.evaluate("render();cutCard()"); pg.wait_for_selector("#up:visible"); look("cut-" + plan); assert words in pg.inner_text("#up")
        pg.click("#up .btn.main"); assert pg.locator("#up").is_hidden(); pg.evaluate("cutCard()"); assert pg.locator("#up").is_hidden(), "once a video"
    pg.evaluate("load()"); pg.wait_for_timeout(300); pg.evaluate("location.hash='v/j1/c1'"); pg.wait_for_selector("#sheet h2"); pg.wait_for_timeout(400)
    # the same person on Free: posting and more minutes open the card, never a login
    keep = dict(acct); acct.update(plan="free", plan_name="Free", price=0, minutes_month=20, bought=False, paid_until="", payments=[], social=False, longest=20, gb=1, links=2, links_left=0, left=dict(minutes=0, edits=0)); pg.evaluate("load()"); pg.wait_for_timeout(300)
    pg.click("[data-topost]"); look("free-post"); assert pg.locator("#up a").count() == 2; pg.click("[data-upclose]"); pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
    pg.evaluate("location.hash=''"); pg.wait_for_timeout(200); pg.fill("#link", "https://youtu.be/abcdefghij2"); pg.wait_for_timeout(600); n = len(sent); pg.check("#terms") if pg.locator("#terms").is_visible() else None
    pg.click("#go"); pg.wait_for_selector("#up:visible"); look("free-minutes"); assert pg.locator("#up a").count() == 3 and not any(a == "jobs" for a, _ in sent[n:])
    pg.mouse.click(3, 300); assert pg.locator("#up").is_hidden()
    acct.update(keep); pg.uncheck("#terms"); pg.fill("#link", ""); pg.evaluate("load()"); pg.wait_for_timeout(250)


def run(browser, who, w, h, theme="dark"):
    saas, sent, errors, tracked, slow = who == "customer", [], [], [], []
    state = dict(accounts=[dict(id="mine:youtube", platform="youtube", label="Ada Talks")] if saas else [dict(id="a", platform="youtube", label="Clips")], studio_hidden=[], jobs=JOBS, clips=[{**c, "check": CHECK if not saas and c["id"] == "c1" else None} for c in CLIPS], posts=[], brand=False, ai=True, dispatch=True,
        kit=dict(name="GOLIDE", lead="Edited by", color="#E8BC54", caption_color="", caption_look="", logo=0), pictures=[dict(id="ab12", name="Shop page")], learned=dict(count=2, need=6, lines=[]), results=RES,
        caption_looks=dict(all=["pill", "serif", "poster", "block", "fill", "marker", "plate"], mine=["block", "pill", "fill", "plate"] if saas else ["pill", "serif", "poster", "block", "fill", "marker", "plate"], starter=["block", "pill", "fill", "plate"]), used=None if saas else dict(done=1, failed=0, minutes=17, on_plan=1, usd=0, rows=[dict(title="Who is it for?", kind="edit", ok=1, minutes=17, payer="plan", usd=None)]), usage=None if saas else dict(used=1e8, limit=3e9, full=False), keep_hours=72)
    acct = dict(name="Ada", email="ada@example.com", plan="starter", plan_name="Starter", price=15, minutes_month=150, bought=True, paid_until="2027-01-14T09:00:00Z", payments=[dict(at="2026-12-15T09:00:00Z", what="Starter plan", usd=15), dict(at="2026-12-20T09:00:00Z", what="100 more minutes", usd=10)], terms=False, left=dict(minutes=112, edits=0), longest=60, gb=2, source_max=180, links=15, links_left=9, social=True, socials=[dict(id="youtube", label="Ada Talks"), dict(id="instagram", label=""), dict(id="tiktok", label="")], plans=PLANS, grants=[], spends=[dict(what="Clips: Apple HomeView review.mp4", amount=17, refunded=0, created_at="2026-12-23T09:00:00Z"), dict(what="Clips: Studio tour.mov", amount=6, refunded=1, created_at="2026-12-23T11:00:00Z")], links_on=True, waits=False)

    def answer(r):
        u = r.request.url
        if u.endswith("/goclip/app") or u.endswith("golidee.com/goclip"): return r.fulfill(body=SAAS if saas else PAGE, content_type="text/html")
        if "googletagmanager.com" in u or "facebook.net" in u: tracked.append(u); return r.fulfill(body="", content_type="text/javascript")
        if u.endswith(".woff2") and FONT: return r.fulfill(body=FONT, content_type="font/woff2")
        if "/goclip/captions/" in u: name = u.split("/captions/")[1]; return r.fulfill(body=(ROOT / "app/captions" / name).read_bytes(), content_type="text/javascript" if name.endswith(".js") else "font/woff2")
        if "/goclip/file" in u and "-caps.json" in u: return r.fulfill(json=LAYER)
        if "/goclip/file" in u: return r.fulfill(body=STILLS[int(u.split("key=t")[1][0]) % len(STILLS)].read_bytes(), content_type="image/jpeg") if STILLS and "key=t" in u else r.fulfill(status=404, body="")
        if u.endswith("/goclip/state"): return r.abort() if slow else r.fulfill(json={**state, "account":acct} if saas else state)
        if u.endswith("/goclip/account"): return r.fulfill(json=acct)
        if "/goclip/length" in u: return r.fulfill(json=dict(seconds=5400))
        if "/connect/instagram" in u: sent.append(("connect/instagram", "")); return r.fulfill(body="instagram", content_type="text/html")
        if u.endswith("/upload/start") and acct["plan"] == "free" and r.request.post_data and "big.mp4" in r.request.post_data: return r.fulfill(status=413, json=dict(error="Free takes files up to 1 GB.", upgrade="size"))
        if "/api/" in u:
            sent.append((u.split("/api/goclip/")[1].split("?")[0], r.request.post_data if "upload/part" not in u else "bytes"))
            return r.fulfill(json=dict(ok=True, kit=state["kit"], pictures=state["pictures"], check=CHECK, queued=1, skipped=0, blocked=[], key="k", upload_id="u", part_size=90 << 20, rewritten=1, clips=1, rules=dict(hashtags=["#A"], must=[], mentions=[], extra="", creator="")))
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
    pg.goto(base); pg.wait_for_selector(".vrow")
    # the next visit shows his videos before the server has answered; nothing of his money or email is kept on the phone
    slow.append(1); pg.reload(); pg.wait_for_selector(".vrow", timeout=3000); slow.clear()
    kept = pg.evaluate("JSON.stringify(localStorage)"); assert "ada@example.com" not in kept and "Starter plan" not in kept
    pg.evaluate("load()"); pg.wait_for_timeout(250)
    # the cookie question: customers only, nothing loads before Accept, asked once, changed from the footer
    pg.wait_for_timeout(1400); assert pg.locator("#cookies").is_visible() == saas and not tracked, (who, tracked)
    if saas:
        look("cookies"); pg.click('[data-cookies="no"]'); pg.reload(); pg.wait_for_timeout(1500); assert pg.locator("#cookies").is_hidden() and not tracked, tracked
        pg.click("#cookies-again"); pg.click('[data-cookies="yes"]'); pg.wait_for_timeout(200); assert len(tracked) == 2 and pg.locator("#cookies").is_hidden(), tracked
        pg.click("#cookies-again"); pg.click('[data-cookies="no"]'); pg.wait_for_selector(".vrow"); pg.wait_for_timeout(300); assert len(tracked) == 2, tracked
    look("home", True)
    pg.click("#menu-open"); look("menu"); pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
    pg.click('.vrow[href="#v/j1"]'); pg.wait_for_selector(".tile"); look("video", w < 1000)
    assert pg.locator("#sheet").is_hidden(); pg.click('.tile .do a[href$="/c1"]')
    pg.wait_for_selector("#sheet h2"); pg.wait_for_timeout(350); look("clip")
    # a refresh keeps the player
    pg.evaluate("document.querySelector('.player video').dataset.same='1'"); pg.evaluate("load()"); pg.wait_for_timeout(200)
    assert pg.evaluate("document.querySelector('.player video').dataset.same") == "1", "the player was drawn again on a refresh"
    pg.click('[aria-label="Next clip"]'); pg.wait_for_timeout(120); assert pg.url.endswith("/c2")
    pg.click('[aria-label="Previous clip"]'); pg.wait_for_timeout(120); assert pg.url.endswith("/c1")
    # captions: a tap shows the style on the clip at once, the old ones can be kept, Save sends style and colour
    pg.click('[data-plus="cap:c1"] summary'); assert pg.locator('[data-plus="cap:c1"] [data-capl]').count() == 7 and pg.locator("[data-capsave]").count() == 0
    pg.click('[data-capl="pill"]'); pg.wait_for_function("document.querySelector('.player').innerText.includes('Apple')"); look("captions")
    box = pg.evaluate("[document.querySelector('.player').getBoundingClientRect().bottom>150, document.querySelector('[data-capsave]').getBoundingClientRect().top<innerHeight]"); assert all(box), "the clip and the styles are on the screen together"
    assert "-base.mp4" in pg.get_attribute(".player video", "src"), "another style is shown over the edit without captions"
    pg.click('[data-capc="#4fb8ff"]'); pg.wait_for_timeout(120); assert "rgb(79, 184, 255)" in pg.evaluate("[...document.querySelectorAll('.player div')].map(e=>getComputedStyle(e).backgroundColor).join()")
    pg.click("[data-capback]"); pg.wait_for_timeout(150); assert "Apple" not in pg.inner_text(".player") and "-base.mp4" not in pg.get_attribute(".player video", "src")
    pg.click('[data-capl="serif"]' if saas else '[data-capl="fill"]'); pg.wait_for_timeout(100)
    if saas: assert "Pro" in pg.inner_text('[data-capl="serif"]') and "Pro" not in pg.inner_text('[data-capl="fill"]')
    pg.click("[data-capsave]"); pg.wait_for_timeout(250); assert ("clips/c1/captions", json.dumps(dict(look="serif" if saas else "fill", colour="#ffd60a", variant=""), separators=(",", ":"))) in sent
    pg.click('[data-plus="txt:c1"] summary'); look("text"); pg.locator("[data-copytext]").first.click(); pg.click('.seg [data-swap="c1"][data-to="second"]'); pg.wait_for_timeout(150); assert ("clips/c1/swap", '{"to":"second"}') in sent; pg.click('[data-brand="c1"]')
    want = {"clips/c1/swap", "clips/c1/brand", "clips/c1/captions"}
    if saas:
        pg.click('[data-plus="look:c1"] summary'); pg.click('[data-lookpick="paper"]'); pg.click('button[data-look="c1"]'); pg.wait_for_timeout(120); want.add("clips/c1/fix")
        assert ("clips/c1/fix", '{"look":"paper"}') in sent
        pg.click('[data-plus="gfx:c1"] summary'); pg.select_option('[data-keep="g:c1"]', "0"); look("graphic"); pg.click('[data-gfx="swap"][data-id="c1"]'); pg.wait_for_timeout(150)
        assert ("clips/c1/fix", '{"do":"swap","shot":0}') in sent
        pg.select_option('[data-keep="g:c1"]', "0"); pg.select_option('[data-keep="p:c1"]', "ab12"); pg.click('[data-gfx="picture"][data-id="c1"]'); pg.wait_for_timeout(150)
        assert ("clips/c1/fix", '{"do":"picture","shot":0,"picture":"ab12"}') in sent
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
    pg.click('.pick:has([data-pick="c0"])'); pg.click("#targets .chip"); look("post"); pg.click("#post"); pg.wait_for_timeout(200); want.add("post")
    for v in ["results", "brand"] + (["minutes", "accounts"] if saas else ["accounts", "used"]):
        pg.evaluate(f"location.hash='{v}'"); look(v)
        if v == "minutes":
            assert "Starter" in pg.inner_text("#acct") and "paid until 14 Jan 2027" in pg.inner_text("#acct") and "100 more minutes" in pg.inner_text("#paid")
            assert pg.locator('#acct a[href="/checkout/goclip-pro"]').count() == 1 and pg.locator("#acct .plan").count() == 1, "only the plans above mine"
        if v == "brand": pg.fill("[data-k=name]", "Mine"); pg.click("#kitsave"); pg.wait_for_timeout(100); want.add("kit")
        if v == "brand":
            pg.fill("#picname", "Shop page"); pg.set_input_files("#picfile", files=[dict(name="s.png", mimeType="image/png", buffer=b"1")]); pg.wait_for_timeout(150); pg.click('[data-picdrop="ab12"]'); pg.wait_for_timeout(100)
    pg.evaluate("location.hash=''"); pg.wait_for_timeout(100)
    if saas:                                             # Upgrade beside the minutes opens the plans above mine
        pg.click("#topup"); look("upgrade"); assert pg.locator('#up a[href="/checkout/goclip-pro"]').count() == 1; pg.click("[data-upclose]"); assert pg.locator("#up").is_hidden()
    if saas: customer(pg, look, sent, acct, want)
    pg.set_input_files("#file", files=[dict(name="talk.mp4", mimeType="video/mp4", buffer=b"0" * 300000)]); look("picked")
    if saas:
        pg.click("#go"); pg.wait_for_timeout(100); assert not any(x[0] == "jobs" for x in sent), "started without the terms"
        pg.check("#terms"); want.add("account/terms")
    pg.click("#go"); pg.wait_for_function("document.querySelector('#go').textContent==='Find clips'"); pg.wait_for_timeout(200); want |= {"upload/start", "upload/part", "upload/complete", "jobs"}
    assert pg.locator("#drop").is_visible() and pg.locator("#chosen").is_hidden()
    pg.evaluate("location.hash='v/j1/c6'"); pg.wait_for_selector("#sheet h2"); pg.wait_for_timeout(350); pg.click('[data-drop="c6"]'); pg.wait_for_timeout(500); want.add("clips/c6/delete")
    assert pg.locator("#sheet").is_hidden()
    pg.click("#video .more summary"); pg.click('[data-del="j1"]'); pg.wait_for_timeout(200); want.add("jobs/j1/delete"); assert pg.locator("#drop").is_visible()
    if saas:
        pg.evaluate("location.hash='accounts'"); pg.click('[data-unlink="youtube"]'); want.add("connect/youtube"); pg.wait_for_timeout(150); pg.check("#accterms"); pg.click('[data-connect="instagram"]'); pg.wait_for_timeout(300); assert "/goclip/api/goclip/connect/instagram" in pg.url
    missing = want - {x[0] for x in sent}
    assert not missing and not errors, (who, w, missing, errors)
    if small: print("low buttons:", who, w, set(small))
    print("ok", who, w, theme, len(want), "actions"); ctx.close()


if __name__ == "__main__":
    if OUT: OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=__import__("os").getenv("REMOTION_BROWSER") or None)
        for who, w, h, theme in [("customer", 390, 844, "dark"), ("customer", 340, 640, "light"), ("customer", 820, 1180, "light"), ("customer", 1100, 760, "dark"), ("customer", 1440, 900, "light"), ("customer", 1440, 900, "dark"), ("owner", 390, 844, "dark"), ("owner", 1440, 900, "dark")]: run(b, who, w, h, theme)
        b.close()
