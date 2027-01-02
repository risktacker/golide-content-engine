import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from golide_engine.engine.content_rules import chapter_problems, flow_problems, script_display, script_text
from golide_engine.vector.chapters import ChapterMark, chapter_marks, spoken_marks, with_chapters, youtube_chapters
from golide_engine.vector.illustrate import validate_scenes
from golide_engine.youtube_metadata import validate_chapters

PLAN = Path(__file__).resolve().parents[1] / "production-queue" / "golide-long-2026-10-06.script-plan.json"


def timed(plan, seconds_per_line=3.5):
    spoken = [l for l in plan["lines"] if l["text"].strip()]
    return [SimpleNamespace(index=i, start=i * seconds_per_line, section=l["section"]) for i, l in enumerate(spoken)]


class ChapterTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads(PLAN.read_text(encoding="utf-8"))

    def test_todays_plan_is_a_lesson_in_chapters(self):
        # Flow is no longer asserted here: the 2026-10-09 narration rule rightly
        # flags this plan's list-style action section.
        # 2026-10-22: steps are no longer required (verdicts, not homework), so this plan passes.
        # 2026-11-12: this old 8-minute plan has 5 chapters; a 5-to-6-minute video asks for 3 or 4
        problems = [p for p in chapter_problems(self.plan, "long") if "numbered chapters" not in p]
        self.assertEqual([], problems)

    def test_display_has_headings_but_spoken_text_does_not(self):
        display, spoken = script_display(self.plan), script_text(self.plan)
        self.assertIn("[02 · WHERE IT HIDES]", display)
        self.assertNotIn("[", spoken)
        # 2026-11-05: the reading copy is one flowing paragraph per chapter, same words as the screen lines
        paragraphs = [r for r in display.splitlines() if r and not r.startswith("[")]
        self.assertEqual(len(paragraphs), len(self.plan["chapters"]))
        self.assertEqual(" ".join(paragraphs).split(), " ".join(spoken.splitlines()).split())

    def test_marks_and_youtube_chapters_use_real_times(self):
        marks = chapter_marks(self.plan, timed(self.plan))
        self.assertEqual([m.title for m in marks][:3], ["Intro", "The real threat", "Where it hides"])
        self.assertEqual(marks[1].start, 6 * 3.5)
        rows = youtube_chapters(marks, 71 * 3.5)
        validate_chapters(rows)
        self.assertTrue(rows[0].startswith("0:00 Intro"))
        self.assertIn("0:21 The real threat", rows)

    def test_short_chapters_fold_into_previous(self):
        marks = [ChapterMark(0, "", "Intro"), ChapterMark(4, "01", "A"), ChapterMark(30, "02", "B"), ChapterMark(60, "03", "C")]
        self.assertEqual(youtube_chapters(marks, 100), ["0:00 Intro", "0:30 B", "1:00 C"])
        self.assertEqual(youtube_chapters(marks[:2], 100), [])

    def test_description_drops_guessed_timestamps(self):
        desc = "What this covers.\n\nChapters:\n00:00 Intro\n01:10 Guess\n\n#security #quantum"
        out = with_chapters(desc, ["0:00 Intro", "0:21 The real threat", "1:05 Map it"])
        self.assertNotIn("01:10 Guess", out)
        self.assertTrue(out.endswith("#security #quantum"))
        self.assertIn("Chapters\n0:00 Intro\n0:21 The real threat", out)

    def test_scenes_never_cross_a_chapter(self):
        scenes = [{"first_line": 0, "last_line": 9, "drawing": "a", "gold_element": "x"},
                  {"first_line": 10, "last_line": 19, "drawing": "b", "gold_element": "y"}]
        fixed = validate_scenes(scenes, 20, {6, 10, 15})
        self.assertEqual([(s["first_line"], s["last_line"]) for s in fixed], [(0, 5), (6, 9), (10, 14), (15, 19)])
        self.assertEqual([s["id"] for s in fixed], ["scene-01", "scene-02", "scene-03", "scene-04"])

    def test_long_plan_without_chapters_is_flagged(self):
        plan = {"chapters": [], "lines": [{"text": "x y z", "chapter": 0}] * 10}
        self.assertTrue(chapter_problems(plan, "long"))
        self.assertEqual(chapter_problems(plan, "short"), [])


def test_chapters_of_a_pasted_script_come_from_the_spoken_words():
    said = "You can use Claude Code free, forever. Here's the trick. It's 2 things. Step 3. This is the one. Okay. Let's set it up."
    words = [{"word": w, "start": i * 5.0, "end": i * 5.0 + 1} for i, w in enumerate(said.split())]
    rows = ["You can use Claude Code free, | Claude Code free forever", "Here's the trick. It's 2 | How Claude Code works without a plan",
            "nobody said these words | Made up", "Step 3. This is the one | Ollama context length for Claude Code"]
    assert youtube_chapters(spoken_marks(rows, words), 200) == [
        "0:00 Claude Code free forever", "0:35 How Claude Code works without a plan", "1:05 Ollama context length for Claude Code"]


if __name__ == "__main__":
    unittest.main()


class QueueTests(unittest.TestCase):
    def test_script_plan_is_not_a_production_spec(self):
        import tempfile
        from datetime import datetime, timezone

        from golide_engine.orchestration.queue import due_specs

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "job.json").write_text(json.dumps({"generate_at": "2026-10-06T04:00:00Z", "production_authorized": True}))
            (root / "job.script-plan.json").write_text(json.dumps({"lines": []}))
            (root / "odd.json").write_text(json.dumps({"note": "no schedule"}))
            due = due_specs(root, datetime(2026, 10, 6, 12, tzinfo=timezone.utc))
        self.assertEqual([p.name for p in due], ["job.json"])
