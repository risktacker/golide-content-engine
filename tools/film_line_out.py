"""Take sentences out of a finished film when it stopped being true, picture and sound together (owner 2026-12-29: GoClip's film said the old free
minutes). No model, no new voice. film.mp4 + film.srt in, out.mp4 + out.srt out. python tools/film_line_out.py "Free gives you...GoClip tag" ("first words...last words", one a sentence)."""
import re
import subprocess
import sys
from pathlib import Path

FADE, HOLD = 0.14, 0.28


def seconds(t: str) -> float:
    h, m, s = t.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def stamp(x: float) -> str:
    ms = round(max(0.0, x) * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def cues(srt: str) -> list[tuple[float, float, str]]:
    found = re.findall(r"(\d+:\d+:\d+[,.]\d+) --> (\d+:\d+:\d+[,.]\d+)\s*\n(.*?)(?:\n\s*\n|\Z)", srt.replace("\r", ""), re.S)
    return [(seconds(a), seconds(b), " ".join(t.split())) for a, b, t in found]


def span(rows: list[tuple[float, float, str]], first: str, last: str) -> tuple[int, int]:
    """The cues of the sentence, whole: a cue that also holds words of another sentence is refused."""
    a = next(i for i, r in enumerate(rows) if r[2].startswith(first))
    b = next(i for i, r in enumerate(rows[a:], a) if r[2].rstrip(".").endswith(last))
    return a, b


def without(rows, cuts):
    """The captions left over, each moved up by what was cut before it. cuts: (first cue, last cue, from, to)."""
    left = []
    for i, (s, e, t) in enumerate(rows):
        if any(a <= i <= b for a, b, _, _ in cuts):
            continue
        gone = sum(z - x for _, b, x, z in cuts if b < i)
        left.append((s - gone, e - gone, t))
    return left


def main(pairs: list[str]) -> None:
    rows, cuts = cues(Path("film.srt").read_text(encoding="utf-8")), []
    for first, last in (p.split("...", 1) for p in pairs):
        a, b = span(rows, first.strip(), last.strip())
        cuts.append((a, b, (rows[a - 1][1] + rows[a][0]) / 2, (rows[b][1] + rows[b + 1][0]) / 2))
        print(f"cut {cuts[-1][2]:.2f} to {cuts[-1][3]:.2f}: {' '.join(r[2] for r in rows[a:b + 1])}")
    cuts.sort()
    keep, at = [], 0.0
    for _, _, x, z in cuts:
        keep.append((at, x))
        at = z
    keep.append((at, None))
    v, sound, n = [], [], len(keep)
    for i, (x, z) in enumerate(keep):
        # a scene's old title still stands for a moment after the cut: the frame before the cut is held over it
        late = HOLD if i else 0
        end = f":end={z}" if z else ""
        hold = f",tpad=stop_mode=clone:stop_duration={HOLD}" if i < n - 1 else ""
        v.append(f"[0:v]trim=start={x + late}{end},setpts=PTS-STARTPTS{hold}[v{i}]")
        sound.append(f"[0:a]atrim=start={max(0, x - (FADE / 2 if i else 0))}{f':end={z + FADE / 2}' if z else ''},asetpts=PTS-STARTPTS[a{i}]")
    mix, last = [], "a0"
    for i in range(1, n):
        mix.append(f"[{last}][a{i}]acrossfade=d={FADE}[m{i}]")
        last = f"m{i}"
    graph = ";".join([*v, "".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[v]", *sound, *mix])
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "film.mp4", "-filter_complex", graph, "-map", "[v]", "-map", f"[{last}]", "-c:v", "libx264", "-crf", "17",
                    "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "out.mp4"], check=True)
    Path("out.srt").write_text("\n".join(f"{i}\n{stamp(s)} --> {stamp(e)}\n{t}\n" for i, (s, e, t) in enumerate(without(rows, cuts), 1)), encoding="utf-8")
    gone, marks = 0.0, []
    for _, _, x, z in cuts:
        marks.append(f"{x - gone:.2f}")
        gone += z - x
    Path("cut.txt").write_text("\n".join(marks), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
