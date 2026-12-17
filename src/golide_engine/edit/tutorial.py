"""Tutorial blocks (owner 2026-12-05, after course part 1: "commands should be written down, typing prompts just as
screenshots, not generic blocks... people need to learn and get something").

Nothing is removed from the engine: this pass only gives the beats that teach an action their own block, first in
line. A sentence that says what to type, run or press shows exactly that:
- a command ("type claude then dash dash version") -> a terminal with `claude --version` typed as it is said;
- a folder ("make a folder called my first project", "move into it") -> `mkdir my-first-project`, `cd ...`;
- a key ("press escape", "the up arrow", "slash help") -> the real keys on a keyboard, pressed on the word.
Where the storyboard already put a teaching block there (a typed command, a prompt, a real run, a real page walked
through), it stays. Any other block on such a sentence (a metaphor, a puppet, a layer stack, a circuit board, Goli
with one word) gives the sentence to the teaching block."""
from __future__ import annotations

import re
from typing import Any

TEACH = {"terminal", "keys_card", "prompt_card", "walkthrough", "steps_on_page", "browser_shot"}

KEYS = [  # spoken -> keycap (longest first)
    (("up", "arrow"), "↑"), (("down", "arrow"), "↓"), (("left", "arrow"), "←"), (("right", "arrow"), "→"),
    (("control", "c"), "Ctrl+C"), (("ctrl", "c"), "Ctrl+C"), (("control", "v"), "Ctrl+V"), (("ctrl", "v"), "Ctrl+V"),
    (("shift", "and", "tab"), "Shift+Tab"), (("shift", "tab"), "Shift+Tab"), (("escape",), "Esc"), (("esc",), "Esc"), (("enter",), "Enter"),
    (("return",), "Enter"), (("tab",), "Tab"), (("backspace",), "Backspace"), (("space", "bar"), "Space"),
]
SYMBOL = {"dash": "-", "hyphen": "-", "slash": "/", "dot": ".", "underscore": "_", "tilde": "~", "colon": ":",
          "at": "@", "equals": "="}
TYPE_VERBS = {"type", "run", "enter", "paste"}
STOP = {"and", "to", "into", "in", "inside", "on", "then", "it", "again", "now", "so", "which", "that", "this",
        "you'll", "you", "press", "hit", "for", "with", "or", "the", "them", "a", "an", "your", "commands", "code"}
ARTICLES = {"the", "a", "an", "your", "my", "this", "that", "some"}
FOLDER = re.compile(r"\b(?:make|create)\s+(?:a\s+)?(?:new\s+)?(?:folder|directory|one)\s+(?:called|named)\s+"
                    r"((?:[a-z0-9]+\s?){1,4})", re.I)
MOVE_IN = re.compile(r"\b(?:move|go|step|cd)\s+(?:in)?to\s+(?:it|that folder|the folder)\b", re.I)


def _w(word) -> str:
    return re.sub(r"[^a-z0-9'+-]", "", str(word.text).lower())


MAX_SPAN = 12.0     # a teaching beat is one sentence: never more than this many seconds


def sentences(lines) -> list[list]:
    """Sentences of the spoken words. A recording's word timings often carry no full stops (owner 2026-12-08: the
    course video came out as ONE 218 s 'sentence' and lost every block), so a screen line always ends a sentence too."""
    out = []
    for line in lines:
        cur = []
        for w in getattr(line, "words", []) or []:
            cur.append(w)
            if str(w.text).rstrip().endswith((".", "!", "?")):
                out.append(cur)
                cur = []
        if cur:
            out.append(cur)
    return out


# 2026-12-17 (owner, part 6: "One sentence", "Test it", "MCP tools" typed in a terminal as if they were commands):
# a terminal shows only what a terminal runs: a program people type, a slash command, a path or a flag
PROGRAMS = {"claude", "npx", "npm", "pnpm", "yarn", "node", "git", "gh", "mkdir", "cd", "ls", "dir", "cat", "echo", "touch",
            "python", "python3", "pip", "pip3", "uv", "brew", "curl", "wget", "code", "open", "cp", "mv", "rm", "chmod",
            "docker", "wrangler", "vercel", "netlify", "firebase", "supabase", "bun", "deno", "go", "cargo", "make",
            "winget", "choco", "sudo", "apt", "export", "set", "start", "powershell", "bash", "sh", "zsh", "ollama",
            "hyperframes", "remotion", "vite", "next", "flutter", "dotnet", "java", "javac", "ruby", "rails", "php"}


def real_command(text: str) -> bool:
    t = " ".join(str(text).split())
    if not t:
        return False
    first = t.split()[0].lower()
    return (first in PROGRAMS or t.startswith(("/", "./", "~/", "$")) or bool(re.match(r"^[\w.-]+\.(sh|py|js|ts)$", first))
            or (" --" in f" {t}" and len(t.split()) <= 6))


