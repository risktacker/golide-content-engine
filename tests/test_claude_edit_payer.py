"""The editor runs on the owner's Claude plan; only a finished WEEKLY limit moves it to the API (owner 2026-12-22)."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not shutil.which("jq"), reason="jq is not installed")


def _run(tmp_path, events, code=0, payer="plan"):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (tmp_path / "events").write_text("\n".join(json.dumps(e) for e in events) + "\n")
    (bin_ / "claude").write_text(f"#!/bin/sh\ncat {tmp_path}/events\nexit {code}\n")
    (bin_ / "claude").chmod(0o755)
    out = tmp_path / "out"
    done = subprocess.run(["bash", str(ROOT / "tools/claude_edit.sh"), "sonnet", payer, str(tmp_path / "log")], text=True,
                          capture_output=True, env={**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "GITHUB_OUTPUT": str(out)})
    return done.returncode, dict(line.split("=", 1) for line in out.read_text().splitlines())


def _limit(kind):
    return [{"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "rateLimitType": kind}},
            {"type": "result", "is_error": True, "result": "You've hit your limit"}]


GOOD = {"type": "result", "is_error": False, "duration_ms": 1500000, "total_cost_usd": 1.234, "result": "done"}


def test_a_finished_edit_stays_on_the_plan(tmp_path):
    code, got = _run(tmp_path, [GOOD])
    assert (code, got["limit"]) == (0, "") and got["note"] == "Claude sonnet on your plan, 25 min"


def test_the_weekly_limit_moves_to_the_api(tmp_path):
    code, got = _run(tmp_path, _limit("seven_day"), code=1)
    assert (code, got["limit"]) == (0, "weekly")


def test_the_five_hour_limit_never_spends_api_money(tmp_path):
    code, got = _run(tmp_path, _limit("five_hour"), code=1)
    assert (code, got["limit"]) == (1, "")


def test_a_broken_run_never_spends_api_money(tmp_path):
    code, got = _run(tmp_path, [{"type": "system"}], code=124)
    assert (code, got["limit"]) == (1, "") and "ran out of time" in got["note"]


def test_the_api_run_says_what_it_cost(tmp_path):
    code, got = _run(tmp_path, [GOOD], payer="api")
    assert code == 0 and "the API" in got["note"] and "$1.23" in got["note"]


def test_each_run_holds_only_its_own_key():
    steps = (ROOT / ".github/workflows/goclip-edit.yml").read_text().split("      - name: ")
    plan = next(s for s in steps if s.startswith("Claude edits the clip on the plan"))
    api = next(s for s in steps if s.startswith("Weekly usage finished"))
    assert "secrets.ANTHROPIC_API_KEY" not in plan and "secrets.CLAUDE_CODE_OAUTH_TOKEN" not in api


def test_the_five_hour_limit_waits_for_the_reset_and_carries_on(tmp_path):
    import time
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    info = {"status": "rejected", "rateLimitType": "five_hour", "resetsAt": int(time.time()) - 200}
    (tmp_path / "1").write_text(json.dumps({"type": "rate_limit_event", "rate_limit_info": info}) + "\n"
                                + json.dumps({"type": "result", "is_error": True, "result": "limit"}) + "\n")
    (tmp_path / "2").write_text(json.dumps(GOOD) + "\n")
    (bin_ / "claude").write_text(f"#!/bin/sh\nif [ -e {tmp_path}/seen ]; then cat {tmp_path}/2; else touch {tmp_path}/seen; cat {tmp_path}/1; exit 1; fi\n")
    (bin_ / "claude").chmod(0o755)
    out = tmp_path / "out"
    done = subprocess.run(["bash", str(ROOT / "tools/claude_edit.sh"), "sonnet", "plan", str(tmp_path / "log")], text=True,
                          capture_output=True, env={**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "GITHUB_OUTPUT": str(out)})
    assert done.returncode == 0 and "on your plan" in out.read_text()
