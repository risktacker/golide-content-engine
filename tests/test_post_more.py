import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("post_more", Path(__file__).resolve().parents[1] / "tools" / "post_more.py")
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)


def test_the_text_comes_from_youtube_and_tiktok_and_carries_no_link():
    from golide_engine.orchestration.reels import keep_variants, long_social_payload
    d = ("See it.\n\nChatGPT on GOLIDE: https://golidee.com/ai-tools/chatgpt\n\nIt lagged.\n\nChapters\n0:00 Intro\n0:32 Test\n\n"
         "#ChatGPT #AI\n\nMusic: Uplifting by Nastelbom")
    meta = M.metadata({"title": "OpenAI Just Changed #openai #ai", "description": d})
    assert meta["seo_body"] == "See it.\n\nIt lagged." and meta["hashtags"] == ["#ChatGPT", "#AI"] and meta["chapters"][1] == "0:32 Test"
    p = long_social_payload(content_id="c", metadata=meta, video_ref="r2://v", youtube_video_id="", owner_voice_ref="e", publish_at="2026-12-23T19:00:00Z")
    by = {v["platform"]: v for v in keep_variants(p, {"instagram", "facebook", "tiktok"}, "")["variants"]}
    assert set(by) == {"instagram", "facebook", "tiktok"} and "http" not in by["tiktok"]["body"] and "Nastelbom" not in by["facebook"]["body"]
    assert "golidee.com/ai-tools/chatgpt" in by["facebook"]["body"]
    print(by["tiktok"]["body"])
