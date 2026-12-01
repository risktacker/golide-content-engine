"""Trial (owner 2026-12-01): read a model video's screen every 0.5 s and capture, ourselves, what the script names.
Writes OUT/model-frames.json, OUT/captures/ and OUT/sheet.png. Nothing from the model video is kept."""
import json
import re
import sys
from pathlib import Path

from golide_engine.engine import model_frames as mf
from golide_engine.engine.source_capture import capture, contact_sheet

url, script_file, out = sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
result = mf.read(url, out / "model-frames.json")
script = re.sub(r"\[[^\]]*\]", " ", script_file.read_text(encoding="utf-8"))
leads = mf.pages_for(script, result)
(out / "leads.json").write_text(json.dumps(leads, indent=2), encoding="utf-8")
log = capture({"claims": [], "core_fact": script}, out / "captures", script=script, leads=leads)
print(json.dumps([{k: e.get(k) for k in ("url", "product", "ok", "error")} for e in log], indent=1))
try:
    contact_sheet(out / "captures", out / "sheet.png")
except Exception as error:  # noqa: BLE001
    print("sheet:", error)
