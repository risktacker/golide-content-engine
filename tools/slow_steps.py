"""Which of the film writer's commands took longer than 2 minutes (2026-12-24: posy took 117 minutes and nothing said why)."""
import datetime
import json
import sys


def slow(lines, over=120):
    open_, found = {}, []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        t = e.get("written_at") or e.get("timestamp")
        content = (e.get("message") or {}).get("content")
        if not t or not isinstance(content, list):
            continue
        t = datetime.datetime.fromisoformat(t.replace("Z", "+00:00"))
        for c in content:
            if c.get("type") == "tool_use":
                i = c.get("input") or {}
                open_[c["id"]] = (t, c["name"], " ".join(str(i.get("command") or i.get("file_path") or i.get("url") or "").split())[:200])
            elif c.get("type") == "tool_result" and c.get("tool_use_id") in open_:
                at, name, what = open_.pop(c["tool_use_id"])
                if (t - at).total_seconds() > over:
                    found.append((round((t - at).total_seconds()), name, what))
    return sorted(found, reverse=True)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8", errors="replace") as f:
        found = slow(f)
    print("\n".join(f"{s} s  {name}  {what}" for s, name, what in found) or "no command took longer than 2 minutes")
