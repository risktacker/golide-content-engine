"""Each video goes to its own playlist, once, and a playlist problem never stops a video (owner 2026-12-27)."""
from golide_engine.youtube import playlists


class _Call:
    def __init__(self, value): self.value = value
    def execute(self, **k):
        if isinstance(self.value, Exception): raise self.value
        return self.value


class YouTube:
    def __init__(self, names, inside=(), broken=False):
        self.names, self.inside, self.broken, self.added = names, set(inside), broken, []
    def playlists(self): return self
    def playlistItems(self): return _Items(self)
    def list(self, **kw):
        return _Call({"items": [{"id": f"id:{n}", "snippet": {"title": n}} for n in self.names]})


class _Items:
    def __init__(self, yt): self.yt = yt
    def list(self, **kw): return _Call({"items": [1] if kw["videoId"] in self.yt.inside else []})
    def insert(self, part, body):
        if self.yt.broken: return _Call(RuntimeError("quota"))
        s = body["snippet"]; self.yt.added.append((s["playlistId"], s["resourceId"]["videoId"])); return _Call({})


ALL = ["GoClip Shorts", "GOLIDE shorts", "Technology", "Best content"]


def test_each_kind_goes_to_its_own_playlist_however_the_name_is_written():
    yt = YouTube(ALL)
    for kind in ("clip", "short", "long"):
        assert playlists.add(yt, kind, "v-" + kind) == "added"
    assert yt.added == [("id:GoClip Shorts", "v-clip"), ("id:GOLIDE shorts", "v-short"), ("id:Technology", "v-long")]


def test_never_twice_never_invented_never_stops_the_video():
    assert playlists.add(YouTube(ALL, inside=["v"]), "long", "v") == "already there"
    other = YouTube(["Songs"])
    assert playlists.add(other, "clip", "v").startswith("no such playlist") and not other.added
    assert playlists.add(YouTube(ALL, broken=True), "short", "v").startswith("failed")


def test_a_plan_deletes_only_the_list_with_that_exact_title():
    gone = []
    class Y(YouTube):
        def delete(self, id): gone.append(id); return _Call({})
    playlists.tidy(Y(ALL), {"delete": {"id:Best content": "Best content", "id:Technology": "Something else"}})
    assert gone == ["id:Best content"]


def test_a_plan_puts_a_course_in_order_and_leaves_a_right_one_alone():
    class Items:
        def __init__(self, order): self.order, self.moves = list(order), 0
        def list(self, **kw):
            return _Call({"items": [{"id": "i" + v, "snippet": {"title": v, "position": k, "resourceId": {"videoId": v}}}
                                    for k, v in enumerate(self.order)]})
        def update(self, part, body):
            v = body["snippet"]["resourceId"]["videoId"]
            self.order.remove(v); self.order.insert(body["snippet"]["position"], v); self.moves += 1
            return _Call({})
    for start, moves in (("154326", True), ("123456", False)):
        items = Items(start)
        class Y(YouTube):
            def playlistItems(self): return items
        playlists.tidy(Y(ALL), {"order": {"p": list("123456")}})
        assert "".join(items.order) == "123456" and bool(items.moves) is moves
