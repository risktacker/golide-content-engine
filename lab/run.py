# stops the download I started for this one video, and reads what the runs cost; nothing is started
import json, os, urllib.request, urllib.error
from pathlib import Path
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True); tok = os.environ["APIFY_TOKEN"].strip()
def req(m, p):
    r = urllib.request.Request("https://api.apify.com/v2" + p, method=m, headers={"Authorization": f"Bearer {tok}"})
    try:
        with urllib.request.urlopen(r, timeout=60) as f: return json.loads(f.read() or b"{}")
    except urllib.error.HTTPError as e: return {"error": e.code}
rows = []
for r in req("GET", "/actor-runs?desc=1&limit=25")["data"]["items"]:
    if r["startedAt"] < "2026-12-30T17:00": continue
    mine = "pN4EAXGAVtQ" in json.dumps(req("GET", f"/actor-runs/{r['id']}/key-value-store/records/INPUT")) or "pN4EAXGAVtQ" in json.dumps(req("GET", f"/key-value-stores/{r['defaultKeyValueStoreId']}/records/INPUT"))
    if mine and r["status"] in ("READY", "RUNNING"): req("POST", f"/actor-runs/{r['id']}/abort")
    d = req("GET", f"/actor-runs/{r['id']}").get("data", {})
    rows.append([r["startedAt"], r.get("actId"), mine, r["status"], d.get("status"), d.get("usageTotalUsd"), (d.get("statusMessage") or "")[:120]])
(out / "said.json").write_text(json.dumps({"used": req("GET", "/users/me/limits")["data"]["current"]["monthlyUsageUsd"], "runs": rows}))
