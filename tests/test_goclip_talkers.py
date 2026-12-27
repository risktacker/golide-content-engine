"""Pro's talker frames (goclip/talkers.py): who talks, whose window, and the cuts of the source."""
from golide_engine.goclip import talkers as T


def person(shot, x, y, size, a, b, room=None, talks=()):
    q = T.Track(shot, room=room, window=bool(room))
    c = a
    while c < b:
        q.seen.append((c, x, y, size))
        on = any(u <= c < v for u, v in talks)
        q.stir.append((c, (.5 if int(c * 5) % 3 else .05) if on else .02)); c = round(c + .2, 2)
    return q


def voice(length):
    return [(1.0 if int(i / 10 * 5) % 3 else .1) for i in range(int(length * 10) + 1)]


def test_the_one_whose_mouth_goes_with_the_voice_is_on_top():
    a, b = person(0, 400, 400, 200, 0, 20, talks=[(0, 10)]), person(0, 1500, 400, 200, 0, 20, talks=[(10, 20)])
    T.rooms([a, b], {}, 1920, 1080)
    talk = T.talker_at([a, b], voice(20), 20.0, [0.0])
    assert talk[20] is a and talk[85] is b
    plan = T.direct([a, b], [0.0], [], talk, 1920, 1080, 20.0)
    assert [g["row"][0] for g in plan] == ["two", "two"] and plan[0]["row"][2] is b and plan[1]["row"][2] is a


def test_nobody_is_shown_after_his_own_shot_and_the_frame_changes_on_the_cut():
    a, b = person(0, 400, 400, 180, 0, 5.1, talks=[(0, 5)]), person(1, 900, 400, 420, 5.13, 12, talks=[(5, 12)])
    T.rooms([a, b], {}, 1920, 1080)
    plan = T.direct([a, b], [0.0, 5.13], [], T.talker_at([a, b], voice(12), 12.0, [0.0, 5.13]), 1920, 1080, 12.0)
    assert plan[1]["from"] == 5.13 and plan[1]["row"][:2] == ("one", b) and plan[0]["row"][1] is a


def test_a_neighbour_does_not_show_in_his_frame():
    a, b = person(0, 700, 400, 200, 0, 4), person(0, 1200, 400, 200, 0, 4)
    T.rooms([a, b], {}, 1920, 1080)
    x, _, bw, _ = T.head(a.at(1), T.TOP, a.room)
    assert x + bw <= 951


def test_beside_webcams_the_shared_picture_stands_below():
    cams = [person(0, 120, 100 + 180 * i, 90, 0, 6, room=(12, 4 + 180 * i, 218, 172), talks=[(0, 6)] if i == 1 else ()) for i in range(4)]
    plan = T.direct(cams, [0.0], [], T.talker_at(cams, voice(6), 6.0, [0.0]), 1280, 720, 6.0)
    assert len(plan) == 1 and plan[0]["row"][1] is cams[1] and plan[0]["row"][2] == "shared" and plan[0]["screen"][0] >= 235


def test_a_tile_that_was_misread_gets_the_size_of_its_neighbours():
    cams = [person(0, 120, 100 + 180 * i, 90, 0, 6) for i in range(4)]
    cams[0].room, cams[0].window = (12, 4, 218, 172), True
    cams[3].room, cams[3].window = (12, 368, 1264, 348), True
    T.rooms([*cams], {}, 1280, 720)
    assert all(q.window and q.room[2:] == (218, 172) for q in cams) and [round(q.room[1]) for q in cams] == [4, 184, 364, 544]


def test_where_two_frames_stand_the_camera_is_still_and_the_scene_says_so():
    from golide_engine.goclip import library_edit as L
    frames = [{"from": 0, "to": 5.0, "kind": "two"}, {"from": 5.0, "to": 12.0, "kind": "one"}]
    made = L.in_frames([{"from": 0, "to": 3, "shot": "plain", "zoom": 1.2, "push": .1, "face": None}, {"from": 3, "to": 8, "shot": "plain", "zoom": 1.2, "push": .1, "face": None},
                        {"from": 8, "to": 12, "shot": "slam", "block": {"type": "number"}, "face": None}], frames)
    assert [(s["from"], s["to"], bool(s.get("two")), s.get("zoom")) for s in made] == [(0, 5.0, True, 1.0), (5.0, 8, False, 1.2), (8, 12, False, None)]
    cut = L.in_frames([{"from": 2.0, "to": 4.3, "shot": "strips", "zoom": 1, "push": 0, "face": None}], [{"from": 0, "to": 4.0, "kind": "one"}, {"from": 4.0, "to": 9, "kind": "two"}])
    assert [(s["shot"], s["from"], s["to"], bool(s.get("two"))) for s in cut] == [("strips", 2.0, 4.0, False), ("plain", 4.0, 4.3, True)]


def test_a_nod_is_not_speech_and_an_opening_mouth_is():
    import cv2
    import numpy as np
    def face(mouth, dx=0, dy=0):
        rng = np.random.default_rng(3); f = np.full((96, 96), 150, np.uint8)
        for x, y in ((32, 38), (64, 38)):
            cv2.ellipse(f, (x, y), (8, 4), 0, 0, 360, 30, -1); cv2.line(f, (x - 9, y - 9), (x + 9, y - 10), 60, 3)
        cv2.line(f, (48, 42), (45, 56), 110, 2); cv2.line(f, (43, 58), (53, 58), 90, 2); cv2.ellipse(f, (48, 74), (13, mouth), 0, 0, 360, 40, -1)
        f = np.clip(f + rng.normal(0, 3, f.shape), 0, 255).astype(np.uint8)
        return cv2.warpAffine(f, np.float32([[1, 0, dx], [0, 1, dy]]), (96, 96), borderMode=cv2.BORDER_REPLICATE).astype("float32")
    marks = ((.5, .77), (.5, .40), None)
    nod, speech = T._mouth(face(3), face(3, 2, 3), marks), T._mouth(face(3), face(8), marks)
    assert speech > 5 * nod


def test_a_face_on_the_page_and_a_stripe_do_not_spoil_the_tiles():
    import numpy as np
    ys = [87, 247, 442, 613]
    cams = [person(0, 140, y, 100, 0, 6) for y in ys]; page = person(0, 548, 362, 40, 0, 6)
    cams[0].room, cams[0].window = (4, 4, 226, 172), True
    cams[3].room, cams[3].window = (12, 368, 1264, 348), True
    page.room, page.window = (498, 340, 86, 70), True
    gx, gy = np.zeros((360, 639), np.uint8), np.zeros((359, 640), np.uint8)
    for n in range(4):
        gy[1 + 91 * n, :115] = 40; gy[min(358, 1 + 91 * n + 87), :115] = 40
    T.rooms([*cams, page], {0: [(gx, gy)] * 3}, 1280, 720)
    assert [abs(q.room[1] - 182 * n - 4) < 8 and q.room[2:] == (226, 172) for n, q in enumerate(cams[:3])] == [True] * 3 and cams[3].room[1] > 535
