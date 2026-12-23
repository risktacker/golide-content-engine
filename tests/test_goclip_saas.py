"""GoClip for customers: their edits run on an API key, never on the owner's Claude plan, and one job's machine sees one job."""
import os, pathlib, re, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]

def test_the_editor_refuses_the_owners_plan(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ANTHROPIC", "CLAUDE"))}
    env["CLAUDE_CODE_OAUTH_TOKEN"] = "plan"
    r = subprocess.run([sys.executable, str(ROOT / "tools/goclip_agent.py"), "edit", str(tmp_path / "note")], cwd=tmp_path, env=env, capture_output=True, text=True)
    assert "never on a Claude plan" in r.stderr and "no API key" in (tmp_path / "note").read_text()

def test_plans_on_the_site_and_here_say_the_same():
    site = ROOT.parent / "golide/app/offers.ts"
    text = (ROOT / "worker/goclip-saas.js").read_text()
    for price, minutes, edits in ((15, 150, 5), (29, 300, 12), (79, 900, 35)):
        assert re.search(rf"price:{price}, minutes:{minutes}, edits:{edits},", text)
        if site.exists():
            assert re.search(rf"priceUsd: {price},[^\n]*\n[^\n]*{minutes} minutes of video and {edits} pro edits", site.read_text())

def test_no_customer_job_can_reach_the_owners_secrets():
    text = (ROOT / "runner/cloudflare/index.js").read_text() + (ROOT / "src/golide_engine/goclip/runner.py").read_text()
    for secret in ("CLAUDE_CODE_OAUTH_TOKEN", "ENGINE_API_TOKEN", "OPENAI_API_KEY", "ELEVENLABS"):
        assert not re.search(rf"env\.{secret}|environ\[.{secret}|getenv\(.{secret}", text), secret
