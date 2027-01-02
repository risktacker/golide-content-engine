"""One whole customer job of each kind inside the runner's image, with a stand-in Studio and no AI (goclip-runner.yml).

It proves the things that break only on a real machine: ffmpeg, the caption fonts, the face finder, Remotion's browser, the
separate editor user, and that the editor can see neither the job's token nor the runner's key."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

FILES: dict[str, bytes] = {}
CALLS: list[tuple[str, dict]] = []
QUEUE: list[dict] = []
JOB = {"id": "job1", "title": "Test", "source_url": "", "upload_key": "temp/goclip/source/u-me/x.mp4", "kit": {"name": "Me", "lead": "By", "color": "#00AA88"}, "tag": 1}


class Studio(BaseHTTPRequestHandler):
    def log_message(self, *_): ...

    def _say(self, data, code=200, raw=None):
        body = raw if raw is not None else json.dumps(data).encode()
        self.send_response(code); self.send_header("content-length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def _body(self):
        return self.rfile.read(int(self.headers.get("content-length") or 0))

    def handle_one(self, method):
        url = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(url.query).items()}
        key = q.get("key", "")
        if url.path == "/api/runner/file":
            assert q["t"] == "gct_secret"
            if method == "GET":
                return self._say({}, 404) if key not in FILES else self._say(None, raw=FILES[key])
            if method == "PUT":
                FILES[key] = self._body(); return self._say({"ok": True})
            FILES.pop(key, None); return self._say({"ok": True})
        body = json.loads(self._body() or b"{}") if method == "POST" else {}
        auth = self.headers.get("authorization", "")
        if url.path == "/api/runner/claim":
            assert auth == "Bearer runner-key"
            return self._say({"task": QUEUE.pop(0) if QUEUE else None})
        assert auth == "Bearer gct_secret", (url.path, auth)
        CALLS.append((url.path, body))
        name = url.path.rsplit("/", 1)[-1]
        answers = {"job": JOB, "kit": {"kit": JOB["kit"], "logo_key": ""}, "budget": {"remaining": 1e12}, "charge": {"ok": True},
                   "moments": {"moments": [{"start": 1, "end": 36, "hook": 80, "flow": 80, "value": 80, "trend": 80, "title": "A test", "hook_line": "one two", "reason": "r"}]},
                   "plan": {"blocks": [{"type": "phrase", "quote": "one two three four."}, {"type": "list", "quote": "one two three", "items": ["one", "two", "three"]}]},
                   "meta": {"title": "A test #x", "description": "d", "hashtags": ["#x"], "tags": [], "keywords": ["three"], "emojis": [], "hook_text": "A short hook"}}
        return self._say(answers.get(name, {"ok": True}))

    def do_GET(self): self.handle_one("GET")
    def do_POST(self): self.handle_one("POST")
    def do_PUT(self): self.handle_one("PUT")
    def do_DELETE(self): self.handle_one("DELETE")


EDITOR = '''
import os, subprocess, sys
assert not any(k in os.environ for k in ("GOCLIP_TASK_TOKEN", "GOCLIP_RUNNER_KEY", "APIFY_TOKEN")), sorted(os.environ)
if os.getuid():                      # its own user: the runner's memory and keys are out of reach
    for pid in ("1", str(os.getppid())):
        try:
            open(f"/proc/{pid}/environ").read(); raise SystemExit("the editor could read the runner's keys")
        except PermissionError: pass
open("src/index.tsx", "w").write("""import React from "react";
import {registerRoot, Composition, AbsoluteFill, OffthreadVideo, staticFile} from "remotion";
const Clip = () => <AbsoluteFill><OffthreadVideo src={staticFile("clip.mp4")} /><div style={{position: "absolute", top: 300, left: 90, fontFamily: "Inter", fontSize: 90, color: "white"}}>Edited</div></AbsoluteFill>;
registerRoot(() => <Composition id="Clip" component={Clip} width={1080} height={1920} fps={30} durationInFrames=%s />);
""")
subprocess.run(["npx", "remotion", "render", "src/index.tsx", "Clip", "out/final.mp4", "--log=error"], check=True)
open("out/report.json", "w").write(\'{"shots": [{"at": 1.0, "what": "Title"}]}\')
open("PLAN.md", "w").write("plan")
open(sys.argv[2], "w").write("Claude on the API, $0.00, 1 min")
'''


def main() -> None:
    from golide_engine.goclip import runner
    server = ThreadingHTTPServer(("127.0.0.1", 0), Studio)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    runner.STUDIO = os.environ["GOLIDE_STUDIO_BASE_URL"] = f"http://127.0.0.1:{server.server_port}"
    os.environ["GOCLIP_RUNNER_KEY"] = "runner-key"
    tmp = Path(tempfile.mkdtemp()); tmp.chmod(0o755)
    video = tmp / "long.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=40", "-f", "lavfi", "-i", "sine=f=220:d=40",
                    "-pix_fmt", "yuv420p", "-shortest", str(video)], check=True)
    # a cut whose words are already known (the speech model itself was loaded when the image was built)
    words = [[i * 0.4, i * 0.4 + 0.35, w] for i, w in enumerate(["one", "two", "three", "four."] * 24)]
    FILES["temp/goclip/job1/cache/source.mp4"] = video.read_bytes()
    FILES["temp/goclip/job1/cache/cache.json"] = json.dumps({"origin": {"title": "T", "creator": "C"}, "words": words}).encode()
    QUEUE.append({"kind": "cut", "job_id": "job1", "n": 0, "change": "", "token": "gct_secret"})
    assert runner.once()
    assert CALLS[-1] == ("/api/runner/done", {"ok": True}), CALLS[-3:]
    assert ("/api/engine/goclip/charge", {"id": "job1", "seconds": 40.0}) in [(p, {**b, "seconds": round(b.get("seconds", 0), 0)}) for p, b in CALLS if p.endswith("charge")]
    assert {"temp/goclip/job1/goclip-01-first.mp4", "temp/goclip/job1/cache/clip-01.json", "temp/goclip/job1/cache/parts.json", "temp/goclip/job1/cache/part-000"} <= set(FILES)
    shown = [b["clips"][0] for p, b in CALLS if p.endswith("goclip/clips")]
    assert shown[0]["first"] == 1 and shown[0]["video_key"].endswith("goclip-01-first.mp4") and shown[0]["video_key"] in FILES and shown[0]["edit"] == 1 and len(shown) == 1, "the plain cut is shown and its edit asked for at once"
    print("cut: ok", flush=True)
    # the shot library: every plan's edit, then Pro's changes on the kept plan and the second version
    for tier, orders in (("free", [""]), ("starter", ["", "look:paper"]), ("pro", ["", "swap", "second"])):
        JOB.update(tier=tier, tag=1 if tier == "free" else 0)
        for order in orders:
            if order == "swap":
                order = f"swap:{[b for p, b in CALLS if p.endswith('/pro')][-1]['shots'][0]['at']}"
            QUEUE.append({"kind": "auto", "job_id": "job1", "n": 1, "change": order, "token": "gct_secret"})
            began = time.time()
            assert runner.once()
            assert CALLS[-1] == ("/api/runner/done", {"ok": True}), CALLS[-3:]
            told = [b for p, b in CALLS if p.endswith("/pro")][-1]
            assert told["status"] == ("second" if order == "second" else "done"), told
            if order != "second":
                assert told["project"] and told["shots"] and "temp/goclip/job1/goclip-01-project.tgz" in FILES, told
            print(f"library {tier} {order or 'first'}: ok, {time.time() - began:.0f} s", flush=True)
    made = [c for p, b in CALLS if p.endswith("goclip/clips") for c in b["clips"] if c.get("made")]
    assert len(made) == 1 and made[0]["video_key"] == "temp/goclip/job1/goclip-01.mp4" and {made[0]["video_key"], "temp/goclip/job1/goclip-01-src.mp4"} <= set(FILES), "the first edit made the clip ready, once"
    assert len(FILES["temp/goclip/job1/goclip-01-prob.mp4"]) > 200_000
    JOB.pop("tier")
    clip = tmp / "c.mp4"; clip.write_bytes(FILES["temp/goclip/job1/goclip-01-src.mp4"])
    length = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(clip)], capture_output=True, text=True, check=True).stdout)
    fake = tmp / "editor.py"; fake.write_text(EDITOR % ("{" + str(round(length * 30)) + "}")); fake.chmod(0o644)
    real = runner.edit
    runner.edit = lambda task, work: real(task, work, [sys.executable, str(fake)])
    for kind in ("edit", "fix"):
        QUEUE.append({"kind": kind, "job_id": "job1", "n": 1, "change": "Shorten the hook", "token": "gct_secret"})
        assert runner.once()
        assert CALLS[-1] == ("/api/runner/done", {"ok": True}), CALLS[-3:]
        told = [b for p, b in CALLS if p.endswith("/pro")][-1]
        assert told["status"] == "done" and told["branded"] == 1 and told["shots"] and told["fix"] == (kind == "fix"), told
        print(f"{kind}: ok", flush=True)
    assert "temp/goclip/job1/goclip-01-pro-old.mp4" in FILES
    # a broken job gives a plain reason, never a silence
    del FILES["temp/goclip/job1/goclip-01-src.mp4"]
    QUEUE.append({"kind": "edit", "job_id": "job1", "n": 1, "change": "", "token": "gct_secret"})
    assert runner.once() and CALLS[-1][1]["ok"] is False and CALLS[-1][1]["note"]
    print("failure told: ok", flush=True)


if __name__ == "__main__":
    main()
