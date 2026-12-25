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


def test_a_line_that_fails_the_storyboard_check_is_drawn():
    from types import SimpleNamespace as N
    lines = [N(start=0.0, end=4.0, text="Then he put it on the App Store")]
    words = [{"word": w, "start": i * 0.4} for i, w in enumerate(lines[0].text.split())]
    page = lambda: {"scenes": [{"type": "browser_shot", "start": 0.0, "duration": 4.0, "data": {"url": STORE["url"]}}]}
    fine, bad = page(), page() | {"plan_misses": [{"first_line": 0, "last_line": 0, "named": "his own app"}]}
    assert drop_misfit_pages(fine, words, [STORE], lines) == [] and fine["scenes"][0]["type"] == "browser_shot"
    assert drop_misfit_pages(bad, words, [STORE], lines) and bad["scenes"][0]["type"] == "kinetic_title"


def test_research_for_a_pasted_script_keeps_his_links_first():
    from golide_engine.orchestration.external import merge_research
    own = external_research({"external": {"links": [{"label": "Claude", "url": "https://claude.ai"}]}})
    got = merge_research(own, {"core_fact": {"fact": "x"}, "claims": [{"claim": "a", "source_url": "https://claude.ai/"},
                                                                    {"claim": "b", "source_url": "https://news.com/derrick"}]})
    assert [c["source_url"] for c in got["claims"]] == ["https://claude.ai", "https://news.com/derrick"] and got["core_fact"]
    assert merge_research(external_research({"external": {}}), {"claims": []})["claims"] == []


def test_the_whole_sentence_counts_not_two_seconds_of_it():
    page = {"url": "https://law.com/a/risk", "title": "Pentagon designates Anthropic a supply chain risk"}
    text = "And the Pentagon labeled you a supply chain risk, a label usually saved for enemies. So, the president banned you. Now something else is told."
    words = [{"word": w, "start": i * 0.4, "end": i * 0.4 + 0.3} for i, w in enumerate(text.split())]
    at = lambda s, d: {"type": "browser_shot", "start": s, "duration": d, "data": {"url": page["url"]}}
    edit = {"scenes": [at(4.2, 1.8), at(6.2, 1.8), at(9.0, 1.5)]}      # the end of the sentence, the one after it, a new subject
    drop_misfit_pages(edit, words, [page])
    assert [s["type"] for s in edit["scenes"]] == ["browser_shot", "browser_shot", "kinetic_title"]


def test_real_pages_stay_few():
    pages = [{"url": f"https://news{n}.com/a", "title": "Starship lands today" if n < 5 else "Starship lands", "product": "Starship" if n == 9 else ""} for n in range(12)]
    said = "Starship finally lands today."
    words = [{"word": w, "start": n * 8 + i * 0.4, "end": n * 8 + i * 0.4 + 0.3} for n in range(12) for i, w in enumerate(said.split())]
    edit = {"scenes": [{"type": "browser_shot", "start": n * 8.0, "duration": 4.0, "data": {"url": p["url"]}} for n, p in enumerate(pages)]}
    drop_misfit_pages(edit, words, pages)
    kept = [i for i, s in enumerate(edit["scenes"]) if s["type"] == "browser_shot"]
    assert len(kept) == 4 and 9 in kept                       # 92 seconds: 4 at most, the one whose name is said stays


def test_half_a_character_never_reaches_the_writer():
    from golide_engine.providers.openai_text import whole_text
    cut = "Bold \ud835\uddd5 then \ud835"                      # one whole fancy letter, one cut in half
    got = whole_text({"a": [cut, 3], "b": None})
    assert got == {"a": ["Bold \U0001d5d5 then ", 3], "b": None} and got["a"][0].encode("utf-8")
