"""Take one sentence out of a finished film when it stopped being true, picture and sound together (owner 2026-12-29: GoClip's film said the old free
minutes). No model, no new voice. film.mp4 + film.srt in, out.mp4 + out.srt out. python tools/film_line_out.py "Free gives you" "GoClip tag"."""
import re
import subprocess
import sys
from pathlib import Path

FADE = 0.14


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


def without(rows, a, b, start, end):
    return rows[:a] + [(s - (end - start), e - (end - start), t) for s, e, t in rows[b + 1:]]


def main(first: str, last: str) -> None:
    rows = cues(Path("film.srt").read_text(encoding="utf-8"))
    a, b = span(rows, first, last)
    start = (rows[a - 1][1] + rows[a][0]) / 2
    end = (rows[b][1] + rows[b + 1][0]) / 2
    print(f"cut {start:.2f} to {end:.2f}: {' '.join(r[2] for r in rows[a:b + 1])}")
    graph = (f"[0:v]trim=0:{start},setpts=PTS-STARTPTS[v0];[0:v]trim={end},setpts=PTS-STARTPTS[v1];[v0][v1]concat=n=2:v=1:a=0[v];"
             f"[0:a]atrim=0:{start + FADE / 2},asetpts=PTS-STARTPTS[a0];[0:a]atrim={end - FADE / 2},asetpts=PTS-STARTPTS[a1];[a0][a1]acrossfade=d={FADE}[a]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "film.mp4", "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "17",
                    "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "out.mp4"], check=True)
    Path("out.srt").write_text("\n".join(f"{i}\n{stamp(s)} --> {stamp(e)}\n{t}\n" for i, (s, e, t) in enumerate(without(rows, a, b, start, end), 1)), encoding="utf-8")
    Path("cut.txt").write_text(f"{start:.2f}", encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:3])
