from golide_engine.goclip import stream_part as sp

LIST = "#EXTM3U\n#EXT-X-TARGETDURATION:10\n" + "".join(f"#EXTINF:10.000,\n{i}.ts\n" for i in range(4320)) + "#EXT-X-ENDLIST\n"


def test_twenty_minutes_of_twelve_hours_is_only_those_pieces():
    head, picked, first, whole = sp.pieces(LIST, "https://v.net/abc/720p/index.m3u8", 21605, 22805)
    assert whole == 12 * 3600 and head == "" and first == 21600
    assert picked[0] == "https://v.net/abc/720p/2160.ts" and picked[-1].endswith("/2280.ts") and len(picked) == 121


def test_an_opening_piece_is_kept_and_a_part_past_the_end_is_empty():
    head, picked, _, _ = sp.pieces('#EXT-X-MAP:URI="init.mp4"\n#EXTINF:4,\na.mp4\n#EXTINF:4,\nb.mp4\n', "https://v.net/x/i.m3u8", 5, 7)
    assert head == "https://v.net/x/init.mp4" and picked == ["https://v.net/x/b.mp4"]
    assert sp.pieces(LIST, "https://v.net/i.m3u8", 50000, 50100)[1] == []


def test_the_part_starts_where_it_was_asked(monkeypatch, tmp_path):
    import subprocess
    ts = tmp_path / "ts"; ts.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=320x180:r=25:d=40", "-f", "lavfi", "-i", "sine=d=40", "-g", "25", "-c:v", "libx264", "-c:a", "aac",
                    "-f", "hls", "-hls_time", "4", "-hls_list_size", "0", str(ts / "index.m3u8")], check=True)
    asked = []
    monkeypatch.setattr(sp, "stream_address", lambda link, height=720: "https://v.net/index.m3u8")
    monkeypatch.setattr(sp, "_get", lambda url: asked.append(url) or (ts / url.rsplit("/", 1)[1]).read_bytes())
    out = sp.fetch_part("https://www.twitch.tv/videos/1", tmp_path / "o", 14, 24)
    long = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(out)], capture_output=True, text=True).stdout)
    assert 9.5 < long < 11.5 and len(asked) == 5        # the list and 4 pieces of 10
