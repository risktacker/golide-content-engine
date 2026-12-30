# reads the downloader account's limit and starts one tiny run to see if it is open again; the figures leave locked
import json, os, urllib.request, urllib.error
from pathlib import Path
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True); tok = os.environ["APIFY_TOKEN"].strip(); said = {}
def req(m, p, b=None):
    r = urllib.request.Request("https://api.apify.com/v2" + p, data=json.dumps(b).encode() if b is not None else None, method=m, headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=90) as f: return json.loads(f.read() or b"{}")
    except urllib.error.HTTPError as e: return {"error": e.code, "why": e.read().decode()[:400]}
said["limits"] = req("GET", "/users/me/limits")
said["plan"] = {k: v for k, v in (req("GET", "/users/me").get("data", {}).get("plan") or {}).items() if "Usd" in k or k in ("id", "description")}
r = req("POST", "/acts/apify~hello-world/runs?waitForFinish=50&memory=256", {})
said["run"] = r if "error" in r else {k: r["data"].get(k) for k in ("status", "usageTotalUsd")}
(out / "said.json").write_text(json.dumps(said))
