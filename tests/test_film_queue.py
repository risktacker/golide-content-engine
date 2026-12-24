"""2026-12-24 (owner): 25 films a week, one after another, without him."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("film_queue", Path(__file__).parents[1] / "tools/film_queue.py")
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
run = lambda name, ok: {"name": name, "conclusion": "success" if ok else "failure"}


def test_the_next_film_is_the_first_without_a_page():
    assert q.choose(["a", "b"], {"a"}, [run("a", True)])[0] == "b"
    assert q.choose(["a"], {"a"}, [])[0] is None


def test_a_film_that_failed_once_goes_last_and_twice_is_left_out():
    assert q.choose(["a", "b"], set(), [run("a", False)])[0] == "b"
    assert q.choose(["a"], set(), [run("a", False), run("b", True), run("a", False)])[0] is None


def test_three_failures_in_a_row_stop_the_queue():
    assert "stopped" in q.choose(["d"], set(), [run("a", False), run("b", False), run("c", False)])[1]


def test_films_wait_when_the_plans_week_is_nearly_used():
    log = '"seven_day":{"utilization":0.48,"resetsAt":100} x "seven_day":{"utilization":0.9,"resetsAt":100,"status":"allowed"}'
    assert q.week_used(log, 50) == .9 >= q.WEEKLY_STOP and q.week_used(log, 101) == 0 and q.week_used("", 1) == 0
