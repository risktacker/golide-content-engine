"""No email leaves as bare text (owner 2026-12-28): every message the engine builds carries our design, headline and foot."""
import inspect

from golide_engine.operations import email

GIVEN = {"job_id": "j1", "format_name": "short", "reason": "nothing trending", "platform": "linkedin", "days_left": 3, "title": "A title", "preview_url": "https://golidee.com/x",
         "production_id": "p1", "script": "One line.", "window": "0:30 to 1:30", "url": "https://golidee.com/x", "video_url": "https://golidee.com/x"}


def test_every_email_the_engine_builds_has_our_design():
    makers = {n: f for n, f in vars(email).items() if n.startswith("build_") and callable(f)}
    assert len(makers) >= 5
    for name, make in makers.items():
        needs = {k: GIVEN.get(k, "x") for k, p in inspect.signature(make).parameters.items() if p.default is inspect.Parameter.empty and p.kind != p.VAR_KEYWORD}
        page = make(**needs).get_body(("html",))
        assert page is not None, f"{name} leaves as bare text"
        body = page.get_content()
        assert "wordmark-dark.png" in body and "Lusaka, Zambia" in body and ("<h1" in body or "<h2" in body), name
