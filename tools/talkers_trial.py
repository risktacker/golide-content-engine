"""Trial of the talker frames (goclip/talkers.py) on a free-to-use video of Wikimedia Commons. Nothing is posted, nothing is paid.
  find <words>                       lists videos: seconds, size, licence, title
  cut  <File:name> <start> <seconds> <folder> [plain]   frames it, edits it with the shot library (Pro), stills in <folder>/stills"""
import json, re, subprocess, sys, urllib.parse, urllib.request
from pathlib import Path

API = "https://commons.wikimedia.org/w/api.php?"


def ask(**q):
    r = urllib.request.Request(API + urllib.parse.urlencode({"format": "json", **q}), headers={"User-Agent": "GoClip/1.0 (https://golidee.com; hello@golidee.com)"})
    return json.load(urllib.request.urlopen(r, timeout=60))


def find(words: str) -> None:
    for query in words.split("|"):
        got = ask(action="query", generator="search", gsrsearch=f"filetype:video {query}", gsrnamespace=6, gsrlimit=30, prop="videoinfo", viprop="url|size|extmetadata", viextmetadatafilter="LicenseShortName")
        for p in (got.get("query") or {}).get("pages", {}).values():
            v = p["videoinfo"][0]
            if v.get("duration", 0) > 60 and v["width"] >= 1200 and v["width"] / v["height"] > 1.6:
                print("FOUND", round(v["duration"]), f"{v['width']}x{v['height']}", v["size"] // 10 ** 6, "MB", v["extmetadata"].get("LicenseShortName", {}).get("value"), "|", p["title"], flush=True)


def cut(title: str, start: float, seconds: float, work: Path, plain: bool) -> None:
    from golide_engine.goclip import clip, library_edit as L, talkers
    work.mkdir(parents=True, exist_ok=True); (work / "stills").mkdir(exist_ok=True)
    page = next(iter(ask(action="query", titles=title, prop="videoinfo", viprop="url|extmetadata", viextmetadatafilter="LicenseShortName|Artist")["query"]["pages"].values()))["videoinfo"][0]
    print("SOURCE", title, page["extmetadata"].get("LicenseShortName", {}).get("value"), re.sub("<[^>]+>", "", page["extmetadata"].get("Artist", {}).get("value", ""))[:80], flush=True)
    seg, clean = work / "seg.mp4", work / "clean.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-user_agent", "GoClip/1.0 (https://golidee.com; hello@golidee.com)", "-ss", str(start), "-i", page["url"], "-t", str(seconds), "-vf", "scale='min(1920,iw)':-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "15", "-c:a", "aac", str(seg)], check=True)
    frames = talkers.frame(seg, clean)
    print(json.dumps({"talkers": frames}), flush=True)
    from golide_engine.goclip.pro_edit import read_frames
    read_frames(seg, seconds, work / "stills/source.jpg", 2.0); read_frames(clean, seconds, work / "stills/framed.jpg", 1.0)
    if plain:                                             # the piece itself comes along, so the rules can be tuned on it without another run
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(seg), "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", str(work / "stills/seg.mp4")], check=True)
        return
    words = clip.transcribe(seg, work)
    sheet = {"duration": clip.probe(clean)["duration"], "words": [{"start": round(w.start, 3), "end": round(w.end, 3), "text": clip.clean_word(w.text)} for w in words], "frames": frames, "style": {}}
    (work / "clip.json").write_text(json.dumps(sheet)); print("WORDS", " ".join(w["text"] for w in sheet["words"]), flush=True)
    took = L.edit(clean, sheet, lambda _t: [], work / "w", work / "pro.mp4", 0, "pro", {"colour": "#E8BC54"})
    print(json.dumps({"edit": took}), flush=True)
    (work / "stills/pro.jpg").write_bytes((work / "w/sheet.jpg").read_bytes())


if __name__ == "__main__":
    find(sys.argv[2]) if sys.argv[1] == "find" else cut(sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), Path(sys.argv[5]), len(sys.argv) > 6 and sys.argv[6] == "plain")
