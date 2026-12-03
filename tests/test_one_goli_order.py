from golide_engine.edit.editor import one_goli


def test_one_goli_keeps_time_order_after_split():
    host = {"type": "host", "start": 0.0, "duration": 10.0, "data": {"place": "beside", "poses": [], "cues": []}}
    studio = {"type": "host", "start": 4.0, "duration": 2.0, "data": {"place": "studio", "poses": [], "cues": []}}
    pic = {"type": "photo", "start": 7.0, "duration": 2.0, "data": {}}
    out = one_goli([host, pic, studio])
    starts = [s["start"] for s in out]
    assert starts == sorted(starts)
