import json
import subprocess
from pathlib import Path

import pytest

from golide_engine.goclip import clip, shared_file as sf

CASES = json.loads((Path(__file__).parent / "fixtures/shared_links.json").read_text())


@pytest.mark.parametrize("link,file", CASES)
def test_the_engine_reads_the_same_links_as_the_worker(link, file):
    assert sf.shared_file(link) == file


def test_a_drive_file_needs_no_download_key_and_a_page_is_refused(tmp_path, monkeypatch):
    monkeypatch.delenv("APIFY_TOKEN", raising=False)
    given = {"b": b"\0\0\0\x18ftypisom"}
    monkeypatch.setattr(subprocess, "run", lambda cmd, **_: Path(cmd[cmd.index("-o") + 1]).write_bytes(given["b"]))
    path, info = clip.fetch_source({"source_url": CASES[0][0], "title": "My talk"}, tmp_path, str)
    assert path.exists() and info["title"] == "My talk"
    given["b"] = b"<!DOCTYPE html>"
    with pytest.raises(RuntimeError, match="Anyone with the link"):
        clip.fetch_source({"source_url": CASES[0][0]}, tmp_path, str)
