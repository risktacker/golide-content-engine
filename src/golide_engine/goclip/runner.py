"""GoClip's own machine (owner 2026-12-23): takes one customer job from Studio's queue, does it, and ends.

It runs in our container (runner/Dockerfile), never on GitHub: GitHub's machines are not for other people's jobs.
What each part may know:
  this program     the runner key (to take a job), then only that job's token
  the cutter       that job's token, and the download key when the job is a link
  the editor       the Claude API key and the clip's folder: no token, no Studio, no storage, and its own Linux user
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
STUDIO = os.getenv("GOLIDE_STUDIO_BASE_URL", "https://studio.golidee.com").rstrip("/")
SAFE = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "GOLIDE_STUDIO_BASE_URL", "PYTHONPATH", "HF_HOME", "VIRTUAL_ENV",
        "SSL_CERT_FILE", "PUPPETEER_CACHE_DIR", "HTTPS_PROXY", "NODE_EXTRA_CA_CERTS")


def studio(method: str, path: str, key: str, payload: dict | None = None) -> dict:
    request = urllib.request.Request(STUDIO + path, method=method, data=json.dumps(payload or {}).encode() if method == "POST" else None,
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                              "User-Agent": "GOLIDE-Engine/2.0 (+https://studio.golidee.com)"})
    for wait in (2, 8, 0):
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                return json.loads(answer.read() or b"{}")
        except urllib.error.HTTPError as error:
            if error.code < 500 or not wait:
                raise RuntimeError(f"Studio {path} answered {error.code}: {error.read()[:200]!r}") from error
        except urllib.error.URLError:
            if not wait:
                raise
        time.sleep(wait)
    return {}


def base_env(**more: str) -> dict[str, str]:
    """A fresh environment: what a step needs and nothing it does not."""
    return {**{k: os.environ[k] for k in SAFE if os.environ.get(k)}, **{k: v for k, v in more.items() if v}}


def step(args: list[str], env: dict[str, str], cwd: Path | None = None) -> None:
    subprocess.run(args, env=env, cwd=cwd or ROOT, check=True)


def pro(task: dict, env: dict[str, str], *args: str) -> None:
    step([sys.executable, "-m", "golide_engine.goclip.pro_edit", *args], env)


def cut(task: dict, work: Path) -> None:
    env = base_env(GOCLIP_TASK_TOKEN=task["token"], APIFY_TOKEN=os.getenv("APIFY_TOKEN", ""),
                   APIFY_LINK_CAP_USD="0.10")          # one customer link, at most (owner 2026-12-25)
    step([sys.executable, "-m", "golide_engine.goclip.clip", task["job_id"], str(work / "cut")], env)


def editor_user(ws: Path, *writable: Path) -> list[str]:
    """In the container the editor is its own user, so it cannot read this program's keys. Elsewhere (a test) it is us."""
    if os.geteuid() != 0 or subprocess.run(["id", "editor"], capture_output=True).returncode:
        return []
    for path in (ws, *writable):
        subprocess.run(["chown", "-R", "editor", str(path)], check=True)
    return ["setpriv", "--reuid=editor", "--regid=editor", "--clear-groups"]


def edit(task: dict, work: Path, agent: list[str] | None = None) -> None:
    job, n, mode = task["job_id"], str(task["n"]), task["kind"]
    env = base_env(GOCLIP_TASK_TOKEN=task["token"], MODE=mode)
    src, ws, out, said = work / "in", work / "ws", work / "done", work / "said"
    said.mkdir()
    pro(task, env, "report", job, n, "editing")
    pro(task, env, "fetch", job, n, str(src))
    step(["bash", "tools/goclip_workspace.sh", str(src), str(ws), mode, task.get("change", "")], {**base_env(), "LINK_MODULES": "1"})
    who = editor_user(ws, said)
    home = {"HOME": "/home/editor"} if who else {}
    step([*who, *(agent or [sys.executable, str(ROOT / "tools/goclip_agent.py")]), mode, str(said / "note.txt")],
         {**base_env(ANTHROPIC_API_KEY=os.getenv("ANTHROPIC_API_KEY", ""), GOCLIP_MODEL=os.getenv("GOCLIP_MODEL", ""),
                     GOCLIP_EDIT_MAX_USD=os.getenv("GOCLIP_EDIT_MAX_USD", "")), **home}, cwd=ws)
    step(["git", "config", "--global", "--add", "safe.directory", "*"], base_env())
    step(["bash", "tools/goclip_collect.sh", str(ws), str(out)], base_env())
    pro(task, env, "check", job, n, str(out))
    pro(task, env, "deliver", job, n, str(out), (said / "note.txt").read_text(encoding="utf-8").strip())


def auto(task: dict, work: Path) -> None:
    """The edit of one customer clip (auto_edit.py): no model writes code here, so it needs no key and no separate user."""
    step([sys.executable, "-m", "golide_engine.goclip.auto_edit", "make", task["job_id"], str(task["n"]), str(work / "auto"), task.get("change", "")],
         base_env(GOCLIP_TASK_TOKEN=task["token"], MODE="fix" if task.get("change") else "auto"))


def brand(task: dict, work: Path) -> None:
    pro(task, base_env(GOCLIP_TASK_TOKEN=task["token"], MODE="brand"), "brand", task["job_id"], str(task["n"]), str(work / "brand"))


def do(task: dict, work: Path) -> None:
    {"cut": cut, "edit": edit, "fix": edit, "brand": brand, "auto": auto}[task["kind"]](task, work)


def once() -> bool:
    """Takes one job and does it. False when the queue is empty."""
    can = f"edit={1 if os.getenv('ANTHROPIC_API_KEY') else 0}&links={1 if os.getenv('APIFY_TOKEN') else 0}"
    task = studio("POST", f"/api/runner/claim?{can}", os.environ["GOCLIP_RUNNER_KEY"]).get("task")
    if not task:
        return False
    work = Path(tempfile.mkdtemp(prefix="goclip-"))
    work.chmod(0o755)
    print(json.dumps({"goclip_runner": task["kind"], "job": task["job_id"], "n": task["n"]}), flush=True)
    try:
        do(task, work)
    except Exception as error:  # noqa: BLE001 - the customer gets the credit back and a plain reason
        note = work / "said" / "note.txt"
        said = note.read_text(encoding="utf-8").strip() if note.exists() else ""
        if said.startswith("Claude on the API"):         # the edit itself was made, a later step refused it
            cost = said.split(", ")[1] if "$" in said else ""      # what it cost us is still written down
            said = "the finished edit did not pass the checks" + (f" (the API, {cost})" if cost else "")
        print(json.dumps({"goclip_runner": "failed", "job": task["job_id"], "error": str(error)[:300]}), flush=True)
        studio("POST", "/api/runner/done", task["token"], {"ok": False, "note": said or "the machine could not finish this one"})
    else:
        studio("POST", "/api/runner/done", task["token"], {"ok": True})
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return True


if __name__ == "__main__":
    print(json.dumps({"goclip_runner": "done" if once() else "nothing waiting"}), flush=True)
