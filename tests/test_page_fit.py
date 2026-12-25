"""2026-12-25: a real page only where its own subject is said."""
from golide_engine.edit.scene_writer import drop_misfit_pages
from golide_engine.orchestration.external import external_research
from golide_engine.youtube_metadata import title_with_hashtags, validate_upload_metadata

STORE = {"url": "https://appstore.com/", "title": "App Store - Apple", "product": "App Store"}


def _run(said, kind="browser_shot", page=STORE, times=1):
    ws, scenes = [], []
    for n in range(times):
        ws += [{"word": w, "start": n * 10 + i * 0.3} for i, w in enumerate(said.split())]
        scenes.append({"type": kind, "start": n * 10.0, "duration": 5.0, "data": {"url": page["url"]}})
    drop_misfit_pages({"scenes": scenes}, ws, [page])
    return [s["type"] for s in scenes]


def test_the_front_page_only_where_its_name_is_said():
    assert _run("This man is famous for feeding squirrels.") == ["kinetic_title"]
    assert _run("go to golidee.com. Every tool there has its real price") == ["kinetic_title"]
    assert _run("The problem gave him the app.", kind="photo") == ["kinetic_title"]
    assert _run("Then he put it on the App Store") == ["browser_shot"]
    assert _run("Then he put it on the App Store", times=3) == ["browser_shot", "browser_shot", "kinetic_title"]


def test_an_article_and_keys():
    page = {"url": "https://news.com/a/starship", "title": "Starship lands on the moon"}
    assert _run("Starship finally lands today", page=page) == ["browser_shot"]
    assert _run("Copy the whole error and paste it in", kind="keys_card") == ["kinetic_title"]
    assert _run("Then press Escape", kind="keys_card") == ["keys_card"]


def test_number_one_is_not_a_hashtag():
    from golide_engine import youtube_metadata as y
    meta = {"hashtags": ["#DerrickDowneyJr", "#Claude"], "format": "long"}
    out = title_with_hashtags("Derrick Built a #1 App", meta, "long")
    assert out.startswith("Derrick Built a #1 App #") and out.count("#") >= 3
    m = {"format": "long", "title": "Built a #1 App #ai", "description": "x"}
    try:
        validate_upload_metadata(m, {"upload_defaults": {"video_language": "en"}})
    except Exception:
        pass
    assert m["title"] == "Built a #1 App"


def test_his_links_are_the_pages():
    r = external_research({"external": {"links": [{"label": "Claude", "url": "https://claude.ai"}], "reference_link": "https://apps.apple.com/app/id1"}})
    assert [c["source_url"] for c in r["claims"]] == ["https://apps.apple.com/app/id1", "https://claude.ai"]
