"""Post designs (owner 2026-12-17): nine looks, never the last two again, a number only when the sources hold it, and
captions that read (one line per point, one page link, hashtags apart)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from golide_engine.distribution import designs, drafts  # noqa: E402


def test_never_the_last_two_designs():
    item = {"design": "steps", "headline": "x", "points": ["a", "b", "c"], "news": "n"}
    assert designs.choose(item, ["punch", "steps"]) != "steps"
    assert designs.choose(item, ["punch", "news"]) == "steps"


def test_stat_only_with_a_real_number():
    item = {"design": "stat", "stat": "$3.8T", "headline": "x", "points": ["a", "b"], "news": "n"}
    assert designs.choose(item, [], "Anthropic IPO exposed a huge spending bet") != "stat"
    assert designs.choose(item, [], "filing shows $3.8T in spending") == "stat"


def test_versus_needs_two_known_tools():
    item = {"design": "versus", "tools": ["claude"], "headline": "x", "points": ["a", "b"], "news": "n"}
    assert designs.choose(item, []) != "versus"
    item["tools"] = ["claude", "chatgpt"]
    assert designs.choose(item, []) == "versus"


def test_caption_reads_and_links_once():
    p = {"hook": "Claude Code runs on your phone", "points": ["Start on the laptop", "Approve on the phone"],
         "design": "steps", "link": "https://golidee.com/ai-tools/claude?utm_source=instagram", "hashtags": ["Claude", "AI"]}
    cap = drafts.caption(p, "instagram")
    assert cap.splitlines()[0] == "Claude Code runs on your phone"
    assert "1. Start on the laptop" in cap and "golidee.com/ai-tools/claude (link in bio)" in cap
    assert "utm_" not in cap and cap.strip().endswith("#Claude #AI")