def spoken_command(tokens: list[str]) -> str:
    """'claude then dash dash version' -> 'claude --version'; 'slash help' -> '/help'."""
    out, glue = "", False
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t == "then" and i + 1 < len(tokens) and tokens[i + 1] in SYMBOL:
            i += 1
            continue
        if t in SYMBOL:
            sym = SYMBOL[t]
            out += ("" if glue or not out or sym in "./_:=@" else " ") + sym
            glue = True
        else:
            out += ("" if glue or not out else " ") + t
            glue = False
        i += 1
    return out.strip()


def _command_after(ws: list, k: int) -> tuple[str, float] | None:
    """The command typed after the verb at k: words up to the first stop word (a symbol word keeps it going)."""
    if str(ws[k].text).rstrip().endswith(":"):
        return None                       # "Type: make the background dark blue..." is a prompt, its own block
    toks, start = [], None
    j = k + 1
    while j < len(ws) and len(toks) < 8:
        t = _w(ws[j])
        if not t:
            break
        nxt = _w(ws[j + 1]) if j + 1 < len(ws) else ""
        if t in STOP and not (t == "then" and nxt in SYMBOL) and not (toks and toks[-1] in SYMBOL):
            break
        if start is None:
            start = float(ws[j].start)
        toks.append(t)
        if str(ws[j].text).rstrip().endswith((".", "!", "?")):
            break
        if str(ws[j].text).rstrip().endswith(","):
            ahead = [_w(x) for x in ws[j + 1:j + 3]]
            if not (ahead and (ahead[0] in SYMBOL or (ahead[0] == "then" and len(ahead) > 1 and ahead[1] in SYMBOL))):
                break
        j += 1
    if not toks:
        return None
    if j < len(ws) and _w(ws[j]) in ARTICLES and len(toks) == 1:
        return None                       # "make the background..." reads as English: a prompt, not a command
    if len(toks) > 4 and not any(t in SYMBOL for t in toks):
        return None                       # a sentence in plain words: a prompt (its own block), not a command
    if toks[0] in ("this", "in", "a", "your", "the", "it", "plain", "words", "something", "anything", "what",
                   "everything", "here", "there", "out", "up"):
        return None
    cmd = spoken_command(toks)
    if cmd.startswith("/"):
        cmd = "/" + "-".join(cmd[1:].split())          # "/release notes" is the skill /release-notes
    if not real_command(cmd):
        return None                       # plain words are not typed into a terminal
    return cmd, start


def find(lines) -> list[dict[str, Any]]:
    """Every sentence that teaches an action, with what to show and when each part is said."""
    events, folder = [], None
    for ws in sentences(lines):
        if not ws:
            continue
        a, b = float(ws[0].start), float(ws[-1].end)
        text = " ".join(str(w.text) for w in ws)
        low = [_w(w) for w in ws]
        cmds, keys = [], []
        m = FOLDER.search(text)
        if m:
            name = "-".join(re.sub(r"[^a-z0-9 ]", "", m.group(1).lower()).split())
            if name:
                folder = name
                at = next((float(w.start) for w in ws if _w(w) in ("called", "named")), a)
                cmds.append({"text": f"mkdir {folder}", "at": at})
        if folder and MOVE_IN.search(text):
            at = next((float(w.start) for w in ws if _w(w) in ("move", "go", "step")), a)
            cmds.append({"text": f"cd {folder}", "at": at})
        for k, t in enumerate(low):
            if t in TYPE_VERBS and t != "paste":
                got = _command_after(ws, k)
                if got and got[0] and not any(c["text"] == got[0] for c in cmds):
                    cmds.append({"text": got[0], "at": got[1]})
        k = 0
        while k < len(low):
            hit = None
            for spoken, cap in KEYS:
                if tuple(low[k:k + len(spoken)]) == spoken:
                    hit = (cap, len(spoken))
                    break
            # a key only where it is pressed: "press/hit/the ... key/arrow", never "enter your email"
            if hit and any(x in low[max(0, k - 3):k + hit[1] + 1] for x in ("press", "hit", "key", "arrow", "keys")) \
                    or hit and "remember" in low and hit[0] in ("Esc", "↑", "Ctrl+C"):
                keys.append({"key": hit[0], "at": float(ws[k].start)})
                k += hit[1]
                continue
            if low[k] == "slash" and k + 1 < len(low) and low[k + 1] and low[k + 1] not in STOP and not cmds:
                cmds.append({"text": "/" + low[k + 1], "at": float(ws[k].start)})
            k += 1
        if "paste" in low and not cmds and ("terminal" in low or "enter" in low):
            keys.append({"key": "Ctrl+V", "at": float(ws[low.index("paste")].start)})
        if cmds and keys and all(c["text"].startswith("/") for c in cmds):
            keys += [{"key": c["text"], "at": c["at"]} for c in cmds]      # a recap of keys and slash commands
            cmds = []
        keys.sort(key=lambda x: x["at"])
        if cmds:
            enter = next((x["at"] for x in keys if x["key"] == "Enter"), None)
            events.append({"kind": "command", "start": a, "end": b, "commands": cmds, "enter": enter,
                           "keys": [x for x in keys if x["key"] != "Enter"], "said": text})
        elif keys:
            seen, uniq = set(), []
            for x in keys:
                if x["key"] not in seen:
                    seen.add(x["key"])
                    uniq.append(x)
            events.append({"kind": "keys", "start": a, "end": b, "keys": uniq, "said": text})
    return events


