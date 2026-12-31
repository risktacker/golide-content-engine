# Two more minutes out of the file already paid for: read where it still stands, no new download
import json, os, sys, urllib.request
from pathlib import Path
sys.path.insert(0, "src")
from golide_engine import apify_video as A
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True)
def req(path):
    r = urllib.request.Request("https://api.apify.com/v2" + path, headers={"Authorization": "Bearer " + os.environ["APIFY_TOKEN"].strip()})
    return json.load(urllib.request.urlopen(r, timeout=60))
run = req("/acts/solidcode~youtube-video-downloader/runs/last?status=SUCCEEDED")["data"]
rows = req(f"/datasets/{run['defaultDatasetId']}/items?clean=1")
row = next(r for r in rows if "AVuwFPf_wD4" in json.dumps(r))
at = next(v for k, v in row.items() if isinstance(v, str) and v.startswith("http") and "youtu" not in v and "ytimg" not in v)
f = A._bring(at, out / "raw.mp4", (211, 337)); print("PART", f.name, f.stat().st_size, flush=True)
