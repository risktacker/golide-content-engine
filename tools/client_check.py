"""The writer's own gate for a client video's words and brand (config/client-script-brief.md); runs in its folder."""
import json
import sys

import client_video

wrong = client_video.script_problems(" ".join(open("script.txt", encoding="utf-8").read().split()), int(json.load(open("brief.json", encoding="utf-8"))["minutes"]))
brand = json.load(open("brand.json", encoding="utf-8"))
wrong += [f"{k} is missing in brand.json" for k in ("colors", "logo", "look") if not brand.get(k)]
print("\n".join(wrong) or "ok")
sys.exit(bool(wrong))