def _scene(ev: dict, t0: float, dur: float) -> dict[str, Any]:
    if ev["kind"] == "command":
        rows = [{"kind": "cmd", "text": c["text"], "t": 0.0, "at": round(max(0.2, c["at"] - t0), 3)}
                for c in ev["commands"]]
        data = {"title": "Terminal", "rows": rows, "mark": None, "ok": False, "shown": True}
        if ev.get("enter") is not None:
            data["enter_at"] = round(max(0.3, ev["enter"] - t0), 3)
        return {"type": "terminal", "start": round(t0, 3), "duration": round(dur, 3), "in": "rise", "data": data,
                "_teach": True}
    return {"type": "keys_card", "start": round(t0, 3), "duration": round(dur, 3), "in": "rise", "_teach": True,
            "data": {"keys": [{"key": k["key"], "at": round(max(0.25, k["at"] - t0), 3)} for k in ev["keys"]]}}


def _covered(scenes: list[dict], a: float, b: float) -> bool:
    """A teaching block already shows most of this sentence."""
    got = 0.0
    for sc in scenes:
        if sc["type"] not in TEACH:
            continue
        s0, s1 = float(sc["start"]), float(sc["start"]) + float(sc["duration"])
        got += max(0.0, min(b, s1) - max(a, s0))
    return got >= 0.6 * (b - a)


def apply(scenes: list[dict], lines, notes: list[str], fmt: str = "long") -> list[dict]:
    """Give each teaching sentence its block (merged with the next one when they follow on), first in line."""
    events = [e for e in find(lines) if 0.6 <= e["end"] - e["start"] <= MAX_SPAN]
    if not events:
        return scenes
    spans = []
    for ev in events:
        if _covered(scenes, ev["start"], ev["end"]):
            continue
        prev = spans[-1] if spans else None
        if prev and prev["kind"] == ev["kind"] == "command" and ev["start"] - prev["end"] < 0.8 \
                and ev["end"] - prev["start"] <= MAX_SPAN:
            prev["commands"] += ev["commands"]
            prev["end"] = ev["end"]
            prev["enter"] = ev.get("enter") if ev.get("enter") is not None else prev.get("enter")
            continue
        spans.append(dict(ev, commands=list(ev.get("commands") or [])))
    if not spans:
        return scenes
    floor = 1.0 if fmt == "short" else 1.5
    out = list(scenes)
    for ev in spans:
        a, b = ev["start"], max(ev["end"], ev["start"] + floor)
        kept = []
        for sc in out:
            s0, s1 = float(sc["start"]), float(sc["start"]) + float(sc["duration"])
            beside = sc["type"] == "host" and (sc.get("data") or {}).get("place") != "studio"
            if beside or s1 <= a or s0 >= b or sc["type"] in ("chapter_card",):
                kept.append(sc)
                continue
            if s0 < a and a - s0 >= 0.4:
                kept.append(dict(sc, duration=round(a - s0, 3)))
            if s1 > b and s1 - b >= 0.4:
                d = dict(sc.get("data") or {})
                kept.append(dict(sc, start=round(b, 3), duration=round(s1 - b, 3), data=d))
        if any(sc["type"] == "chapter_card" and float(sc["start"]) < b and float(sc["start"]) + float(sc["duration"]) > a
               for sc in kept):
            card_end = max(float(sc["start"]) + float(sc["duration"]) for sc in kept if sc["type"] == "chapter_card"
                           and float(sc["start"]) < b and float(sc["start"]) + float(sc["duration"]) > a)
            a = max(a, card_end)
            if b - a < floor:
                out = kept
                continue
        kept.append(_scene(ev, a, b - a))
        out = kept
        what = ", ".join(c["text"] for c in ev.get("commands") or []) or ", ".join(k["key"] for k in ev["keys"])
        notes.append(f"tutorial: {a:.1f}-{b:.1f}s shows {ev['kind']} {what}")
    return sorted(out, key=lambda s: (float(s["start"]), s["type"] == "host"))
