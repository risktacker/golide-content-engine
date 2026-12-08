"""Owner 2026-12-05: a sentence that teaches a command or key shows it written, never a generic block."""
from types import SimpleNamespace as N

from golide_engine.edit import tutorial


def lines_of(text, t=0.0, step=0.3):
    words = []
    for w in text.split():
        words.append(N(text=w, start=t, end=t + step - 0.02))
        t += step
    return [N(words=words, text=text)]


def test_spoken_commands():
    assert tutorial.spoken_command("claude dash dash version".split()) == "claude --version"
    assert tutorial.spoken_command("slash help".split()) == "/help"


def test_finds_commands_folders_and_keys():
    text = ("Open a new terminal window and type claude then dash dash version. If it says command not found, close it. "
            "So make a new one called my first project. Move into it, type claude and press enter. "
            "Type this in plain words. Create a simple web page that says hello and shows today's date. "
            "Type slash help to see every command. Press escape to stop Claude in the middle of a task. "
            "And press the up arrow to bring back your last message.")
    ev = tutorial.find(lines_of(text))
    cmds = [c["text"] for e in ev if e["kind"] == "command" for c in e["commands"]]
    keys = [k["key"] for e in ev if e["kind"] == "keys" for k in e["keys"]]
    assert "claude --version" in cmds
    assert "mkdir my-first-project" in cmds and "cd my-first-project" in cmds and "claude" in cmds
    assert "/help" in cmds
    assert keys == ["Esc", "↑"]
    assert not any("create" in c or "plain" in c for c in cmds)       # a prompt in plain words is not a command
    enter = [e for e in ev if e["kind"] == "command" and any(c["text"] == "claude" for c in e["commands"])][0]
    assert enter["enter"] is not None


def test_apply_replaces_generic_block_and_keeps_teaching_ones():
    text = "Press escape to stop Claude. Type claude then dash dash version."
    lines = lines_of(text)
    scenes = [{"type": "metaphor", "start": 0.0, "duration": 1.8, "data": {"kind": "unlock"}},
              {"type": "prompt_card", "start": 1.8, "duration": 2.0, "data": {"text": "x"}},
              {"type": "host", "start": 0.0, "duration": 4.0, "data": {"place": "corner"}}]
    notes = []
    out = tutorial.apply(scenes, lines, notes)
    types = [s["type"] for s in out]
    assert "keys_card" in types and "metaphor" not in types
    assert "prompt_card" in types and "host" in types               # teaching block kept, Goli beside kept
    assert any("tutorial" in n for n in notes)


def test_keys_card_and_shown_terminal_draw(tmp_path):
    from golide_engine.edit.compose import Composer
    edit = {"format": "long", "duration": 6.0, "captions": [], "scenes": [
        {"type": "terminal", "start": 0.0, "duration": 3.0, "data": {
            "title": "Terminal", "shown": True, "ok": False, "mark": None, "enter_at": 2.0,
            "rows": [{"kind": "cmd", "text": "claude --version", "t": 0.0, "at": 0.5}]}},
        {"type": "keys_card", "start": 3.0, "duration": 3.0, "data": {"keys": [{"key": "Esc", "at": 0.5},
                                                                              {"key": "↑", "at": 1.5}]}}]}
    html = Composer("long").build(edit, tmp_path / "out").read_text()
    assert "claude --version" in html and "type this" in html and "Enter" in html
    assert ">Esc<" in html and ">↑<" in html and "real run" not in html


def test_recording_without_full_stops_never_becomes_one_huge_beat():
    """Owner 2026-12-08: word timings from his recording had no full stops; the whole video became one keys block."""
    from types import SimpleNamespace as N
    lines, t = [], 0.0
    for i in range(40):
        text = "press shift tab to change the mode" if i == 20 else "and this is how the tool works for you"
        ws = []
        for w in text.split():
            ws.append(N(text=w, start=t, end=t + 0.28))
            t += 0.3
        lines.append(N(words=ws, text=text))
    scenes = [{"type": "metaphor", "start": float(k * 5), "duration": 5.0, "data": {}} for k in range(int(t // 5) + 1)]
    out = tutorial.apply(scenes, lines, [])
    keys = [s for s in out if s["type"] == "keys_card"]
    assert len(keys) == 1 and keys[0]["duration"] < 4
    assert sum(1 for s in out if s["type"] == "metaphor") >= len(scenes) - 1
