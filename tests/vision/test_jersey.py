"""Known-answer tests for the jersey-number reader (decision record 03: only team plus jersey number, read twice, may
name a player). No footage and no recogniser: digits are drawn on coloured patches with blur and partial hiding, the
"recogniser" is a script that says what a perfect reader would see, and the vote is checked exactly."""
import ast, importlib.util, json, os, pathlib, re, shutil, subprocess, sys, types
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
from msu_alpha.vision import jersey
from msu_alpha.vision.jersey import Read, VoteParams, vote

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("jersey_read", ROOT / "tools" / "vision" / "jersey_read.py"); jr = importlib.util.module_from_spec(spec)
sys.modules["jersey_read"] = jr; spec.loader.exec_module(jr)

DARK, WHITE, GREEN = (40, 90, 30), (245, 245, 245), (60, 160, 60)   # BGR: a dark green kit, white digits, a mid green


def render(number: str, kit=DARK, ink=WHITE, hw=(64, 72), blur=1.0, shift=0, cover=None):
    """A torso patch with a number on it. shift moves the number sideways in pixels (part of it leaves the patch);
    cover = (x0, x1, colour) paints a block over those columns (another body in front). Returns (image, visible):
    visible = the digits of which at least 70 percent of the glyph width is still inside the patch and not covered."""
    h, w = hw; im = np.empty((h, w, 3), np.uint8); im[:] = kit
    scale, thick = 1.2, 3; (tw, th), _ = cv2.getTextSize(number, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)
    x = (w - tw) // 2 + shift; y = (h + th) // 2
    cv2.putText(im, number, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, ink, thick, cv2.LINE_AA)
    if cover:
        im[:, cover[0]:cover[1]] = cover[2]
    if blur:
        im = cv2.GaussianBlur(im, (0, 0), blur)
    visible, each = "", tw / len(number)
    for i, d in enumerate(number):
        a, b = x + i * each, x + (i + 1) * each; lo, hi = max(a, 0), min(b, w)
        if cover:
            lo, hi = (lo, min(hi, cover[0])) if cover[0] > a else (max(lo, cover[1]), hi)
        visible += d if (hi - lo) / each >= 0.7 else ""
    return im, visible


def rd(text, frame=0, conf=0.97, h=40, w=30, side_on=False, edge=False, occluded=0.0, source="pose"):
    return Read(frame, text, conf, h, w, side_on, edge, occluded, source)


def read_of(im, visible, frame, conf=0.98, side_on=False, occluded=0.0):
    """What a perfect recogniser returns for a rendered patch, with the mark test done on the pixels."""
    ink = jersey.ink_span(im)
    return Read(frame, visible, conf, im.shape[0], im.shape[1], side_on, (ink["touch_left"] or ink["touch_right"]) if ink["ink"] else None, occluded)


# ---------------------------------------------------------------- games

def test_only_training_games_pass():
    for g in ("G30", "G31", "G32", "G33", "G34", "G35", "G36", "G38"):
        assert jersey.require_training_game(g) == g
    for g in ("G25", "G26", "G27", "G28", "G29", "G37", "G05", "g30", "", None, 30, "Detroit"):
        with pytest.raises(jersey.GameRefused):
            jersey.require_training_game(g)


def test_a_path_that_names_another_game_is_refused():
    jersey.refuse_other_games("work/seg_G30_580_120.mp4", "cache/tracks_G31_rtdetr.json", "", "x/roster.json")
    for p in ("seg_G25_0_60.mp4", "cache/g27/tracks.json", "kpG29.npz", "regG05c/H.npy"):
        with pytest.raises(jersey.GameRefused):
            jersey.refuse_other_games("seg_G30_580_120.mp4", p)
    # every folder of a path counts, not only the file and the folder it is in
    assert jersey.game_codes("/data/G27/tracks/pass1/tracks.json", "g25/deep/er/tracks_G30.json") == {"G27", "G25", "G30"}
    for p in ("holdout/G27/tracks/pass1/tracks.json", "../G26/a/b/c/seg.mp4", "/x/regG29c/sub/sub/H.npy", "g28/a/b/kp.npz", "C:\\data\\G25\\a\\b\\t.json"):
        with pytest.raises(jersey.GameRefused):
            jersey.refuse_other_games("seg_G30_580_120.mp4", p)
    with pytest.raises(jersey.GameRefused):
        jr.parse_args(["G26/segments/720p/seg.mp4", "t.json", "--game", "G30", "--out", "o", "--parseq-dir", "p"])
    with pytest.raises(jersey.GameRefused):
        jr.parse_args(["--reads", "G27/run/private/reads_x.json", "--game", "G30", "--out", "o"])
    # lower-case random names of temporary folders do not look like a game; the training folders of this project pass
    assert jersey.game_codes("/tmp/tmpab3g25x/pytest-12/test_a0/t.json", "/var/folders/4t/0zg25n_82/T/x.json", "work/vision_m0/regG30c/H_per_frame.npy") == {"G30"}
    assert jersey.game_codes("a/G300.json", "a/G30_1.json") == {"G30"}


# ---------------------------------------------------------------- crop geometry

def pose(ls, rs, lh, rh, c=0.9):
    kp = np.zeros((17, 2)); conf = np.full(17, c)
    kp[jersey.L_SH], kp[jersey.R_SH], kp[jersey.L_HIP], kp[jersey.R_HIP] = ls, rs, lh, rh
    return kp, conf


def test_box_crop_without_keypoints():
    c = jersey.torso_crop((100, 100, 200, 300), (1280, 720))
    assert c == {"ok": True, "rect": (115, 136, 185, 210), "source": "box", "side_on": None, "why": ""}


def test_pose_crop_from_shoulders_to_hips():
    kp, conf = pose((180, 150), (120, 154), (170, 230), (130, 230))
    c = jersey.torso_crop((100, 100, 200, 300), (1280, 720), kp, conf)
    # top = the lower shoulder (154); bottom = hips (230); half width = 1.15 * 60 / 2 = 34.5 around x = 150
    assert c == {"ok": True, "rect": (116, 154, 184, 230), "source": "pose", "side_on": False, "why": ""}


def test_the_head_rows_are_never_in_the_crop():
    kp, conf = pose((180, 105), (120, 105), (170, 230), (130, 230))   # shoulders drawn too high, into the head region
    c = jersey.torso_crop((100, 100, 200, 300), (1280, 720), kp, conf)
    assert c["source"] == "pose" and c["rect"][1] == 136              # 100 + 0.18 * 200
    rng = np.random.default_rng(0)
    for _ in range(500):
        x1, y1 = rng.uniform(-40, 1200), rng.uniform(-40, 650); w, h = rng.uniform(20, 160), rng.uniform(40, 320); box = (x1, y1, x1 + w, y1 + h)
        kp = np.c_[rng.uniform(x1 - 20, x1 + w + 20, 17), rng.uniform(y1 - 20, y1 + h + 20, 17)]; conf = rng.uniform(0, 1, 17)
        for c in (jersey.torso_crop(box, (1280, 720), kp, conf), jersey.torso_crop(box, (1280, 720))):
            if c["ok"]:
                x0, y0, xe, ye = c["rect"]
                assert y0 >= y1 + jersey.HEAD_FRAC * h and y0 >= 0 and ye <= min(720, y1 + h) and x0 >= max(0, x1) and xe <= min(1280, x1 + w)
                assert ye - y0 >= jersey.MIN_CROP_H and xe - x0 >= jersey.MIN_CROP_W


def test_a_head_inside_the_torso_rows_is_cut_off_by_its_keypoints():
    """Arms raised: the box starts at the hands and the head sits lower than 18 percent of the box. On training G30 a
    confident head keypoint lay inside 141 of 11,011 crops before this rule (139 of them box-fraction crops)."""
    box = (100, 100, 200, 300); kp, conf = pose((180, 190), (120, 190), (170, 262), (130, 262)); conf[jersey.L_HIP] = 0.2   # torso points unsure: box crop
    assert jersey.torso_crop(box, (1280, 720), kp, conf)["rect"] == (115, 136, 185, 210)      # head keypoints at (0, 0): above the box, no effect
    kp[0] = (150, 165); kp[3] = (140, 160); conf[1] = conf[2] = conf[4] = 0.1                 # nose at y 165, one ear at 160; the other three unsure
    c = jersey.torso_crop(box, (1280, 720), kp, conf)
    assert c == {"ok": True, "rect": (115, 175, 185, 210), "source": "box", "side_on": None, "why": ""}   # 165 + 0.05 * 200
    kp[4] = (160, 400); assert jersey.torso_crop(box, (1280, 720), kp, conf)["rect"] == (115, 175, 185, 210)   # an unsure keypoint moves nothing
    conf[0] = 0.49; assert jersey.torso_crop(box, (1280, 720), kp, conf)["rect"][1] == 170                   # only the ear is left: 160 + 10
    conf[0] = 0.9; kp[0] = (150, 195)                                                         # head hanging into the torso rows: 15 rows left
    c = jersey.torso_crop(box, (1280, 720), kp, conf); assert not c["ok"] and c["why"] == "too_small"
    # the pose crop obeys the same line: the nose drawn below the shoulders pushes the top down
    kp, conf = pose((180, 150), (120, 154), (170, 230), (130, 230)); kp[0] = (150, 170)
    c = jersey.torso_crop(box, (1280, 720), kp, conf); assert c["source"] == "pose" and c["rect"] == (116, 180, 184, 230)
    kp[0] = (150, 120); assert jersey.torso_crop(box, (1280, 720), kp, conf)["rect"] == (116, 154, 184, 230)   # a head where it belongs changes nothing
    rng = np.random.default_rng(5); seen = 0
    for _ in range(2000):
        x1, y1 = rng.uniform(0, 1100), rng.uniform(0, 400); w, h = rng.uniform(30, 160), rng.uniform(80, 320); b = (x1, y1, x1 + w, y1 + h)
        kp = np.c_[rng.uniform(x1, x1 + w, 17), rng.uniform(y1, y1 + h, 17)]; kp[:5, 1] = rng.uniform(y1, y1 + 0.45 * h, 5); conf = rng.uniform(0, 1, 17)
        c = jersey.torso_crop(b, (1280, 720), kp, conf)
        if c["ok"]:
            seen += 1
            assert all(kp[i, 1] + jersey.HEAD_PAD * h <= c["rect"][1] for i in jersey.HEAD_KPS if conf[i] >= jersey.KP_CONF)
    assert seen > 200


def test_a_turned_body_is_marked_side_on_and_keeps_a_readable_width():
    kp, conf = pose((155, 150), (145, 150), (153, 230), (147, 230))   # shoulders 10 px apart on a torso 80 px high
    c = jersey.torso_crop((100, 100, 200, 300), (1280, 720), kp, conf)
    assert c["side_on"] is True and c["rect"] == (126, 150, 174, 230)   # half width = 0.30 * 80 = 24 around x = 150
    kp, conf = pose((168, 150), (132, 150), (160, 230), (140, 230))   # 36 / 80 = 0.45: not under the line
    assert jersey.torso_crop((100, 100, 200, 300), (1280, 720), kp, conf)["side_on"] is False


def test_unsure_or_impossible_keypoints_fall_back_to_the_box():
    box = (100, 100, 200, 300); want = (115, 136, 185, 210)
    kp, conf = pose((180, 150), (120, 154), (170, 230), (130, 230)); conf[jersey.L_HIP] = 0.49
    assert jersey.torso_crop(box, (1280, 720), kp, conf)["rect"] == want and jersey.torso_crop(box, (1280, 720), kp, conf)["source"] == "box"
    kp, conf = pose((180, 250), (120, 250), (170, 200), (130, 200))   # hips above shoulders
    c = jersey.torso_crop(box, (1280, 720), kp, conf); assert c["source"] == "box" and c["rect"] == want and c["side_on"] is None
    kp, conf = pose((180, 150), (120, 154), (170, 230), (130, np.nan))
    assert jersey.torso_crop(box, (1280, 720), kp, conf)["source"] == "box"


def test_small_and_broken_boxes_are_not_read():
    c = jersey.torso_crop((100, 100, 130, 160), (1280, 720)); assert not c["ok"] and c["why"] == "too_small"    # 0.37 * 60 = 22 rows
    assert jersey.torso_crop((100, 100, 100, 300), (1280, 720))["why"] == "bad_box"
    assert jersey.torso_crop((100, np.nan, 200, 300), (1280, 720))["why"] == "bad_box"
    c = jersey.torso_crop((1240, 100, 1340, 300), (1280, 720)); assert c["ok"] and c["rect"] == (1255, 136, 1280, 210)   # cut at the frame edge
    assert jersey.torso_crop((1262, 100, 1362, 300), (1280, 720))["why"] == "too_small"


def test_cover_by_another_box():
    assert jersey.occluded_share((0, 0, 10, 10), []) == 0.0
    assert jersey.occluded_share((0, 0, 10, 10), [(5, 0, 20, 10)]) == pytest.approx(0.5)
    assert jersey.occluded_share((0, 0, 10, 10), [(8, 0, 20, 10), (0, 0, 10, 3), (50, 50, 60, 60)]) == pytest.approx(0.3)
    assert jersey.occluded_share((0, 0, 10, 10), [(10, 0, 20, 10)]) == 0.0


# ---------------------------------------------------------------- marks, padding, decoding

@pytest.mark.parametrize("kit,ink", [(DARK, WHITE), (WHITE, DARK)])
@pytest.mark.parametrize("blur", [0, 1.0, 2.0])
def test_a_whole_number_sits_inside_the_crop(kit, ink, blur):
    for number in ("23", "7", "10", "0"):
        im, visible = render(number, kit, ink, blur=blur); s = jersey.ink_span(im)
        assert visible == number and s["ink"] and not s["touch_left"] and not s["touch_right"] and 0.1 < s["left"] < s["right"] < 0.9


@pytest.mark.parametrize("blur", [0, 1.0, 2.0])
def test_a_number_cut_by_the_crop_edge_touches_that_edge(blur):
    im, visible = render("23", shift=30, blur=blur); s = jersey.ink_span(im)
    assert visible == "2" and s["ink"] and s["touch_right"] and not s["touch_left"]
    im, visible = render("23", shift=-30, blur=blur); s = jersey.ink_span(im)
    assert visible == "3" and s["touch_left"] and not s["touch_right"]


def test_a_number_half_under_another_body_touches_the_edge_too():
    for x0 in (30, 38, 44, 50):                                    # a light kit in front of the right part of the patch
        im, visible = render("23", cover=(x0, 72, (230, 230, 230))); s = jersey.ink_span(im)
        # the cover reaches the right edge; when it is the larger class, the kit becomes the "marks" and reaches the left edge
        assert visible == "2" and s["ink"] and (s["touch_right"] or s["touch_left"])
    im, visible = render("23", cover=(38, 72, (230, 230, 230))); assert jersey.ink_span(im)["touch_left"] and not jersey.ink_span(im)["touch_right"]


def test_a_plain_patch_has_no_marks():
    im = np.empty((60, 60, 3), np.uint8); im[:] = DARK
    assert jersey.ink_span(im) == {"ink": False, "left": None, "right": None, "touch_left": False, "touch_right": False, "share": 0.0}
    noisy = np.clip(im.astype(int) + np.random.default_rng(0).integers(-6, 7, im.shape), 0, 255).astype(np.uint8)
    assert jersey.ink_span(noisy)["ink"] is False
    half = im.copy(); half[:, 30:] = WHITE   # half the patch is another colour: the two classes are equal, the "marks" reach an edge
    assert jersey.ink_span(half)["touch_right"] or jersey.ink_span(half)["touch_left"]


def test_letterbox_pads_with_the_border_colour_and_does_not_stretch():
    a = np.full((50, 40, 3), 77, np.uint8); a[10:40, 10:30] = (1, 2, 3)
    out = jersey.letterbox(a, 4.0)
    assert out.shape == (50, 200, 3) and (out[:, :80] == 77).all() and (out[:, 120:] == 77).all() and (out[:, 80:120] == a).all()
    wide = np.full((10, 100), 9, np.uint8); out = jersey.letterbox(wide, 4.0)
    assert out.shape == (25, 100) and (out[7:17] == wide).all() and (out == 9).all()
    assert jersey.letterbox(np.zeros((32, 128, 3), np.uint8), 4.0).shape == (32, 128, 3)
    ready = jr.prepare(render("23")[0], (32, 128)); assert ready.shape == (32, 128, 3) and ready.dtype == np.uint8
    assert np.abs(ready[:, :8].astype(int) - np.array(DARK)).max() <= 3   # the padding is kit colour, not black


def test_decoding_keeps_the_end_position_in_the_confidence():
    itos = ["[E]"] + list("0123456789") + ["a"]; p = np.full((5, 12), 0.001)
    p[0, 3], p[1, 4], p[2, 0] = 0.9, 0.8, 0.7; p[3, 5] = 0.99                      # "2", "3", end; what follows the end is ignored
    assert jersey.decode_probs(p, itos) == ("23", [0.9, 0.8, 0.7])
    q = np.full((2, 12), 0.001); q[0, 8], q[1, 2] = 0.95, 0.6                      # no end inside the output: confidence 0
    assert jersey.decode_probs(q, itos) == ("71", [0.95, 0.6, 0.0])
    e = np.full((3, 12), 0.001); e[0, 0] = 0.8
    assert jersey.decode_probs(e, itos) == ("", [0.8])
    l = np.full((3, 12), 0.001); l[0, 11], l[1, 0] = 0.9, 0.9
    assert jersey.decode_probs(l, itos)[0] == "a" and jersey.parse_number("a") is None


def test_what_counts_as_a_number():
    assert [jersey.parse_number(t) for t in ("7", "23", "0", "00", " 5 ", "99")] == ["7", "23", "0", "00", "5", "99"]
    assert all(jersey.parse_number(t) is None for t in ("07", "123", "", "2a", "S", "-1", "1 2", None, 23, "000"))


# ---------------------------------------------------------------- the gate on one read

def test_gate_reasons_one_by_one():
    ok = lambda r: jersey.is_confident(r)
    assert ok(rd("23")) == (True, "") and ok(rd("7")) == (True, "")
    assert ok(rd("2a")) == (False, "not_a_number") and ok(rd("")) == (False, "not_a_number")
    assert ok(rd("23", conf=0.89)) == (False, "low_conf") and ok(rd("23", conf=0.90)) == (True, "") and ok(rd("23", conf=float("nan"))) == (False, "low_conf")
    assert ok(rd("23", h=23)) == (False, "small_crop") and ok(rd("23", w=15)) == (False, "small_crop")
    assert ok(rd("23", occluded=0.26)) == (False, "occluded") and ok(rd("23", occluded=0.25)) == (True, "")
    assert ok(rd("7", edge=True)) == (False, "edge") and ok(rd("7", edge=None)) == (False, "no_marks")
    assert ok(rd("7", side_on=True)) == (False, "not_square_on") and ok(rd("7", side_on=None)) == (False, "not_square_on")
    # two digits need neither the mark test nor the pose: hiding a digit cannot add one
    assert ok(rd("23", edge=True, side_on=True)) == (True, "") and ok(rd("23", edge=None, side_on=None)) == (True, "")
    assert ok(rd("00", edge=True)) == (True, "") and ok(rd("0", edge=True)) == (False, "edge")


# ---------------------------------------------------------------- the vote, exactly

R23 = frozenset({"23", "7", "2", "00", "0"})


def test_two_agreeing_confident_reads_are_accepted():
    v = vote([rd("23", 0), rd("23", 30)], R23)
    assert v["status"] == "accepted" and v["number"] == "23" and v["agreed"] == "23" and v["n_confident"] == 2 and v["confident_counts"] == {"23": 2}


def test_one_confident_read_is_not_enough():
    v = vote([rd("23", 0), rd("23", 30, conf=0.6), rd("xx", 60)], R23)
    assert v["status"] == "single_read" and v["number"] is None and v["agreed"] == "23"
    assert v["n_reads"] == 3 and v["n_number_reads"] == 2 and v["unconfident_reasons"] == {"low_conf": 1, "not_a_number": 1}
    assert vote([], R23)["status"] == "no_confident_read" and vote([rd("ab", 0)], R23)["status"] == "no_confident_read"


def test_two_reads_must_be_apart_in_time():
    assert vote([rd("23", 0), rd("23", 9)], R23)["status"] == "reads_too_close"
    assert vote([rd("23", 0), rd("23", 3), rd("23", 6), rd("23", 9)], R23)["status"] == "reads_too_close"
    assert vote([rd("23", 0), rd("23", 10)], R23)["status"] == "accepted"
    assert vote([rd("23", 50), rd("23", 3)], R23)["status"] == "accepted"   # order of the reads does not matter


def test_any_confident_disagreement_blocks_the_tracklet():
    v = vote([rd("23", 0), rd("23", 30), rd("23", 60), rd("28", 90)], R23)
    assert v["status"] == "disagreement" and v["number"] is None and v["agreed"] is None and v["confident_counts"] == {"23": 3, "28": 1}
    assert v["off_roster_numbers"] == ["28"] and v["n_confident_off_roster"] == 1
    assert vote([rd("0", 0), rd("0", 30), rd("00", 60)], R23)["status"] == "disagreement"   # "0" and "00" are different numbers
    # a read under the confidence line does not disagree
    assert vote([rd("23", 0), rd("23", 30), rd("28", 60, conf=0.5)], R23)["status"] == "accepted"
    # with the veto of off-roster reads switched off, the off-roster read is only counted
    loose = vote([rd("23", 0), rd("23", 30), rd("28", 90)], R23, VoteParams(off_roster_vetoes=False))
    assert loose["status"] == "accepted" and loose["number"] == "23" and loose["off_roster_numbers"] == ["28"]
    assert vote([rd("23", 0), rd("23", 30), rd("7", 90)], R23, VoteParams(off_roster_vetoes=False))["status"] == "disagreement"   # both on the roster


def test_roster_check():
    reads = [rd("41", 0), rd("41", 30)]
    v = vote(reads, R23); assert v["status"] == "off_roster" and v["number"] is None and v["agreed"] == "41" and v["off_roster_numbers"] == ["41"]
    v = vote(reads, None); assert v["status"] == "agreed_unchecked" and v["number"] is None and v["roster_checked"] is False and v["off_roster_numbers"] == []
    assert vote(reads, frozenset({"41"}))["status"] == "accepted"
    assert vote(reads, R23, VoteParams(off_roster_vetoes=False))["status"] == "off_roster"
    assert vote([rd("41", 0)], R23)["status"] == "single_read"   # one off-roster read is one read, not an agreement


def test_a_half_hidden_two_digit_number_never_becomes_a_one_digit_number():
    """The case of the task: "23" seen five times with the "3" outside the crop or under another body. A perfect
    recogniser reads "2" with high confidence each time. No "2" may be accepted, although "2" is on the roster."""
    cut = [read_of(*render("23", shift=30, blur=b), frame=f) for f, b in ((0, 0), (15, 1.0), (30, 2.0))]
    covered = [read_of(*render("23", cover=(38, 72, (230, 230, 230))), frame=f, occluded=o) for f, o in ((45, 0.0), (60, 0.4))]
    assert [r.text for r in cut + covered] == ["2"] * 5 and all(r.edge for r in cut + covered)
    v = vote(cut + covered, R23)
    assert v["status"] == "no_confident_read" and v["number"] is None and v["unconfident_reasons"] == {"edge": 4, "occluded": 1}
    # the same tracklet with two whole views: "23" is accepted and the half views do not disturb it
    whole = [read_of(*render("23", blur=1.0), frame=f) for f in (90, 120)]
    assert [r.text for r in whole] == ["23", "23"] and not any(r.edge for r in whole)
    v = vote(cut + covered + whole, R23); assert v["status"] == "accepted" and v["number"] == "23"


def test_a_real_one_digit_number_needs_square_on_views_away_from_the_edges():
    whole = [read_of(*render("7", blur=1.0), frame=f) for f in (0, 30)]
    assert vote(whole, R23)["status"] == "accepted" and vote(whole, R23)["number"] == "7"
    turned = [read_of(*render("7", blur=1.0), frame=f, side_on=True) for f in (0, 30)]
    assert vote(turned, R23)["status"] == "no_confident_read" and vote(turned, R23)["unconfident_reasons"] == {"not_square_on": 2}
    no_pose = [read_of(*render("7"), frame=f, side_on=None) for f in (0, 30)]
    assert vote(no_pose, R23)["status"] == "no_confident_read"


def test_a_weaker_two_digit_read_vetoes_the_digit_it_contains():
    two = [rd("2", 0), rd("2", 30)]
    assert vote(two, R23)["status"] == "accepted"
    assert vote(two + [rd("23", 60, conf=0.6)], R23)["status"] == "may_be_partial"
    assert vote(two + [rd("32", 60, conf=0.5, occluded=0.9)], R23)["status"] == "may_be_partial"   # any crop, at or above the weak line
    assert vote(two + [rd("23", 60, conf=0.49)], R23)["status"] == "accepted"
    assert vote(two + [rd("45", 60, conf=0.6)], R23)["status"] == "accepted"                        # does not contain the digit
    assert vote(two + [rd("23", 60, conf=0.95)], R23)["status"] == "disagreement"                   # a confident one is a disagreement outright
    assert vote([rd("23", 0), rd("23", 30), rd("2", 60, conf=0.6)], R23)["status"] == "accepted"    # the rule runs one way only


def test_the_vote_does_not_depend_on_the_order_of_the_reads():
    reads = [rd("23", 0), rd("23", 40), rd("2", 10, edge=True), rd("28", 20, conf=0.7), rd("", 30), rd("23", 50, occluded=0.5)]
    want = vote(reads, R23); rng = np.random.default_rng(1)
    assert want["status"] == "accepted" and want["unconfident_reasons"] == {"edge": 1, "low_conf": 1, "not_a_number": 1, "occluded": 1}
    for _ in range(20):
        assert vote([reads[i] for i in rng.permutation(len(reads))], R23) == want


def _oracle(reads, roster, p):
    """The rule of the task written a second time, as plainly as possible, to check vote() against on random reads."""
    def number(t):
        return t if isinstance(t, str) and len(t) in (1, 2) and all(ch in "0123456789" for ch in t) and not (len(t) == 2 and t[0] == "0" and t != "00") else None
    sure = []
    for r in reads:
        n = number(r.text)
        if n is None or not r.conf >= p.conf_min or r.crop_h < 24 or r.crop_w < 16 or r.occluded > p.occluded_max:
            continue
        if len(n) == 1 and not (r.edge is False and r.side_on is False):
            continue
        sure.append((r.frame, n))
    seen = {n for _, n in sure}
    if len(seen) != 1:
        return None
    n = seen.pop(); frames = [f for f, _ in sure]
    if len(frames) < 2 or max(frames) - min(frames) < p.min_gap_frames:
        return None
    if len(n) == 1 and any(number(r.text) is not None and len(r.text) == 2 and n in r.text and r.conf >= p.weak_conf for r in reads):
        return None
    return n if roster is not None and n in roster else None


def test_the_vote_against_a_second_writing_of_the_rule_on_random_reads():
    rng = np.random.default_rng(11); texts = ["2", "3", "23", "32", "7", "0", "00", "07", "41", "", "2a", "123"]; p = VoteParams(); accepted = 0
    seen = {s: 0 for s in jersey.STATUSES}
    for trial in range(6000):
        pool = list(rng.choice(texts, size=rng.integers(1, 3), replace=False))          # one or two texts per tracklet, so that agreement happens
        reads = [Read(int(rng.integers(0, 40)), str(rng.choice(pool)), float(rng.choice([0.3, 0.5, 0.6, 0.89, 0.9, 0.97], p=[0.05, 0.05, 0.1, 0.1, 0.3, 0.4])),
                      int(rng.choice([23, 24, 40], p=[0.1, 0.3, 0.6])), int(rng.choice([15, 16, 30], p=[0.1, 0.3, 0.6])),
                      [True, False, None][rng.integers(3)] if rng.random() < 0.2 else False, [True, False, None][rng.integers(3)] if rng.random() < 0.2 else False,
                      float(rng.choice([0.0, 0.25, 0.26, 0.6], p=[0.6, 0.2, 0.1, 0.1]))) for _ in range(rng.integers(0, 7))]
        roster = [None, R23, frozenset({"41", "3"})][trial % 3]
        v = vote(reads, roster, p); want = _oracle(reads, roster, p); seen[v["status"]] += 1
        assert v["number"] == want and (v["status"] == "accepted") == (want is not None), (reads, roster, v)
        accepted += want is not None
    assert accepted > 100 and all(seen.values()), seen          # every status was reached, and many tracklets were accepted


def test_a_digit_hidden_inside_the_crop_what_is_caught_and_what_is_not():
    """ "23" with the "3" under a block that does not reach the side of the crop. When the block is another tracked box
    (a body, cover share over the limit) the read is not confident. When it is nothing the tracker knows (the player's
    own arm, the ball) and its colour is close to the kit, the mark test sees a clean single digit: this is the stated
    gap of the gate, closed only by the rest of the tracklet (one weaker view of both digits) or by the roster."""
    arm_like_kit = [read_of(*render("23", cover=(36, 62, (44, 96, 34))), frame=f) for f in (0, 30)]
    assert [r.text for r in arm_like_kit] == ["2", "2"] and not any(r.edge for r in arm_like_kit)
    assert vote(arm_like_kit, R23)["status"] == "accepted" and vote(arm_like_kit, R23)["number"] == "2"            # the gap, pinned
    assert vote(arm_like_kit, frozenset({"23", "7"}))["status"] == "off_roster"                                     # nobody wears 2: rejected
    assert vote(arm_like_kit + [rd("23", 60, conf=0.55, occluded=0.5)], R23)["status"] == "may_be_partial"          # one weaker whole view
    as_a_box = [read_of(*render("23", cover=(36, 62, (44, 96, 34))), frame=f, occluded=26 / 72) for f in (0, 30)]   # the same block as a tracked body
    assert vote(as_a_box, R23)["status"] == "no_confident_read" and vote(as_a_box, R23)["unconfident_reasons"] == {"occluded": 2}


def test_saved_reads_of_other_crop_settings_are_not_voted_on(tmp_path, monkeypatch):
    """The crop settings are part of the settings hash; reads made with other crop settings (here: before the head
    keypoint line existed) are refused by the second form of the tool instead of being voted on."""
    assert {"HEAD_FRAC", "HEAD_KPS", "HEAD_PAD", "MIN_CROP_H", "EDGE_FRAC"} <= set(jr.settings(3)["crop"])
    before = jr.sha_obj(jr.settings(3)); monkeypatch.setattr(jersey, "HEAD_PAD", 0.0); assert jr.sha_obj(jr.settings(3)) != before; monkeypatch.undo()
    assert jr.sha_obj(jr.settings(3)) == before and jr.sha_obj(jr.settings(2)) != before
    tracks, npz, frame = scene(tmp_path); by_f = jr.load_tracks(tracks)
    reads, counts = jr.read_clip(((f, frame) for f in range(6)), by_f, {}, jr._Scripted([("23", 0.97)] * 6), every=3)
    priv = tmp_path / "private"; jr.write_out(str(priv), "", "G30", "t", 3, jr.tracklet_table(by_f), reads, counts, {}, {}, None, {}, "fitting")
    saved = json.loads((priv / "reads_t.json").read_text()); del saved["settings"]["crop"]["HEAD_PAD"]; (priv / "reads_old.json").write_text(json.dumps(saved))
    monkeypatch.setattr(sys, "argv", ["jersey_read.py", "--reads", str(priv / "reads_old.json"), "--game", "G30", "--out", str(priv)])
    with pytest.raises(RuntimeError, match="other crop settings"):
        jr.main()


# ---------------------------------------------------------------- roster and teams

def test_roster_file(tmp_path):
    p = tmp_path / "roster.json"; p.write_text(json.dumps({"light": [23, 7, "00", 0], "dark": ["4", 15]}))
    assert jersey.load_roster(p, "G30") == {"light": frozenset({"23", "7", "00", "0"}), "dark": frozenset({"4", "15"})}
    for game in ("G25", "G29", "G05", None):
        with pytest.raises(jersey.GameRefused):
            jersey.load_roster(tmp_path / "does_not_exist.json", game)   # refused before the file is looked for
    q = tmp_path / "roster_G27.json"; q.write_text(p.read_text())
    with pytest.raises(jersey.GameRefused):
        jersey.load_roster(q, "G30")
    for bad in ({"light": [23, 23]}, {"light": [23, "23"]}, {"light": []}, {}, [23], {"light": [100]}, {"light": ["07"]}, {"light": [True]}, {"light": [2.0]}, {"light": 23}):
        p.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            jersey.load_roster(p, "G30")


def test_the_lighter_kit_group_and_the_roster_team_that_wears_it():
    ids = [1, 2, 3, 4, 5]; feats = [[200, 128, 128, 5], [190, 128, 128, 5], [60, 150, 140, 5], [70, 150, 140, 5], [120, 128, 128, 5]]
    groups = {1: "team_b", 2: "team_b", 3: "team_a", 4: "team_a"}
    assert jersey.kit_of_groups(ids, feats, groups) == {"team_a": "dark", "team_b": "light"}
    assert jersey.kit_of_groups(ids, feats, {1: "team_a", 2: "team_a", 3: "team_b"}) == {"team_a": "light", "team_b": "dark"}
    assert jersey.kit_of_groups(ids, feats, {1: "team_a"}) == {} and jersey.kit_of_groups(ids, feats, {1: "team_a", 9: "team_b"}) == {}
    # weights decide when a group is mixed: one long dark track against one short light one
    assert jersey.kit_of_groups(ids, feats, {1: "team_a", 3: "team_a", 5: "team_b"}, [10, 1, 900, 1, 50]) == {"team_a": "dark", "team_b": "light"}
    r = {"light": frozenset({"1"}), "dark": frozenset({"2"})}
    assert jersey.roster_team_of_kits(r) == {"light": "light", "dark": "dark"} and jersey.roster_team_of_kits(r, "light") == {"light": "light", "dark": "dark"}
    assert jersey.roster_team_of_kits(r, "dark") == {} and jersey.roster_team_of_kits(r, "Home") == {}   # a kit_light that contradicts the names switches the check off
    r = {"Home": frozenset({"1"}), "Away": frozenset({"2"})}
    assert jersey.roster_team_of_kits(r, "Away") == {"light": "Away", "dark": "Home"}
    assert jersey.roster_team_of_kits(r) == {} and jersey.roster_team_of_kits(r, "Nobody") == {} and jersey.roster_team_of_kits({"Home": frozenset({"1"})}, "Home") == {}


# ---------------------------------------------------------------- aggregates

def test_intervals():
    assert jersey.wilson(0, 0) is None and jersey.wilson(0, 10)[0] == 0.0 and jersey.wilson(10, 10)[1] == 1.0
    assert jersey.wilson(5, 10) == [0.2366, 0.7634]
    assert jersey.bootstrap_ratio([3, 5, 2], [3, 5, 2]) == [1.0, 1.0] and jersey.bootstrap_ratio([0, 0], [4, 6]) == [0.0, 0.0]
    assert jersey.bootstrap_ratio([], []) is None and jersey.bootstrap_ratio([0], [0]) is None
    num, den = [100, 0, 50, 0, 0, 20], [100, 80, 50, 40, 30, 20]; lo, hi = jersey.bootstrap_ratio(num, den, seed=3)
    assert lo < 170 / 320 < hi and 0.0 <= lo and hi <= 1.0 and jersey.bootstrap_ratio(num, den, seed=3) == [lo, hi]


def test_aggregate_exact():
    votes = {1: vote([rd("23", 0), rd("23", 30)], R23),                              # accepted
             2: vote([rd("23", 0), rd("23", 30), rd("28", 60)], R23),               # disagreement, one read off the roster
             3: vote([rd("41", 0), rd("41", 30)], R23),                              # agreed twice, off the roster
             4: vote([rd("7", 0)], None),                                            # one read, no roster for this tracklet
             5: vote([], R23)}
    n_frames = {1: 100, 2: 60, 3: 20, 4: 15, 5: 5}; spans = {1: (0, 99), 2: (0, 59), 3: (0, 19), 4: (0, 14), 5: (0, 4)}
    a = jersey.aggregate(votes, n_frames, spans, {1: "light", 2: "light", 3: "dark"})
    assert a["tracklets"] == 5 and a["track_frames"] == 200
    assert a["status_counts"] == {"accepted": 1, "agreed_unchecked": 0, "off_roster": 1, "may_be_partial": 0, "disagreement": 1, "reads_too_close": 0, "single_read": 1, "no_confident_read": 1}
    t = a["tracklets_with_an_accepted_number"]; assert (t["k"], t["n"], t["share"]) == (1, 5, 0.2) and t["interval_95_wilson"] == jersey.wilson(1, 5)
    f = a["track_frames_on_a_tracklet_with_an_accepted_number"]; assert (f["k"], f["n"], f["share"]) == (100, 200, 0.5) and f["interval_95_tracklets_resampled"][0] <= 0.5 <= f["interval_95_tracklets_resampled"][1]
    assert a["tracklets_agreed_twice_before_the_roster_check"]["k"] == 2 and a["track_frames_agreed_twice_before_the_roster_check"]["share"] == 0.6
    d = a["disagreement_inside_a_tracklet"]
    assert (d["tracklets_with_2_or_more_confident_reads"], d["of_those_with_more_than_one_number"], d["rate"]) == (3, 1, 0.3333)
    assert (d["confident_reads_in_those_tracklets"], d["of_those_not_the_tracklets_most_read_number"], d["read_rate"]) == (7, 1, 0.1429)
    o = a["off_roster"]
    assert (o["tracklets_with_a_roster_to_check"], o["confident_reads_checked"], o["confident_reads_off_roster"]) == (4, 7, 3)
    assert o["tracklets_with_any_off_roster_confident_read"] == 2 and o["tracklets_agreed_twice_on_an_off_roster_number"] == 1 and o["most_read_off_roster_numbers"] == {"41": 2, "28": 1}
    assert a["reads"] == {"all": 8, "a_number": 8, "confident": 8, "unconfident_by_first_reason": {}} and a["distinct_team_and_number_pairs_accepted"] == 1
    b = jersey.aggregate(votes, n_frames, spans, {1: "light", 2: "light", 3: "dark"}, min_frames=30)
    assert b["tracklets"] == 2 and b["track_frames"] == 160 and b["tracklets_with_an_accepted_number"]["share"] == 0.5 and b["off_roster"]["confident_reads_off_roster"] == 1
    empty = jersey.aggregate({}, {}); assert empty["tracklets"] == 0 and empty["tracklets_with_an_accepted_number"]["share"] is None


def test_one_player_cannot_be_in_two_places():
    acc = vote([rd("23", 0), rd("23", 30)], R23); votes = {1: acc, 2: acc, 3: acc, 4: acc, 5: vote([rd("23", 0)], R23)}
    spans = {1: (0, 100), 2: (50, 150), 3: (200, 300), 4: (60, 90), 5: (0, 300)}
    assert jersey.simultaneous_duplicates(votes, spans, {1: "light", 2: "light", 3: "light", 4: "dark", 5: "light"}) == 1   # 1 and 2 overlap; 3 is later; 4 is the other team; 5 is not accepted
    assert jersey.simultaneous_duplicates(votes, spans, {1: "light", 2: "light", 3: "light", 4: "light", 5: "light"}) == 3  # 1-2, 1-4, 2-4
    assert jersey.simultaneous_duplicates(votes, spans, {}) == 0
    a = jersey.aggregate(votes, {t: 10 for t in votes}, spans, {t: "light" for t in votes})
    assert a["pairs_of_one_team_with_the_same_accepted_number_at_once"] == 3 and a["distinct_team_and_number_pairs_accepted"] == 1


# ---------------------------------------------------------------- the tool, on made-up frames with a scripted recogniser

def scene(tmp_path):
    """60 frames, 1280 x 720. Track 1: a square-on "23" with a pose. Track 2: a "7" without a pose. Track 3: too small to read.
    Track 4 stands half in front of track 5 from frame 30 on."""
    boxes = {1: [100.0, 100.0, 180.0, 300.0], 2: [400.0, 100.0, 480.0, 300.0], 3: [700.0, 100.0, 725.0, 150.0], 4: [900.0, 100.0, 980.0, 300.0], 5: [940.0, 100.0, 1020.0, 300.0]}
    rows = [[f, t, b, 0.9] for f in range(60) for t, b in boxes.items() if not (t == 5 and f < 30)]
    tracks = tmp_path / "tracks_G30_test.json"; tracks.write_text(json.dumps({"tracks": rows}))
    kp = np.zeros((17, 2), np.float32); kp[[jersey.L_SH, jersey.R_SH, jersey.L_HIP, jersey.R_HIP]] = [[165, 140], [115, 140], [160, 215], [120, 215]]
    n = 60; npz = tmp_path / "kp_G30_test.npz"
    np.savez_compressed(npz, frame=np.arange(n, dtype=np.int32), track=np.ones(n, np.int32), kp=np.repeat(kp[None], n, 0), conf=np.ones((n, 17), np.float32),
                        box=np.repeat(np.array([[101.0, 100.0, 181.0, 301.0]], np.float32), n, 0))   # a pixel off the track box: matched by overlap
    frame = np.full((720, 1280, 3), 90, np.uint8); patch, _ = render("23", hw=(60, 40), blur=1.0); frame[150:210, 120:160] = patch
    return tracks, npz, frame


def test_reading_a_clip_with_a_scripted_recogniser(tmp_path):
    tracks, npz, frame = scene(tmp_path)
    by_f = jr.load_tracks(tracks); poses = jr.load_poses(npz)
    assert len(by_f) == 60 and len(by_f[0]) == 4 and len(by_f[30]) == 5 and set(poses) == set(range(60))
    kp, conf = jr.pose_of(by_f[0][0][1], poses[0]); assert kp is not None and jr.pose_of(by_f[0][1][1], poses[0]) == (None, None) and jr.pose_of(by_f[0][0][1], None) == (None, None)
    plan, geo = jr.plan_crops(by_f, poses, (1280, 720), 3)
    # 20 sampled frames: tracks 1, 2, 4 on all of them, track 5 on the last 10, track 3 never (too small)
    assert geo["boxes_on_sampled_frames"] == 90 and geo["crops"] == 70 and geo["not_read_too_small"] == 20
    assert geo["crops_from_pose"] == 20 and geo["crops_from_box"] == 50 and geo["crops_side_on_no"] == 20 and geo["crops_side_on_unknown"] == 50
    assert geo["crops_covered_over_limit"] == 20   # tracks 4 and 5 cover each other on the last 10 sampled frames
    assert plan[0][0][1]["rect"] == (112, 140, 168, 215) and plan[30][2][2] == pytest.approx(0.5) and plan[30][3][2] == pytest.approx(0.5)
    script = []
    for f in range(0, 60, 3):
        script += [("23", 0.97), ("7", 0.99), ("15", 0.95)] + ([("15", 0.95)] if f >= 30 else [])
    rec = jr._Scripted(script)
    reads, counts = jr.read_clip(((f, frame) for f in range(60)), by_f, poses, rec, every=3, batch=16)
    assert counts["frames_read"] == 20 and not rec.script and len(rec.seen) == 70
    assert {t: len(v) for t, v in reads.items()} == {1: 20, 2: 20, 4: 20, 5: 10}
    r = reads[1][0]; assert (r.frame, r.text, r.conf, r.crop_h, r.crop_w, r.side_on, r.edge, r.occluded, r.source) == (0, "23", 0.97, 75, 56, False, False, 0.0, "pose")
    assert reads[2][0].edge is None and reads[2][0].side_on is None and reads[4][-1].occluded == 0.5 and reads[4][0].occluded == 0.0
    assert counts["crops_with_marks"] == 20 and counts["crops_marks_touch_an_edge"] == 0
    tl = jr.tracklet_table(by_f); assert tl[5] == {"n_frames": 30, "first": 30, "last": 59} and tl[1]["n_frames"] == 60
    roster = {"light": frozenset({"23", "15"}), "dark": frozenset({"7"})}
    votes = jr.decide(reads, tl, {1: "light", 2: "dark", 4: "light"}, roster)
    assert votes[1]["status"] == "accepted" and votes[1]["number"] == "23"
    assert votes[2]["status"] == "no_confident_read"      # one digit, no pose, no marks: never confident, although "7" is on the roster
    assert votes[3]["status"] == "no_confident_read" and votes[3]["n_reads"] == 0
    assert votes[4]["status"] == "accepted" and votes[4]["n_confident"] == 10 and votes[4]["unconfident_reasons"] == {"occluded": 10}   # only the frames before track 5 arrives count
    assert votes[5]["status"] == "no_confident_read" and votes[5]["roster_checked"] is False
    with pytest.raises(RuntimeError):
        jr.read_clip([(0, frame), (3, frame[:, :640])], by_f, poses, jr._Scripted([("1", 0.9)] * 20), every=3)


def test_the_tool_votes_again_from_saved_reads_and_writes_only_aggregates_in_public(tmp_path, monkeypatch, capsys):
    tracks, npz, frame = scene(tmp_path)
    by_f = jr.load_tracks(tracks); poses = jr.load_poses(npz); script = []
    for f in range(0, 60, 3):
        script += [("23", 0.97), ("7", 0.99), ("15", 0.95)] + ([("15", 0.95)] if f >= 30 else [])
    reads, counts = jr.read_clip(((f, frame) for f in range(60)), by_f, poses, jr._Scripted(script), every=3)
    priv = tmp_path / "private"; tl = jr.tracklet_table(by_f)
    first = jr.write_out(str(priv), "", "G30", "t", 3, tl, reads, counts, {}, {"roster_check": "off"}, None, {"name": "scripted"}, "fitting")
    assert first["all_tracklets"]["status_counts"]["agreed_unchecked"] == 2 and first["all_tracklets"]["status_counts"]["accepted"] == 0   # no roster: nothing is a name
    teams = tmp_path / "teams_v2.json"; teams.write_text(json.dumps({"1": {"team": "team_a", "margin": 0.8}, "2": {"team": "team_b", "margin": 0.8},
                                                                     "4": {"team": "team_a", "margin": 0.1}, "5": {"team": "other", "margin": 0.9}}))
    feats = tmp_path / "team_features.json"; feats.write_text(json.dumps({"ids": [1, 2, 4, 5], "features": [[200, 128, 128, 5], [60, 150, 140, 5], [190, 128, 128, 5], [110, 128, 128, 9]], "samples": [60, 60, 60, 30]}))
    roster = tmp_path / "roster.json"; roster.write_text(json.dumps({"light": [23, 15], "dark": [7]}))
    agg = tmp_path / "agg.json"
    monkeypatch.setattr(sys, "argv", ["jersey_read.py", "--reads", str(priv / "reads_t.json"), "--game", "G30", "--out", str(priv), "--teams", str(teams),
                                      "--team-features", str(feats), "--roster", str(roster), "--agg", str(agg)])
    jr.main(); capsys.readouterr()
    a = json.loads(agg.read_text()); v = json.loads((priv / "votes_t.json").read_text())
    assert v["1"]["status"] == "accepted" and v["1"]["team"] == "light" and v["4"]["status"] == "agreed_unchecked" and v["4"]["team"] is None   # track 4: team margin too low, no roster check
    assert a["teams_and_roster"]["roster_check"] == "on" and a["teams_and_roster"]["of_those_with_a_confident_margin"] == 2
    assert a["all_tracklets"]["tracklets_with_an_accepted_number"] == {"k": 1, "n": 5, "share": 0.2, "interval_95_wilson": jersey.wilson(1, 5)}
    assert a["all_tracklets"]["track_frames_on_a_tracklet_with_an_accepted_number"]["share"] == round(60 / 270, 4)
    assert a["tracklets_of_30_frames_or_more"]["tracklets"] == 5 and a["game"] == "G30" and a["tier"] == "computable" and a["role_of_this_clip"] == "fitting"
    assert a["one_digit_reads_at_or_above_the_confidence_line"] == {"n": 20, "kept_confident": 0, "demoted_by": {"no_marks": 20}}
    assert a["settings_sha256"] == jr.sha_obj(jr.settings(3)) and a["settings"]["vote"]["conf_min"] == 0.9

    def tables(o, path=""):   # the aggregate rule of the Colab notebooks: no list over 32 entries, no dict over 64 keys
        if isinstance(o, dict):
            assert len(o) <= 64, path
            for k, x in o.items():
                tables(x, path + "/" + k)
        elif isinstance(o, list):
            assert len(o) <= 32, path
            for x in o:
                tables(x, path)
    tables(a)
    assert "tracklets" in json.loads((priv / "reads_t.json").read_text()) and not any(k in a for k in ("tracklets", "votes"))
    # another game, or reads of another game, are refused
    monkeypatch.setattr(sys, "argv", ["jersey_read.py", "--reads", str(priv / "reads_t.json"), "--game", "G25", "--out", str(priv)])
    with pytest.raises(jersey.GameRefused):
        jr.main()
    monkeypatch.setattr(sys, "argv", ["jersey_read.py", "--reads", str(priv / "reads_t.json"), "--game", "G31", "--out", str(priv)])
    with pytest.raises(jersey.GameRefused):
        jr.main()


def test_team_resolution_is_off_unless_everything_is_known(tmp_path):
    teams = tmp_path / "teams_v2.json"; teams.write_text(json.dumps({"1": {"team": "team_a", "margin": 0.8}, "2": {"team": "team_b", "margin": 0.31}, "3": {"team": "team_b", "margin": 0.29}}))
    feats = tmp_path / "team_features.json"; feats.write_text(json.dumps({"ids": [1, 2, 3], "features": [[60, 1, 1, 1], [200, 1, 1, 1], [210, 1, 1, 1]], "samples": [5, 5, 5]}))
    named = {"Home": frozenset({"1"}), "Away": frozenset({"2"})}
    assert jr.resolve_teams("", "", named, "Home")[0] == {} and jr.resolve_teams(str(teams), str(feats), None, "")[0] == {}
    got, note = jr.resolve_teams(str(teams), str(feats), named, ""); assert got == {} and note["roster_check"].startswith("off")
    got, note = jr.resolve_teams(str(teams), str(feats), named, "Away"); assert got == {1: "Home", 2: "Away"} and note["roster_check"] == "on"
    got, _ = jr.resolve_teams(str(teams), str(feats), {"light": frozenset({"1"}), "dark": frozenset({"2"})}, ""); assert got == {1: "dark", 2: "light"}


def test_selfcheck_and_arguments(capsys):
    jr.selfcheck(); assert "selfcheck ok" in capsys.readouterr().out
    a = jr.parse_args(["seg_G31_300_120.mp4", "tracks_G31_x.json", "--game", "G31", "--out", "o", "--parseq-dir", "p"]); assert a.role == "confirmation" and a.every == 3
    assert jr.parse_args(["--reads", "reads_G30.json", "--game", "G30", "--out", "o"]).role == "fitting"
    for bad in (["seg_G31_300_120.mp4", "t.json", "--game", "G30", "--out", "o", "--parseq-dir", "p"],     # the path names another training game
                ["seg.mp4", "t.json", "--game", "G30", "--out", "o"],                                      # no recogniser clone
                ["seg.mp4", "--game", "G30", "--out", "o", "--parseq-dir", "p"],                           # no tracks
                ["--game", "G30", "--out", "o"], ["s.mp4", "t.json", "--reads", "r.json", "--game", "G30", "--out", "o", "--parseq-dir", "p"]):
        with pytest.raises(SystemExit):
            jr.parse_args(bad)
    for bad in (["seg.mp4", "t.json", "--game", "G26", "--out", "o", "--parseq-dir", "p"], ["seg_G28.mp4", "t.json", "--game", "G30", "--out", "o", "--parseq-dir", "p"]):
        with pytest.raises(jersey.GameRefused):
            jr.parse_args(bad)


# ---------------------------------------------------------------- the notebook

NB = ROOT / "tools" / "vision" / "colab" / "vision_jersey_colab.ipynb"


def test_the_notebook_keeps_the_safety_design():
    nb = json.loads(NB.read_text()); code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]; text = "\n".join(code)
    assert nb["metadata"]["accelerator"] == "GPU" and nb["metadata"]["colab"]["gpuType"] == "T4"
    for src in code:
        ast.parse(src)                                                   # every cell is plain Python: no shell magics
    assert all(not c.get("outputs") for c in nb["cells"] if c["cell_type"] == "code")
    ns = {}; exec(code[0], ns)                                           # the settings cell uses the standard library only
    assert ns["SEGMENTS"] == {"G30": "seg_G30_580_120.mp4", "G31": "seg_G31_300_120.mp4"} and list(ns["SEGMENTS"]) == ["G30", "G31"]   # fitting clip first
    assert set(ns["TRAINING_GAMES"]) == set(jersey.TRAINING_GAMES) and ns["GPU_REQUIRED"] == "T4"
    assert ns["PRIV_DIR"].endswith("/work/vision_colab_private") and ns["OUT_DIR"] != ns["PRIV_DIR"] and "private" not in ns["OUT_DIR"]
    assert ns["OUT_DIR"].endswith("/work/vision_colab_out_jersey2") and ns["PRIV_PREFIX"] == "jersey2_" and ns["CROPS"] == "bands"   # the second run: new folder, new file prefix, the named setting
    assert '"--crops", CROPS' in code[8] and '"crops": CROPS' in code[8] and "(PRIV_DIR, (PRIV_PREFIX,))" in code[7] and '"jersey_reads_' not in text   # nothing of the first run is written or swept
    assert len(ns["PARSEQ_REF"]) == 40 and int(ns["PARSEQ_REF"], 16) >= 0
    assert not re.search(r"G2[5-9]|G0\d|G1\d", text) and "HF_TOKEN" in text and "STOP:" in text
    assert "pip install" not in text.replace('"-m", "pip", "install"', "") and "!" not in [s.lstrip()[:1] for src in code for s in src.splitlines()]
    assert ns["REPO_REF"] == ns["REPO_REF_PLACEHOLDER"] or ns["pin_problem"](ns["REPO_REF"]) == ""   # the placeholder until the push, then a full hash
    assert code[1].lstrip().splitlines()[1].startswith("if pin_problem(REPO_REF):") and "drive.mount" in code[2]   # an unpinned repo stops the run before Drive is mounted
    assert ns["ROSTER_DIR"].endswith("/work/vision_rosters") and "roster_" in code[3] and "is missing in" in code[3]   # a missing roster stops the run
    assert "@" not in text and "/Users/" not in text and not re.search(r"michigan|detroit|penn", text, re.I)     # no address, no home path, no team of a real roster
    for word in ("imwrite", "VideoWriter", "files.download", "drive.MountFile"):
        assert word not in text


def test_the_notebook_pin_roster_and_kit_checks_one_by_one():
    nb = json.loads(NB.read_text()); ns = {}; exec("".join(nb["cells"][1]["source"]), ns)
    pin, roster_problem, kit = ns["pin_problem"], ns["roster_problem"], ns["kit_light_of"]
    assert pin(ns["REPO_REF_PLACEHOLDER"]) and pin("") and pin(None) and pin("main") and pin("a337e12") and pin("A" * 40) and pin("g" * 40) and pin("a" * 41)
    assert pin("0123456789abcdef0123456789abcdef01234567") == "" and pin("c" * 40) == ""
    good = {"home": [0, 7, "00", "23", 99], "away": [1, 2]}
    assert roster_problem(good) == ""
    bad = [None, [], {}, {"home": [1]}, {"a": [1], "b": [2], "c": [3]}, {"home": [], "away": [1]}, {"home": "12", "away": [1]}, {"home": [1, 1], "away": [2]},
           {"home": [1, "1"], "away": [2]}, {"home": [100], "away": [2]}, {"home": [-1], "away": [2]}, {"home": ["07"], "away": [2]}, {"home": [True], "away": [2]},
           {"home": [1.0], "away": [2]}, {"home": ["x"], "away": [2]}, {"home": [None], "away": [2]}, {"home": ["000"], "away": [2]}]
    assert all(roster_problem(b) for b in bad)
    # the same verdict as the loader the tool uses, on every two-team case (the loader also takes one team or three; the notebook does not)
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        for i, obj in enumerate([good] + bad):
            if not isinstance(obj, dict) or len(obj) != 2:
                continue
            f = pathlib.Path(d) / f"roster_{i}.json"; f.write_text(json.dumps(obj))
            try:
                jersey.load_roster(str(f), "G30"); loads = True
            except ValueError:
                loads = False
            assert loads == (roster_problem(obj) == ""), obj
    kits = {"G30": {"light": "home", "seen_on_video": False}, "G31": {"light": "away", "seen_on_video": True}, "G32": {"light": "nobody"}, "G33": "home"}
    assert kit("G30", ["home", "away"], kits, "") == ("home", False, "") and kit("G31", ["away", "home"], kits, "") == ("away", True, "")
    assert kit("G30", ["home", "away"], kits, "away") == ("away", None, "")              # the settings cell overrides the file; whether it was seen is then not recorded
    assert kit("G30", ["light", "dark"], kits, "") == ("", None, "") and kit("G30", ["dark", "light"], {}, "light") == ("", None, "")
    for clip, teams, k, override in (("G30", ["light", "dark"], kits, "dark"), ("G32", ["home", "away"], kits, ""), ("G33", ["home", "away"], kits, ""),
                                     ("G34", ["home", "away"], kits, ""), ("G30", ["home", "away"], {}, ""), ("G30", ["home", "away"], kits, "guests"), ("G30", ["home", "away"], [], "")):
        name, seen, why = kit(clip, teams, k, override); assert name == "" and seen is None and why, (clip, override)


# ---------------------------------------------------------------- the roster a run can use, and the kit hint

def test_a_roster_the_check_cannot_use_is_an_error_not_a_silent_run(tmp_path, monkeypatch):
    two = {"home": frozenset({"1"}), "away": frozenset({"2"})}; named = {"light": frozenset({"1"}), "dark": frozenset({"2"})}
    assert jr.require_usable_roster(two, "home") == {"light": "home", "dark": "away"} and jr.require_usable_roster(named, "") == {"light": "light", "dark": "dark"}
    assert jr.require_usable_roster(named, "light") == {"light": "light", "dark": "dark"}
    for roster, kit, word in ((two, "", "say which"), (two, "guests", "not one of the two"), (named, "dark", "leave it out"), ({"home": frozenset({"1"})}, "home", "1 team"),
                              ({**two, "third": frozenset({"3"})}, "home", "3 team")):
        with pytest.raises(ValueError, match=word):
            jr.require_usable_roster(roster, kit)
    with pytest.raises(SystemExit):                                     # --kit-light without a roster
        jr.parse_args(["--reads", "reads_G30.json", "--game", "G30", "--out", "o", "--kit-light", "home"])
    roster = tmp_path / "roster.json"; roster.write_text(json.dumps({"home": [1], "away": [2]}))
    monkeypatch.setattr(sys, "argv", ["jersey_read.py", "--reads", str(tmp_path / "no_such_reads.json"), "--game", "G30", "--out", str(tmp_path / "o"), "--roster", str(roster)])
    with pytest.raises(ValueError, match="say which"):                  # stops on the roster before the reads file is even opened
        jr.main()
    assert not (tmp_path / "o").exists()


def test_the_kit_hint_counts_reads_off_the_roster_both_ways():
    roster = {"home": frozenset({"15", "3", "10"}), "away": frozenset({"13", "4", "10"})}
    reads = {1: [rd("15", f) for f in range(0, 30, 3)],                     # 10 confident reads, on home only
             2: [rd("13", f) for f in range(0, 12, 3)],                     # 4, on away only
             3: [rd("10", f) for f in range(0, 9, 3)],                      # 3, on both rosters: says nothing
             4: [rd("77", 0), rd("15", 3, conf=0.5), rd("x1", 6)],          # 1 confident read, on neither; the other two are not confident
             5: [rd("15", f) for f in range(0, 60, 3)]}                     # no team: not counted
    got = jr.kit_swap_check(reads, {1: "home", 2: "home", 3: "away", 4: "away"}, roster)
    assert (got["confident_reads"], got["tracklets_with_a_team_and_a_confident_read"], got["numbers_on_both_rosters"]) == (18, 4, 1)
    assert got["off_roster_as_given"] == {"k": 5, "share": round(5 / 18, 4), "interval_95_wilson_reads_as_independent": jersey.wilson(5, 18)}     # track 2 and the 77
    assert got["off_roster_if_swapped"]["k"] == 11 and got["reading"] == "fewer off the roster as given"                                         # track 1 and the 77
    turned = jr.kit_swap_check(reads, {1: "away", 2: "away", 3: "home", 4: "home"}, roster)
    assert (turned["off_roster_as_given"]["k"], turned["off_roster_if_swapped"]["k"]) == (11, 5) and turned["reading"].startswith("fewer off the roster if swapped")
    assert jr.kit_swap_check({3: reads[3]}, {3: "home"}, roster)["reading"].startswith("the same either way")
    assert jr.kit_swap_check({}, {}, roster)["reading"].startswith("no confident read") and jr.kit_swap_check({}, {}, roster)["off_roster_as_given"]["share"] is None
    assert jr.kit_swap_check(reads, {1: "home"}, None) is None and jr.kit_swap_check(reads, {1: "home"}, {"home": frozenset({"1"})}) is None


# ---------------------------------------------------------------- end to end: the command line and the notebook on a drawn clip with a stand-in recogniser

STUB_HUBCONF = """
dependencies = ["torch"]
import torch

CHARS = "0123456789abcdefghijklmnopqrstuvwxyz"
ANSWERS = (("15", 0, 1, 2), ("13", 2, 0, 1), ("77", 1, 0, 2))   # red marks, blue marks, green marks: (text, bright channel, dark, dark) of the RGB input


class _Tokenizer:
    def __init__(self):
        self._itos = ("[E]",) + tuple(CHARS) + ("[B]", "[P]"); self.eos_id = 0; self.bos_id = len(CHARS) + 1; self.pad_id = len(CHARS) + 2


class _HParams:
    img_size = [32, 128]


class Stub(torch.nn.Module):
    \"\"\"NOT a recogniser and not a network: answers from the colour of the marks in the crop. The same attributes and output
    shape as the model jersey_read.Parseq expects (tokenizer._itos, tokenizer.eos_id, hparams.img_size, logits (n, 26, classes)).\"\"\"

    def __init__(self):
        super().__init__(); self.tokenizer = _Tokenizer(); self.hparams = _HParams(); self.anchor = torch.nn.Parameter(torch.zeros(1))

    def forward(self, x):
        assert x.ndim == 4 and tuple(x.shape[1:]) == (3, 32, 128) and x.dtype == torch.float32 and float(x.min()) >= -1.0001 and float(x.max()) <= 1.0001
        itos = self.tokenizer._itos; out = torch.zeros((x.shape[0], 26, len(itos) - 2), device=x.device)
        for i in range(x.shape[0]):
            text = ""
            for answer, hi, lo1, lo2 in ANSWERS:
                if float(((x[i, hi] > 0.3) & (x[i, lo1] < 0.0) & (x[i, lo2] < 0.0)).float().mean()) > 0.01:
                    text = answer
            for k in range(26):
                out[i, k, itos.index(text[k]) if k < len(text) else 0] = 12.0
        return out


def parseq(pretrained=False, **kwargs):
    return Stub()
"""
MARKS = {"red": (30, 30, 230), "blue": (230, 30, 30), "green": (30, 230, 30)}   # BGR, as the frames are
DRAWN = {1: ("light", "red"), 2: ("light", "blue"), 3: ("light", None), 4: ("dark", "blue"), 5: ("dark", "green"), 6: ("dark", "blue"), 7: ("ref", "red"), 8: ("ref", None)}
KIT_BGR = {"light": (220, 220, 220), "dark": (50, 50, 50), "ref": (125, 125, 125)}
KIT_LAB = {"light": (200.0, 128.0, 128.0, 5.0), "dark": (60.0, 128.0, 128.0, 5.0), "ref": (125.0, 128.0, 128.0, 45.0)}   # what the detection cache holds per box


def stub_recogniser(folder) -> str:
    folder = pathlib.Path(folder); folder.mkdir(parents=True, exist_ok=True)
    (folder / "hubconf.py").write_text(STUB_HUBCONF); (folder / "LICENSE").write_text("Apache License\nVersion 2.0 (a stand-in for the tests; no recogniser is in this folder)\n")
    return str(folder)


def drawn_clip(folder, clip: str, seg_name: str, track_sets=("t",), det="d", pose_on="t", pose="p") -> dict:
    """A 60-frame clip drawn here (no footage) and the caches the notebook expects for it. Eight standing boxes: three in a
    light kit, three in a dark kit, two referees; coloured blocks stand for the numbers (red 15, blue 13, green 77, see the
    stand-in recogniser). Track 1 has a square-on pose, the others none. Returns the paths."""
    from msu_alpha.vision import track
    folder = pathlib.Path(folder); (folder / "segs").mkdir(parents=True, exist_ok=True); (folder / "cache").mkdir(parents=True, exist_ok=True)
    boxes = {t: [40.0 + 150 * (t - 1), 100.0, 120.0 + 150 * (t - 1), 300.0] for t in DRAWN}
    frame = np.full((720, 1280, 3), 110, np.uint8)
    for t, (kit, mark) in DRAWN.items():
        x = int(boxes[t][0]); frame[136:216, x + 8:x + 72] = KIT_BGR[kit]
        if mark:
            frame[150:195, x + 28:x + 52] = MARKS[mark]
    seg = folder / "segs" / seg_name
    w = cv2.VideoWriter(str(seg), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (1280, 720)); assert w.isOpened()
    for _ in range(60):
        w.write(frame)
    w.release()
    rows = [[f, t, b, 0.9] for f in range(60) for t, b in boxes.items()]
    out = {"segment": str(seg), "tracks": {}}
    for run in track_sets:
        out["tracks"][run] = str(folder / "cache" / f"tracks_{clip}_{det}_{run}.json"); pathlib.Path(out["tracks"][run]).write_text(json.dumps({"tracks": rows}))
    kp = np.zeros((17, 2), np.float32); kp[[jersey.L_SH, jersey.R_SH, jersey.L_HIP, jersey.R_HIP]] = [[105, 140], [55, 140], [100, 215], [60, 215]]
    out["kp"] = str(folder / "cache" / f"kp_{clip}_{det}_{pose_on}_{pose}.npz")
    np.savez_compressed(out["kp"], frame=np.arange(60, dtype=np.int32), track=np.ones(60, np.int32), kp=np.repeat(kp[None], 60, 0), conf=np.ones((60, 17), np.float32),
                        box=np.repeat(np.array([boxes[1]], np.float32), 60, 0))
    out["dets"] = str(folder / "cache" / f"dets_{clip}_{det}.npz")
    track.save_dets(out["dets"], [(f, b, 0.9, "person", True, tuple(v + 0.5 * t if i == 0 else v for i, v in enumerate(KIT_LAB[DRAWN[t][0]]))) for f in range(60) for t, b in boxes.items()],
                    [(f, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]) for f in range(60)])
    return out


# what the drawn clip must give when the team in the light kit is "home" (rosters below), per track: status
ROSTER_DRAWN = {"home": [15, 3], "away": [13, 4]}
ROSTER_DRAWN_2 = {"north": [15, 3], "south": [13, 4, 88]}   # a second game: other team names and another roster size, the same verdicts for the drawn numbers
EXPECT_HOME_LIGHT = {"accepted": 3, "agreed_unchecked": 1, "off_roster": 2, "may_be_partial": 0, "disagreement": 0, "reads_too_close": 0, "single_read": 0, "no_confident_read": 2}
EXPECT_AWAY_LIGHT = {**EXPECT_HOME_LIGHT, "accepted": 1, "off_roster": 4}


def test_the_command_line_reads_a_drawn_clip_through_the_recogniser_class(tmp_path, monkeypatch, capsys):
    """The video form of the tool from its command line, with jersey_read.Parseq loading a stand-in through torch.hub
    exactly as it loads the real model: frames decoded, crops cut, padded, turned to RGB tensors, decoded, voted."""
    pytest.importorskip("torch")
    monkeypatch.setenv("TORCH_HOME", str(tmp_path / "torch_home"))
    c = drawn_clip(tmp_path, "G30", "seg_G30_580_120.mp4"); stub = stub_recogniser(tmp_path / "recogniser"); priv = tmp_path / "private"; agg = tmp_path / "agg.json"
    teams = tmp_path / "teams_v2.json"; teams.write_text(json.dumps({str(t): {"team": {"light": "team_b", "dark": "team_a", "ref": "other"}[k], "margin": 0.9} for t, (k, _) in DRAWN.items()}))
    feats = tmp_path / "team_features.json"; feats.write_text(json.dumps({"ids": list(DRAWN), "features": [list(KIT_LAB[k]) for k, _ in DRAWN.values()], "samples": [60] * 8}))
    roster = tmp_path / "roster.json"; roster.write_text(json.dumps(ROSTER_DRAWN))
    base = ["jersey_read.py", c["segment"], c["tracks"]["t"], "--game", "G30", "--parseq-dir", stub, "--out", str(priv), "--kp", c["kp"], "--teams", str(teams),
            "--team-features", str(feats), "--roster", str(roster), "--agg", str(agg), "--every", "3", "--device", "cpu", "--tag", "drawn"]
    monkeypatch.setattr(sys, "argv", base + ["--kit-light", "home"]); jr.main(); capsys.readouterr()
    a = json.loads(agg.read_text()); votes = json.loads((priv / "votes_drawn.json").read_text()); reads = json.loads((priv / "reads_drawn.json").read_text())
    assert a["crops_and_frames"]["frames_read"] == 20 and a["crops_and_frames"]["crops"] == 160 and a["crops_and_frames"]["crops_from_pose"] == 20
    assert a["recogniser"]["input_hw"] == [32, 128] and a["recogniser"]["classes"] == 37 and a["teams_and_roster"]["roster_check"] == "on"
    assert {t: (v["status"], v["agreed"], v["team"]) for t, v in votes.items()} == {
        "1": ("accepted", "15", "home"), "2": ("off_roster", "13", "home"), "3": ("no_confident_read", None, "home"), "4": ("accepted", "13", "away"),
        "5": ("off_roster", "77", "away"), "6": ("accepted", "13", "away"), "7": ("agreed_unchecked", "15", None), "8": ("no_confident_read", None, None)}
    assert votes["1"]["n_confident"] == 20 and reads["tracklets"]["3"]["reads"][0]["text"] == "" and reads["tracklets"]["1"]["reads"][0]["source"] == "pose"
    assert a["all_tracklets"]["status_counts"] == EXPECT_HOME_LIGHT and a["all_tracklets"]["pairs_of_one_team_with_the_same_accepted_number_at_once"] == 1   # tracks 4 and 6
    swap = a["kit_swap_check"]; assert (swap["confident_reads"], swap["off_roster_as_given"]["k"], swap["off_roster_if_swapped"]["k"]) == (100, 40, 80)
    # the other kit entry, from the saved reads alone (no video, no model): what a wrong kit entry costs is one command on any machine
    monkeypatch.setattr(sys, "argv", ["jersey_read.py", "--reads", str(priv / "reads_drawn.json"), "--game", "G30", "--out", str(priv), "--teams", str(teams),
                                      "--team-features", str(feats), "--roster", str(roster), "--kit-light", "away", "--agg", str(agg)]); jr.main(); capsys.readouterr()
    b = json.loads(agg.read_text()); assert b["all_tracklets"]["status_counts"] == EXPECT_AWAY_LIGHT and b["kit_swap_check"]["reading"].startswith("fewer off the roster if swapped")
    assert b["settings_sha256"] == a["settings_sha256"]
    # an unusable roster stops before the model is loaded and before the segment is opened
    monkeypatch.setattr(sys, "argv", base + ["--kit-light", "guests"])
    with pytest.raises(ValueError, match="not one of the two"):
        jr.main()


class _NotebookWorld:
    """What Colab gives the notebook, for a run on this machine: `subprocess` answers git, pip, nvidia-smi and the package
    check itself (a "clone" of the repo is a copy of the working tree's vision code, a clone of the recogniser is the
    stand-in) and runs everything else for real, so the repo's tools are called through their real command lines."""

    def __init__(self, root: pathlib.Path):
        self.root, self.calls, self.head = root, [], {}
        for name in ("PIPE", "DEVNULL", "STDOUT"):
            setattr(self, name, getattr(subprocess, name))

    def run(self, cmd, **kw):
        self.calls.append(list(cmd)); R = lambda out="", code=0: types.SimpleNamespace(returncode=code, stdout=out, stderr="")
        if cmd[0] == "nvidia-smi":
            return R("Tesla T4, 15360 MiB\n")
        if cmd[0] == "git" and "clone" in cmd:
            dest = pathlib.Path(cmd[-1])
            if "parseq" in cmd[-2]:
                stub_recogniser(dest)
            else:
                (dest / "src" / "msu_alpha" / "vision").mkdir(parents=True); (dest / "tools" / "vision").mkdir(parents=True)
                shutil.copy(ROOT / "src" / "msu_alpha" / "__init__.py", dest / "src" / "msu_alpha")
                for f in (ROOT / "src" / "msu_alpha" / "vision").glob("*.py"):
                    shutil.copy(f, dest / "src" / "msu_alpha" / "vision")
                for f in ("jersey_read.py", "team_assign.py", "requirements.txt"):
                    shutil.copy(ROOT / "tools" / "vision" / f, dest / "tools" / "vision")
            return R()
        if cmd[0] == "git" and "checkout" in cmd:
            self.head[cmd[2]] = cmd[-1]; return R()
        if cmd[0] == "git" and "rev-parse" in cmd:
            return R(self.head[cmd[2]] + "\n")
        if cmd[1:4] == ["-m", "pip", "install"]:
            return R()
        if cmd[1] == "-c" and "pytorch_lightning" in cmd[2]:
            return R(json.dumps({"torch": "x", "torchvision": "x", "timm": "x", "pytorch_lightning": "x", "numpy": "x", "opencv": "x", "cuda": True, "gpu": "Tesla T4"}) + "\n")
        return subprocess.run(cmd, **kw)

    def tools_run(self) -> list:
        return [c[1].rsplit("/", 1)[-1] + (" --reads" if "--reads" in c else "") for c in self.calls if len(c) > 2 and c[1].startswith("tools/vision/") and c[2] not in ("--help", "--selfcheck")]


def test_the_notebook_runs_end_to_end_on_drawn_clips_with_the_real_command_lines(tmp_path, monkeypatch):
    """Every code cell of the notebook, in order, against the current tools/vision/jersey_read.py and team_assign.py run as
    subprocesses; only Colab itself (Drive, GPU query, git, pip) and the recogniser are stand-ins. Checks the stops for a
    placeholder commit, a missing or unusable roster and an unknown kit, then the results, the folders and the resume rule."""
    pytest.importorskip("torch")
    nb = json.loads(NB.read_text()); code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    root = tmp_path / "drive"; world = _NotebookWorld(root); ns = {}
    exec(code[0], ns)
    ns.update(subprocess=world, DRIVE_ROOT=str(root), SEG_DIR=str(root / "segs"), PRIV_DIR=str(root / "cache"), ROSTER_DIR=str(root / "rosters"), OUT_DIR=str(root / "out"),
              TMP_DIR=str(tmp_path / "tmp"), REPO_DIR=str(tmp_path / "repo"), PARSEQ_DIR=str(tmp_path / "recogniser"), DEVICE="cpu")
    for clip, seg in ns["SEGMENTS"].items():
        drawn_clip(root, clip, seg, ns["TRACK_SETS"], ns["DET_NAME"], ns["POSE_ON"], ns["POSE_NAME"])
    colab = types.ModuleType("google.colab"); flushed = []
    colab.drive = types.SimpleNamespace(mount=lambda path: None, flush_and_unmount=lambda: flushed.append(1))
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    if "google" not in sys.modules:
        monkeypatch.setitem(sys.modules, "google", types.ModuleType("google"))

    def stops(cell: int, *words):
        with pytest.raises(RuntimeError) as e:
            exec(code[cell], ns)
        assert str(e.value).startswith("STOP:") and all(w in str(e.value) for w in words), str(e.value)

    assert ns["REPO_REF"] == ns["REPO_REF_PLACEHOLDER"] or ns["pin_problem"](ns["REPO_REF"]) == ""   # the placeholder until the push, then a full hash
    ns["REPO_REF"] = ns["REPO_REF_PLACEHOLDER"]                          # whatever is committed (placeholder or a pinned hash), the placeholder must stop the run
    stops(1, "placeholder"); assert world.calls == []                    # the placeholder stops before the GPU query and before Drive
    ns["REPO_REF"] = "c" * 40
    exec(code[1], ns); exec(code[2], ns)
    stops(3, "roster_G30.json", "is missing in")                         # no roster folder at all
    (root / "rosters").mkdir(); (root / "rosters" / "roster_G30.json").write_text(json.dumps(ROSTER_DRAWN))
    stops(3, "roster_G31.json", "is missing in")
    (root / "rosters" / "roster_G31.json").write_text(json.dumps({"home": [15, 3]}))
    stops(3, "kit_light.json")                                           # G30 has a roster but nobody said which team wears the lighter kit
    (root / "rosters" / "kit_light.json").write_text('{"G30": {"light": "home"')
    stops(3, "kit_light.json", "not readable JSON")                      # a half-written kit file
    (root / "rosters" / "kit_light.json").write_text(json.dumps({"G30": {"light": "home", "seen_on_video": False}, "G31": {"light": "south", "seen_on_video": True}}))
    stops(3, "roster_G31.json", "exactly two teams")
    (root / "rosters" / "roster_G31.json").write_text('{"north": [15, 3], "south": [13')
    stops(3, "roster_G31.json", "cannot be used")                        # a half-written roster
    (root / "rosters" / "roster_G31.json").write_text(json.dumps(ROSTER_DRAWN))
    stops(3, "for G31", "'south'", "not a team of the roster")           # the kit file names a team the G31 roster does not have
    (root / "rosters" / "roster_G31.json").write_text(json.dumps(ROSTER_DRAWN_2))   # the second game has other teams, as the real games do
    assert not (root / "out").exists() and not ns["SEGMENTS_OK"] and world.tools_run() == []
    first_run = [root / "cache" / "jersey_reads_G30_first_run.json", root / "vision_colab_out_jersey" / "jerseyagg_G30_first_run.json"]   # what the first run left on Drive
    first_run[1].parent.mkdir()
    for f in first_run:
        f.write_text('{"first": "run"}')
    for bad_key, bad in (("CROPS", "tiles"), ("PRIV_PREFIX", "jersey_"), ("OUT_DIR", str(root / "vision_colab_out_jersey"))):   # the first run's folder or prefix, or an unknown setting, stops the run
        keep = ns[bad_key]; ns[bad_key] = bad; stops(3, "refuses"); ns[bad_key] = keep
    exec(code[3], ns); assert ns["KITS"] == {"G30": "home", "G31": "south"} and ns["KIT_SEEN"] == {"G30": False, "G31": True}
    for cell in (4, 5, 6, 7):
        exec(code[cell], ns)
    assert ns["COMMIT"] == "c" * 40 and ns["RECOGNISER"]["classes"] == 37 and ns["TOOLS_OK"]
    world.calls.clear(); exec(code[8], ns)
    assert world.tools_run() == ["team_assign.py", "jersey_read.py"] * 4 and len(ns["RAN"]) == 4 and not ns["SKIPPED"]
    out = root / "out"; tags = [c + "_" + ns["DET_NAME"] + "_" + r for c in ns["SEGMENTS"] for r in ns["TRACK_SETS"]]
    for tag in tags:
        a = json.loads((out / f"jerseyagg_{tag}.json").read_text()); light_home = tag.startswith("G30")
        assert a["all_tracklets"]["status_counts"] == (EXPECT_HOME_LIGHT if light_home else EXPECT_AWAY_LIGHT), tag
        assert a["teams_and_roster"]["roster_check"] == "on" and a["teams_and_roster"]["of_those_with_a_confident_margin"] == 6 and a["roster_supplied"] is True
        assert a["teams_and_roster"]["roster_sizes"] == ([2, 2] if light_home else [2, 3]) and a["kit_swap_check"]["numbers_on_both_rosters"] == 0
        assert a["kit_light_seen_on_video_when_run"] is (not light_home) and a["args"]["kit_light"] == ("home" if light_home else "south")
        assert a["kit_swap_check"]["reading"].startswith("fewer off the roster as given" if light_home else "fewer off the roster if swapped")
        assert a["role_of_this_clip"] == ("fitting" if light_home else "confirmation") and a["repo_commit"] == "c" * 40 and a["crops_and_frames"]["frames_read"] == 20
        assert not any(k in a for k in ("tracklets", "votes", "reads"))
        assert a["crops"] == "bands" and a["args"]["crops"] == "bands" and a["settings_sha256"] == jr.sha_obj(jr.settings(3, crops="bands")) != jr.sha_obj(jr.settings(3))
        assert a["crops_and_frames"]["crops"] == 160 and a["crops_and_frames"]["band_crops"] == 480 and a["crops_detail"]["looks"]["crop_reads"] == 640 and a["crops_detail"]["looks"]["looks"] == 160
        for name in ("jersey2_reads_", "jersey2_votes_", "jersey2_teams_", "jersey2_teamfeat_"):
            assert (root / "cache" / f"{name}{tag}.json").stat().st_size > 0
        assert json.loads((root / "cache" / f"jersey2_reads_{tag}.json").read_text())["crops"] == "bands"
    assert all(f.read_text() == '{"first": "run"}' for f in first_run) and len(list((root / "vision_colab_out_jersey").iterdir())) == 1   # the first run's files stay as they are
    assert sorted(f.name for f in out.iterdir()) == sorted([f"jerseyagg_{t}.json" for t in tags] + [f"done_jersey_{t}.json" for t in tags])
    assert len({json.loads((out / f"jerseyagg_{t}.json").read_text())["settings_sha256"] for t in tags}) == 1      # the confirmation clip was read with the fitting clip's settings
    assert not (tmp_path / "tmp").exists() or not any((tmp_path / "tmp").iterdir())
    media = [f for f in root.rglob("*") if f.suffix.lower() in (".png", ".jpg", ".jpeg", ".mp4", ".avi") and f.parent.name != "segs"]; assert media == []
    # resume: nothing runs again; the kit being confirmed on video changes no result and runs nothing; another kit entry runs that clip only
    world.calls.clear(); exec(code[8], ns); assert world.tools_run() == [] and len(ns["SKIPPED"]) == 4
    (root / "rosters" / "kit_light.json").write_text(json.dumps({"G30": {"light": "home", "seen_on_video": True}, "G31": {"light": "north", "seen_on_video": True}}))
    exec(code[3], ns); world.calls.clear(); exec(code[8], ns)
    assert world.tools_run() == ["team_assign.py", "jersey_read.py"] * 2 and sorted(ns["RAN"]) == sorted("jersey_" + t for t in tags if t.startswith("G31"))
    assert json.loads((out / f"jerseyagg_{tags[2]}.json").read_text())["all_tracklets"]["status_counts"] == EXPECT_HOME_LIGHT
    exec(code[9].replace('for f in ["summary.json"]', "for f in []"), ns)
    s = json.loads((out / "summary.json").read_text())
    assert s["rosters_supplied"] == ["G30", "G31"] and s["kit_light_seen_on_video_now"] == {"G30": True, "G31": True} and set(s["jersey"]) == set(tags) and s["errors"] == []
    assert s["crops"] == "bands" and s["jersey"][tags[0]]["crops"] == "bands" and set(s["jersey"][tags[0]]["crops_detail"]["by_crop"]) == {"torso", "band0", "band1", "band2"}
    assert all(f.read_text() == '{"first": "run"}' for f in first_run)                                                  # also after the resume, the sweep and the summary
    assert s["jersey"][tags[0]]["kit_light_seen_on_video_when_run"] is False and s["jersey"][tags[0]]["roster_check"] == "on" and s["jersey"][tags[0]]["kit_swap_check"]["confident_reads"] == 100
    exec(code[10], ns); assert flushed == [1] and not (tmp_path / "recogniser").exists()


# ---------------------------------------------------------------- second review: tests that try to break the kit hint, the aggregate and the roster guards

def test_the_kit_hint_against_a_second_count_and_against_the_aggregate_on_random_reads():
    """kit_swap_check counted again from its definition on random tracklets (numbers on one roster, both, neither; reads
    that are not numbers, weak, covered, one digit without a pose; tracklets without a team), then with the teams turned
    round (the two counts must change places), then against jersey.aggregate, which counts the confident reads off the
    roster by another path through vote()."""
    rng = np.random.default_rng(7)
    roster = {"east": frozenset({"0", "00", "1", "2", "3", "10", "15", "20", "35", "55", "99"}), "west": frozenset({"1", "2", "4", "5", "10", "11", "23", "33"})}
    pool = ["0", "00", "1", "2", "3", "4", "5", "7", "10", "11", "15", "20", "23", "33", "35", "55", "77", "99", "x", "123", "", "07"]
    seen_readings = set()
    for trial in range(60):
        reads, team_of = {}, {}
        for t in range(1, 26):
            reads[t] = [rd(pool[int(rng.integers(len(pool)))], frame=3 * i, conf=float(rng.choice([0.97, 0.9, 0.6])), side_on=[False, True, None][int(rng.integers(3))],
                           edge=[False, True, None][int(rng.integers(3))], occluded=float(rng.choice([0.0, 0.25, 0.5]))) for i in range(int(rng.integers(0, 10)))]
            team = ["east", "west", None][int(rng.integers(3))] if trial % 4 else "east"        # every fourth trial: everybody in one team
            if team:
                team_of[t] = team
        got = jr.kit_swap_check(reads, team_of, roster)
        n = off = swapped = with_read = 0
        for t, L in reads.items():
            if t not in team_of:
                continue
            mine, theirs = roster[team_of[t]], roster["west" if team_of[t] == "east" else "east"]; numbers = [jersey.parse_number(r.text) for r in L if jersey.is_confident(r)[0]]
            assert None not in numbers
            n += len(numbers); with_read += bool(numbers); off += sum(m not in mine for m in numbers); swapped += sum(m not in theirs for m in numbers)
        assert (got["confident_reads"], got["tracklets_with_a_team_and_a_confident_read"], got["off_roster_as_given"]["k"], got["off_roster_if_swapped"]["k"]) == (n, with_read, off, swapped)
        assert got["numbers_on_both_rosters"] == 3 and got["off_roster_as_given"]["share"] == (round(off / n, 4) if n else None)
        assert got["off_roster_as_given"]["interval_95_wilson_reads_as_independent"] == jersey.wilson(off, n)
        assert got["reading"].startswith("no confident read" if not n else "fewer off the roster as given" if off < swapped else "fewer off the roster if swapped" if off > swapped else "the same either way")
        seen_readings.add(got["reading"][:12])
        turned = jr.kit_swap_check(reads, {t: "west" if v == "east" else "east" for t, v in team_of.items()}, roster)
        assert (turned["confident_reads"], turned["off_roster_as_given"]["k"], turned["off_roster_if_swapped"]["k"]) == (n, swapped, off)
        frames = {t: 40 for t in reads}; votes = jr.decide(reads, {t: {"n_frames": 40, "first": 0, "last": 39} for t in reads}, team_of, roster)
        a = jersey.aggregate(votes, frames, {t: (0, 39) for t in reads}, team_of)["off_roster"]
        assert (a["confident_reads_checked"], a["confident_reads_off_roster"]) == (n, off)
        assert jr.kit_swap_check({t: L for t, L in reads.items() if t not in team_of}, team_of, roster)["confident_reads"] == 0   # reads without a team never count
    assert len(seen_readings) >= 2                                              # the trials did reach more than one verdict


def test_a_revote_of_real_size_stays_an_aggregate_and_its_settings_hash_ignores_roster_and_kit(tmp_path, monkeypatch, capsys):
    """300 tracklets and rosters of 15 and 14 numbers through the --reads command line, three times: the lighter kit on one
    team, on the other, and with another game's roster (other names and sizes). The aggregate must pass the notebook's own
    filter with nothing dropped, the settings hash must be the same all three times (the notebook lets the confirmation
    clip through only on an equal hash, and the two games have different rosters), and turning the kit entry round must
    change the two counts of the kit hint into each other. Then the roster guards: a roster file named after another
    game, one under a folder named after a holdout game, and a team listed with a number twice."""
    rng = np.random.default_rng(11); ids = list(range(1, 301))
    east, west = sorted(int(v) for v in rng.choice(100, 15, replace=False)), sorted(int(v) for v in rng.choice(100, 14, replace=False))
    reads = {t: [rd(str(10 + (7 * t) % 90) if t % 7 or rng.random() < 0.8 else str(int(rng.integers(0, 100))), frame=3 * i) for i in range(int(rng.integers(0, 40)))] for t in ids}   # six of seven tracklets read one number throughout
    tracklets = {t: {"n_frames": 120, "first": 0, "last": 119} for t in ids}; priv = tmp_path / "private"
    jr.write_out(str(priv), "", "G30", "big", 3, tracklets, {t: L for t, L in reads.items() if L}, {"frames_read": 40}, {}, {"roster_check": "off"}, None, {"name": "none"}, "fitting")
    group = {t: ("team_a", "team_b", "other")[t % 3] for t in ids}
    teams = tmp_path / "teams_v2.json"; teams.write_text(json.dumps({str(t): {"team": g, "margin": 0.2 if t % 10 == 0 else 0.8} for t, g in group.items()}))
    feats = tmp_path / "team_features.json"; feats.write_text(json.dumps({"ids": ids, "features": [[{"team_a": 200.0, "team_b": 60.0, "other": 120.0}[group[t]], 128, 128, 5] for t in ids], "samples": [120] * 300}))
    one = tmp_path / "roster_G30.json"; one.write_text(json.dumps({"east": east, "west": west}))
    (tmp_path / "second").mkdir(); two = tmp_path / "second" / "roster.json"; two.write_text(json.dumps({"north": west[:13], "south": east[:9] + ["00"]}))
    agg = tmp_path / "agg.json"; base = ["jersey_read.py", "--reads", str(priv / "reads_big.json"), "--game", "G30", "--out", str(priv), "--teams", str(teams), "--team-features", str(feats), "--agg", str(agg)]
    nb = json.loads(NB.read_text()); code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]; ns = {}
    exec(code[0], ns); ns.update(SEGMENTS_OK=True, TOOLS_OK=True); exec(code[7], ns); capsys.readouterr()
    got = {}
    for name, roster, kit in (("east", one, "east"), ("west", one, "west"), ("second", two, "north")):
        monkeypatch.setattr(sys, "argv", base + ["--roster", str(roster), "--kit-light", kit]); jr.main(); capsys.readouterr()
        got[name] = json.loads(agg.read_text()); clean, dropped = ns["aggregate_only"](got[name])
        assert dropped == [] and clean == got[name], (name, dropped)                    # nothing in it is a table by the notebook's rule
        assert got[name]["teams_and_roster"]["roster_check"] == "on" and got[name]["teams_and_roster"]["of_those_with_a_confident_margin"] == 180
        assert not any(k in got[name] for k in ("tracklets", "votes", "reads")) and got[name]["all_tracklets"]["tracklets"] == 300
    assert got["east"]["settings_sha256"] == got["west"]["settings_sha256"] == got["second"]["settings_sha256"] == jr.sha_obj(jr.settings(3))
    assert got["east"]["teams_and_roster"]["roster_sizes"] == [14, 15] and got["second"]["teams_and_roster"]["roster_sizes"] == [10, 13]
    e, w = got["east"]["kit_swap_check"], got["west"]["kit_swap_check"]
    assert e["confident_reads"] == w["confident_reads"] > 1000 and e["off_roster_as_given"] == w["off_roster_if_swapped"] and e["off_roster_if_swapped"] == w["off_roster_as_given"]
    assert e["numbers_on_both_rosters"] == len(set(east) & set(west)) and 0 < e["off_roster_as_given"]["k"] < e["confident_reads"]
    assert got["east"]["all_tracklets"]["off_roster"]["confident_reads_off_roster"] == e["off_roster_as_given"]["k"]
    assert got["east"]["all_tracklets"]["status_counts"] != got["second"]["all_tracklets"]["status_counts"] and got["east"]["all_tracklets"]["status_counts"]["accepted"] > 5   # the roster does decide something here
    votes = json.loads((priv / "votes_big.json").read_text())
    assert {v["team"] for v in votes.values()} == {"north", "south", None} and all(v["number"] is None or v["number"] in {str(n) for n in (west[:13] if v["team"] == "north" else east[:9] + ["00"])} for v in votes.values())
    # the guards
    other_game = tmp_path / "roster_G31.json"; other_game.write_text(one.read_text())
    monkeypatch.setattr(sys, "argv", base + ["--roster", str(other_game), "--kit-light", "east"])
    with pytest.raises(SystemExit):                                                                                        # a roster file named after another game than --game
        jr.main()
    (tmp_path / "G27").mkdir(); held = tmp_path / "G27" / "roster.json"; held.write_text(one.read_text())
    monkeypatch.setattr(sys, "argv", base + ["--roster", str(held), "--kit-light", "east"])
    with pytest.raises(jersey.GameRefused):
        jr.main()
    twice = tmp_path / "second" / "twice.json"; twice.write_text(json.dumps({"east": [1, 2, "2"], "west": [3]}))
    monkeypatch.setattr(sys, "argv", base + ["--roster", str(twice), "--kit-light", "east"])
    with pytest.raises(ValueError, match="more than once"):
        jr.main()
    capsys.readouterr(); agg_after = json.loads(agg.read_text()); assert agg_after == got["second"]                         # a refused run wrote nothing over the last aggregate


# ---------------------------------------------------------------- the named crop setting: "torso" as before, "bands" new (record 03, second step)

FIRST_RUN_SETTINGS_SHA = {3: "9c7ec25c929fe64627af6a14a2995fc4ff21f067a4aed18b40bcb44186aa0f1a", 6: "f97d7cc80c489e3af0d51e68c83ccd33a316c00eec403548335aafada43d1614"}
RES_NB = ROOT / "tools" / "vision" / "colab" / "vision_resolution_colab.ipynb"


def rc(text, frame, crop="torso", conf=0.97, h=40, w=30, side_on=False, edge=False, occluded=0.0):
    return Read(frame, text, conf, h, w, side_on, edge, occluded, "pose", crop)


def test_torso_is_the_first_runs_setting_hash_and_all():
    """The settings hash of the reader before the crop setting existed (taken from that code, every third and every sixth
    frame) is still the hash of "torso": a first-run aggregate and a torso aggregate of today are comparable by hash.
    "bands" has another hash, which follows the band geometry; the torso hash does not."""
    assert jersey.CROP_SETTINGS == ("torso", "bands")
    for every, sha in FIRST_RUN_SETTINGS_SHA.items():
        assert jr.sha_obj(jr.settings(every)) == sha == jr.sha_obj(jr.settings(every, crops="torso"))
    t, b = jr.settings(3), jr.settings(3, crops="bands")
    assert set(t) == {"crop", "vote", "every", "team_margin", "pose_iou", "aspect"} and set(b) == set(t) | {"crops", "bands", "looks", "one_digit_centre_max"}
    assert b["one_digit_centre_max"] == jersey.CENTRE_MAX == 0.10
    assert b["crops"] == "bands" and b["bands"] == {"BAND_HEIGHT": 0.5, "BAND_TOPS": [0.0, 0.15, 0.3], "BAND_MAX_ASPECT": 4.0} and {k: b[k] for k in t} == t
    assert jr.sha_obj(b) != jr.sha_obj(t)


def test_the_band_geometry_is_in_the_bands_hash_only(monkeypatch):
    before = {c: jr.sha_obj(jr.settings(3, crops=c)) for c in jersey.CROP_SETTINGS}
    monkeypatch.setattr(jersey, "BAND_HEIGHT", 0.45)
    assert jr.sha_obj(jr.settings(3)) == before["torso"] and jr.sha_obj(jr.settings(3, crops="bands")) != before["bands"]
    for bad in ("tiles", "", None, "Bands"):
        with pytest.raises(ValueError, match="the settings are torso, bands"):
            jr.settings(3, crops=bad)
        with pytest.raises(ValueError):
            jersey.vote_tracklet([], None, VoteParams(), bad)


def test_band_crops_known_answers():
    # a torso crop 40 wide and 34 tall (the first run's median height): bands of 17 rows starting 0, 5 and 10 rows below its top
    assert jersey.band_crops((100, 200, 140, 234)) == [{"name": "band0", "rect": (100, 200, 140, 217)}, {"name": "band1", "rect": (100, 205, 140, 222)},
                                                       {"name": "band2", "rect": (100, 210, 140, 227)}]
    # at 1080p sizes: 51 rows -> 26-row bands (round half to even: 25.5 -> 26) at 0, 8 and 15
    assert [b["rect"] for b in jersey.band_crops((0, 0, 60, 51))] == [(0, 0, 60, 26), (0, 8, 60, 34), (0, 15, 60, 41)]
    # a crop much wider than tall: the band keeps the middle 4 x its height, so its HEIGHT still fills a 32 x 128 input
    assert [b["rect"] for b in jersey.band_crops((0, 0, 200, 40))] == [(60, 0, 140, 20), (60, 6, 140, 26), (60, 12, 140, 32)]
    assert [b["rect"] for b in jersey.band_crops((112, 140, 168, 215))] == [(112, 140, 168, 178), (112, 151, 168, 189), (112, 162, 168, 200)]


def test_input_scale_known_answers():
    assert jersey.input_scale(32, 128) == 1.0 and jersey.input_scale(64, 64) == 0.5 and jersey.input_scale(16, 20) == 2.0
    assert jersey.input_scale(34, 31) == pytest.approx(32 / 34) and jersey.input_scale(17, 31) == pytest.approx(32 / 17)      # the torso crop against its band at 720p
    assert jersey.input_scale(51, 47) == pytest.approx(32 / 51) and jersey.input_scale(26, 47) == pytest.approx(32 / 26)      # at 1080p: the torso crop is shrunk, the band enlarged
    assert jersey.input_scale(10, 100) == pytest.approx(1.28)                                                                 # wider than 4:1: the width decides
    for rect in ((0, 0, 31, 34), (0, 0, 47, 51), (0, 0, 300, 30), (0, 0, 16, 24)):                                             # a band's height always decides, and it is twice the torso's scale
        for b in jersey.band_crops(rect):
            x0, y0, x1, y1 = b["rect"]; assert jersey.input_scale(y1 - y0, x1 - x0) == pytest.approx(32 / (y1 - y0))
    # what prepare() really does to a crop: a 10 px tall block comes out 32 / crop height times taller
    for crop_h, want in ((34, 9), (17, 19)):
        crop = np.full((crop_h, 31, 3), 45, np.uint8); crop[4:14, 10:20] = 240
        rows = np.flatnonzero((jr.prepare(crop, (32, 128)).mean(2) > 142).sum(1) >= 2); assert abs((rows[-1] - rows[0] + 1) - want) <= 1 and rows[-1] - rows[0] + 1 == pytest.approx(10 * 32 / crop_h, abs=1)


def test_no_band_row_is_above_the_torso_crop_so_the_head_stays_out():
    """Random boxes with and without poses, heads upright, tilted and hanging into the torso rows: every band lies inside
    its torso crop, so the 18 percent line and the head keypoint line hold for the bands as they do for the crop."""
    rng = np.random.default_rng(3); n_ok = n_pose = 0
    for _ in range(600):
        x1, y1 = rng.uniform(0, 900), rng.uniform(0, 400); w, h = rng.uniform(40, 220), rng.uniform(90, 320); box = (x1, y1, x1 + w, y1 + h)
        kp = conf = None
        if rng.random() < 0.7:
            kp = np.zeros((17, 2)); conf = np.full(17, 0.9); cx = x1 + w / 2; sh, hip = y1 + rng.uniform(0.1, 0.35) * h, y1 + rng.uniform(0.4, 0.7) * h
            kp[list(jersey.HEAD_KPS)] = [cx + rng.uniform(-0.2, 0.2) * w, y1 + rng.uniform(0.0, 0.4) * h]
            kp[[jersey.L_SH, jersey.R_SH]] = [[cx + 0.3 * w, sh + rng.uniform(-5, 5)], [cx - 0.3 * w, sh]]; kp[[jersey.L_HIP, jersey.R_HIP]] = [[cx + 0.2 * w, hip], [cx - 0.2 * w, hip]]
            conf[list(jersey.HEAD_KPS)] = rng.choice([0.9, 0.2], 5)
        crop = jersey.torso_crop(box, (1280, 720), kp, conf)
        if not crop["ok"]:
            continue
        n_ok += 1; n_pose += crop["source"] == "pose"; x0, y0, xe, ye = crop["rect"]; H = ye - y0; bands = jersey.band_crops(crop["rect"])
        assert [b["name"] for b in bands] == ["band0", "band1", "band2"] and bands[0]["rect"][1] == y0
        floor = y1 + jersey.HEAD_FRAC * h
        if kp is not None:
            heads = [kp[i, 1] for i in jersey.HEAD_KPS if conf[i] >= jersey.KP_CONF]; floor = max([floor] + [max(heads) + jersey.HEAD_PAD * h] if heads else [floor])
        for b in bands:
            bx0, by0, bx1, by1 = b["rect"]
            assert y0 <= by0 < by1 <= ye and x0 <= bx0 < bx1 <= xe and by0 >= floor                          # inside the torso crop, under both head lines
            assert by1 - by0 == round(jersey.BAND_HEIGHT * H) and (bx1 - bx0 == xe - x0 or bx1 - bx0 == int(4 * (by1 - by0)))
            assert by1 - by0 >= jersey.MIN_CROP_H * jersey.BAND_HEIGHT and bx1 - bx0 >= jersey.MIN_CROP_W     # a band of a readable torso crop is itself readable
    assert n_ok > 300 and n_pose > 150


def test_a_band_read_needs_half_the_torso_height_and_is_gated_like_any_read():
    assert jersey.is_confident(rc("23", 0, "band1", h=12, w=16)) == (True, "") and jersey.is_confident(rc("23", 0, "band1", h=11, w=30)) == (False, "small_crop")
    assert jersey.is_confident(rc("23", 0, "torso", h=12, w=30)) == (False, "small_crop") and jersey.is_confident(rc("23", 0, "torso", h=24, w=16)) == (True, "")   # the torso line is where it was
    assert jersey.is_confident(rc("23", 0, "band0", h=17, w=15)) == (False, "small_crop")
    for kw, why in (({"conf": 0.8}, "low_conf"), ({"occluded": 0.3}, "occluded"), ({"text": "x"}, "not_a_number")):
        assert jersey.is_confident(rc(**{"text": "23", "frame": 0, "crop": "band2", "h": 17, **kw})) == (False, why)
    for kw, why in (({"edge": True}, "edge"), ({"edge": None}, "no_marks"), ({"side_on": True}, "not_square_on"), ({"side_on": None}, "not_square_on")):
        assert jersey.is_confident(rc("7", 0, "band0", h=17, **kw)) == (False, why)                      # a one-digit band read passes the same three extra tests
    r = rc("23", 5, "band1"); assert jersey.read_from_json(jersey.read_to_json(r)) == r and jersey.read_to_json(r)["crop"] == "band1"
    old = jersey.read_to_json(rd("23")); del old["crop"]; assert jersey.read_from_json(old).crop == "torso"   # reads saved before the setting existed are torso reads


def test_frame_looks_known_answers():
    # one crop per frame: the looks are the reads
    plain = [rc("23", 0), rc("23", 12), rc("x", 24, conf=0.4)]
    looks, st = jersey.frame_looks(plain); assert looks == plain and st == {"frames": 3, "crop_reads": 3, "looks": 3, "frames_with_a_confident_look": 2, "frames_whose_crops_disagree": 0, "looks_from": {"torso": 3}}
    # four crops of one frame: one look, the best confident read
    f0 = [rc("", 0, "torso", conf=0.3), rc("23", 0, "band0", conf=0.93), rc("23", 0, "band1", conf=0.99), rc("23", 0, "band2", conf=0.6)]
    looks, st = jersey.frame_looks(f0); assert looks == [f0[2]] and st["looks"] == 1 and st["crop_reads"] == 4 and st["looks_from"] == {"band1": 1}
    # a higher confidence that the gate refuses (one digit, marks at the edge) does not beat a confident read
    f1 = [rc("2", 3, "torso", conf=0.99, edge=True), rc("23", 3, "band0", conf=0.91)]
    assert jersey.frame_looks(f1)[0] == [f1[1]]
    # no confident read in the frame: its best read, which says why the frame gave nothing
    f2 = [rc("23", 6, "torso", conf=0.5), rc("23", 6, "band0", conf=0.8), rc("", 6, "band1", conf=0.85)]
    looks, st = jersey.frame_looks(f2); assert looks == [f2[2]] and st["frames_with_a_confident_look"] == 0
    # the crops of a frame read two numbers confidently: one look per number, the best of each, and the frame is counted as a disagreement
    f3 = [rc("23", 9, "band0", conf=0.95), rc("28", 9, "band2", conf=0.97), rc("23", 9, "band1", conf=0.99), rc("28", 9, "torso", conf=0.91)]
    looks, st = jersey.frame_looks(f3); assert looks == [f3[2], f3[1]] and st["frames_whose_crops_disagree"] == 1 and st["looks"] == 2
    # all together, in any order: the same looks; equal confidence goes to the crop name
    every = f0 + f1 + f2 + f3; want = [f0[2], f1[1], f2[2], f3[2], f3[1]]; rng = np.random.default_rng(1)
    for _ in range(20):
        looks, st = jersey.frame_looks([every[i] for i in rng.permutation(len(every))]); assert looks == want and st["frames"] == 4 and st["crop_reads"] == 13
    tie = [rc("23", 0, "torso"), rc("23", 0, "band2"), rc("23", 0, "band0")]; assert jersey.frame_looks(tie)[0] == [tie[2]] and jersey.frame_looks(tie[::-1])[0] == [tie[2]]
    assert jersey.frame_looks([]) == ([], {"frames": 0, "crop_reads": 0, "looks": 0, "frames_with_a_confident_look": 0, "frames_whose_crops_disagree": 0, "looks_from": {}})


def test_several_crops_of_one_frame_never_count_as_two_agreeing_looks():
    roster = frozenset({"23", "7"}); zero_gap = VoteParams(min_gap_frames=0)
    one_frame = [rc("23", 0, c, conf=0.99) for c in ("torso", "band0", "band1", "band2")]
    assert vote(one_frame, roster, zero_gap)["status"] == "accepted"                      # what counting crops as reads would do once the frame gap is 0
    v = jersey.vote_looks(one_frame, roster, zero_gap); assert v["status"] == "single_read" and v["number"] is None and v["n_confident"] == 1 and v["looks"]["crop_reads"] == 4
    assert jersey.vote_looks(one_frame, roster)["status"] == "single_read"
    # 4 crops on each of 40 frames inside the gap: still too close; two frames far enough apart: accepted, two looks
    near = [rc("23", f, c, conf=0.99) for f in (0, 3, 6, 9) for c in ("torso", "band0", "band1", "band2")]
    assert jersey.vote_looks(near, roster)["status"] == "reads_too_close" and jersey.vote_looks(near, roster)["n_confident"] == 4
    far = [rc("23", f, c, conf=0.99) for f in (0, 12) for c in ("band0", "band1")]; v = jersey.vote_looks(far, roster)
    assert v["status"] == "accepted" and v["number"] == "23" and v["n_confident"] == 2 and v["n_reads"] == 2 and v["confident_counts"] == {"23": 2}
    # a second frame whose only confident read is another number: disagreement, as before
    assert jersey.vote_looks(far + [rc("28", 24, "band1", conf=0.95)], roster)["status"] == "disagreement"
    # one frame whose crops disagree confidently blocks the tracklet, and neither number gets two looks from it
    clash = far + [rc("23", 24, "band0", conf=0.95), rc("28", 24, "band2", conf=0.96)]; v = jersey.vote_looks(clash, roster)
    assert v["status"] == "disagreement" and v["confident_counts"] == {"23": 3, "28": 1} and v["looks"]["frames_whose_crops_disagree"] == 1
    only = jersey.vote_looks([rc("23", 0, "band0"), rc("28", 0, "band2")], roster, zero_gap); assert only["status"] == "disagreement" and only["confident_counts"] == {"23": 1, "28": 1}
    # the setting picks the rule
    assert jersey.vote_tracklet(one_frame, roster, zero_gap, "torso") == vote(one_frame, roster, zero_gap)
    assert jersey.vote_tracklet(one_frame, roster, zero_gap, "bands") == jersey.vote_looks(one_frame, roster, zero_gap)


def test_a_weaker_two_digit_read_of_any_crop_vetoes_the_digit_in_the_pooled_vote_too():
    roster = frozenset({"2", "23"})
    ones = [rc("2", f, "band0", conf=0.99) for f in (0, 12, 24)]
    assert jersey.vote_looks(ones, roster)["status"] == "accepted" and jersey.vote_looks(ones, roster)["number"] == "2"     # a real one-digit number, square-on, away from the edges
    # the torso crop of one of those frames saw two digits at 0.6: it is not that frame's look (the band read is better), and it still vetoes
    seen = ones + [rc("23", 12, "torso", conf=0.6)]
    looks, _ = jersey.frame_looks(seen); assert all(r.text == "2" for r in looks) and len(looks) == 3
    assert jersey.vote_looks(seen, roster)["status"] == "may_be_partial" and jersey.vote_looks(seen, roster)["number"] is None
    assert vote(looks, roster)["status"] == "accepted" and vote(looks, roster, also=seen)["status"] == "may_be_partial"     # the veto needs every read, not only the looks
    assert jersey.vote_looks(ones + [rc("23", 12, "torso", conf=0.4)], roster)["status"] == "accepted"                      # under the weak line: no veto, as before
    assert jersey.vote_looks(ones + [rc("35", 12, "torso", conf=0.6)], roster)["status"] == "accepted"                      # two digits that do not contain it
    # one-digit band reads that the gate refuses never make a name
    for kw in ({"edge": True}, {"edge": None}, {"side_on": True}, {"side_on": None}, {"occluded": 0.4}):
        assert jersey.vote_looks([rc("2", f, "band1", conf=0.99, **kw) for f in (0, 12, 24)], roster)["status"] == "no_confident_read"


def test_the_pooled_vote_equals_the_plain_vote_when_every_frame_has_one_read():
    """Random tracklets with one read per frame: frame_looks changes nothing, so "bands" and "torso" give the same vote
    (apart from the look statistics). The first run's rule is the one-crop case of the new one."""
    rng = np.random.default_rng(5); roster = frozenset({"0", "00", "2", "7", "15", "23", "35"}); pool = ["2", "7", "23", "15", "35", "99", "x", "", "07"]; seen = set()
    for _ in range(400):
        reads = [rc(pool[int(rng.integers(len(pool)))], 3 * i, conf=float(rng.choice([0.97, 0.91, 0.6, 0.3])), side_on=[False, True, None][int(rng.integers(3))],
                    edge=[False, True, None][int(rng.integers(3))], occluded=float(rng.choice([0.0, 0.3]))) for i in rng.permutation(12)[:int(rng.integers(0, 9))]]
        for p in (VoteParams(), VoteParams(min_gap_frames=0), VoteParams(off_roster_vetoes=False)):
            pooled = jersey.vote_looks(reads, roster, p); looks = pooled.pop("looks"); assert pooled == vote(reads, roster, p) and looks["looks"] == looks["crop_reads"] == len(reads)
            seen.add(pooled["status"])
    assert len(seen) >= 6


def test_reading_a_clip_with_bands_keeps_the_torso_reads_and_adds_three_per_box(tmp_path):
    tracks, npz, frame = scene(tmp_path); by_f = jr.load_tracks(tracks); poses = jr.load_poses(npz)
    plan_t, geo_t = jr.plan_crops(by_f, poses, (1280, 720), 3); plan_b, geo_b = jr.plan_crops(by_f, poses, (1280, 720), 3, "bands")
    assert geo_b == {**geo_t, "band_crops": 210} and "band_crops" not in geo_t                                             # 70 torso crops, three bands each
    assert [(t, {k: v for k, v in c.items() if k != "bands"}, o) for t, c, o in plan_b[30]] == plan_t[30] and "bands" not in plan_t[30][0][1]
    assert [b["rect"] for b in plan_b[0][0][1]["bands"]] == [(112, 140, 168, 178), (112, 151, 168, 189), (112, 162, 168, 200)]   # track 1: the pose crop (112, 140, 168, 215)
    assert [b["rect"] for b in plan_b[0][1][1]["bands"]] == [(412, 136, 468, 173), (412, 147, 468, 184), (412, 158, 468, 195)]   # track 2: the box crop (412, 136, 468, 210)
    assert all(b["occluded"] == pytest.approx(0.5) for _, c, _ in plan_b[30][2:] for b in c["bands"]) and all(b["occluded"] == 0.0 for b in plan_b[0][2][1]["bands"])
    script_t, script_b = [], []
    for f in range(0, 60, 3):
        per_box = [("23", 0.97), ("7", 0.99), ("15", 0.95)] + ([("15", 0.95)] if f >= 30 else [])
        script_t += per_box; script_b += [x for a in per_box for x in (a, ("", 0.2), a, (a[0], 0.5))]                         # torso, band0 (nothing), band1 (as the torso), band2 (weaker)
    reads_t, counts_t = jr.read_clip(((f, frame) for f in range(60)), by_f, poses, jr._Scripted(script_t), every=3)
    rec = jr._Scripted(script_b); reads_b, counts_b = jr.read_clip(((f, frame) for f in range(60)), by_f, poses, rec, every=3, batch=16, crops="bands")
    assert not rec.script and len(rec.seen) == 280 and all(im.shape == (32, 128, 3) for im in rec.seen)
    plain = lambda r: jersey.Read(**{**jersey.read_to_json(r), "off_centre": None})
    assert {t: [plain(r) for r in L if r.crop == "torso"] for t, L in reads_b.items()} == reads_t                           # the torso reads are the torso setting's reads, flag for flag (plus the centring measure)
    assert all(r.off_centre is None for L in reads_t.values() for r in L)                                                   # the torso setting measures no centring: its gate is the first run's
    assert all((r.off_centre is None) == (r.edge is None) for L in reads_b.values() for r in L)                             # bands: measured wherever marks were found
    assert {k: counts_b[k] for k in counts_t} == counts_t and counts_b["band_crops"] == 210 and all(r.crop == "torso" for L in reads_t.values() for r in L)
    assert [r.crop for r in reads_b[1][:8]] == ["torso", "band0", "band1", "band2"] * 2 and [r.frame for r in reads_b[1][:8]] == [0] * 4 + [3] * 4
    r = reads_b[1][2]; assert (r.text, r.conf, r.crop_h, r.crop_w, r.side_on, r.edge, r.occluded, r.source, r.crop) == ("23", 0.97, 38, 56, False, False, 0.0, "pose", "band1")
    assert reads_b[2][1].edge is None and reads_b[2][1].side_on is None and reads_b[2][1].crop_h == 37 and reads_b[4][-1].occluded == 0.5 and reads_b[4][1].occluded == 0.0
    # the drawn number of track 1 sits in rows 150 to 210: every band holds marks; the other tracks have none
    assert counts_b["band_crops_with_marks"] == 60 and counts_b["band_crops_marks_touch_an_edge"] == 0
    tl = jr.tracklet_table(by_f); roster = {"light": frozenset({"23", "15"}), "dark": frozenset({"7"})}; teams = {1: "light", 2: "dark", 4: "light"}
    vt, vb = jr.decide(reads_t, tl, teams, roster), jr.decide(reads_b, tl, teams, roster, crops="bands")
    assert {t: (v["status"], v["number"], v["n_confident"]) for t, v in vb.items()} == {t: (v["status"], v["number"], v["n_confident"]) for t, v in vt.items()}   # 4 crops per frame, the same looks
    assert vb[1]["looks"] == {"frames": 20, "crop_reads": 80, "looks": 20, "frames_with_a_confident_look": 20, "frames_whose_crops_disagree": 0, "looks_from": {"band1": 20}}
    assert jr.kit_swap_check(reads_b, teams, roster, crops="bands")["confident_reads"] == jr.kit_swap_check(reads_t, teams, roster)["confident_reads"] == 30   # looks, not crops
    assert jr.kit_swap_check(reads_b, teams, roster)["confident_reads"] == 60                                                # what counting crops would give
    with pytest.raises(ValueError):
        jr.read_clip([(0, frame)], by_f, poses, jr._Scripted([]), crops="tiles")


def test_a_band_is_never_trusted_more_than_the_torso_crop_of_its_box():
    """The marks of a band touch an edge when the band's or the torso crop's do, and its cover is the larger of the two."""
    box = [100.0, 100.0, 180.0, 300.0]; kp = np.zeros((17, 2)); kp[[jersey.L_SH, jersey.R_SH, jersey.L_HIP, jersey.R_HIP]] = [[165, 140], [115, 140], [160, 215], [120, 215]]
    poses = {0: (np.array([box]), kp[None], np.ones((1, 17)))}
    frame = np.full((720, 1280, 3), 90, np.uint8); frame[150:165, 132:148] = 240          # a mark in the middle of the upper rows
    frame[200:212, 160:168] = 240                                                          # and one at the right edge of the torso crop, below every band but the last
    other = [150.0, 196.0, 400.0, 400.0]                                                   # another box over the lower right corner of the torso crop only
    reads, _ = jr.read_clip([(0, frame)], {0: [(1, box), (2, other)]}, poses, jr._Scripted([("23", 0.97)] * 8), every=1, crops="bands")   # two boxes, four crops each
    by = {r.crop: r for r in reads[1]}; x0, y0, x1, y1 = 112, 140, 168, 215
    assert jersey.ink_span(frame[140:178, 112:168])["touch_right"] is False and jersey.ink_span(frame[y0:y1, x0:x1])["touch_right"] is True
    assert by["torso"].edge is True and by["band0"].edge is True and by["band1"].edge is True                              # band0 and band1 hold only the middle mark
    torso_cover = (168 - 150) * (215 - 196) / (56 * 75); assert by["torso"].occluded == pytest.approx(torso_cover, abs=1e-4)
    assert jersey.occluded_share((112, 140, 168, 178), [other]) == 0.0 and by["band0"].occluded == by["torso"].occluded     # band0 is not covered at all: it takes the torso crop's cover
    assert by["band2"].occluded == round(max((168 - 150) * (200 - 196) / (56 * 38), torso_cover), 4)


def test_the_tool_runs_votes_again_and_refuses_with_the_bands_setting(tmp_path, monkeypatch, capsys):
    tracks, npz, frame = scene(tmp_path); by_f = jr.load_tracks(tracks); poses = jr.load_poses(npz); tl = jr.tracklet_table(by_f); script = []
    for f in range(0, 60, 3):
        script += [x for a in [("23", 0.97), ("7", 0.99), ("15", 0.95)] + ([("15", 0.95)] if f >= 30 else []) for x in (a,) * 4]
    reads, counts = jr.read_clip(((f, frame) for f in range(60)), by_f, poses, jr._Scripted(script), every=3, crops="bands")
    priv = tmp_path / "private"; rec = {"name": "scripted", "input_hw": [32, 128]}
    first = jr.write_out(str(priv), "", "G30", "b", 3, tl, reads, counts, {}, {"roster_check": "off"}, None, rec, "fitting", "bands")
    torso = jr.write_out(str(priv), "", "G30", "t", 3, tl, {t: [r for r in L if r.crop == "torso"] for t, L in reads.items()}, counts, {}, {"roster_check": "off"}, None, rec, "fitting")
    assert first["crops"] == "bands" and torso["crops"] == "torso" and set(first) - set(torso) == {"crops_detail"} and "crops" not in torso["settings"]
    assert first["settings_sha256"] == jr.sha_obj(jr.settings(3, crops="bands")) and torso["settings_sha256"] == FIRST_RUN_SETTINGS_SHA[3]
    assert first["all_tracklets"]["status_counts"] == torso["all_tracklets"]["status_counts"] and first["all_tracklets"]["status_counts"]["agreed_unchecked"] == 2
    assert first["all_tracklets"]["reads"] == torso["all_tracklets"]["reads"]                                              # counts of looks, not of crops
    assert first["crop_height_px_p10_p50_p90"] == torso["crop_height_px_p10_p50_p90"] == [74.0, 74.0, 75.0]                # torso crops only, comparable with the first run
    d = first["crops_detail"]; assert set(d["by_crop"]) == {"torso", "band0", "band1", "band2"} and all(v["reads"] == 70 for v in d["by_crop"].values())
    assert d["by_crop"]["band0"]["crop_height_px_p10_p50_p90"] == [37.0, 37.0, 38.0] and d["by_crop"]["torso"]["input_px_per_source_px_p10_p50_p90"] == [0.427, 0.432, 0.432]
    assert d["by_crop"]["band1"]["input_px_per_source_px_p10_p50_p90"] == [0.842, 0.865, 0.865] and d["looks"]["crop_reads"] == 280 and d["looks"]["looks"] == 70
    assert d["by_crop"]["band0"]["confident"] == 30 and d["by_crop"]["band0"]["unconfident_by_first_reason"] == {"no_marks": 20, "occluded": 20}
    assert len(first["caveats"]) == len(torso["caveats"]) + 5 and first["caveats"][:len(torso["caveats"])] == torso["caveats"]
    saved = json.loads((priv / "reads_b.json").read_text()); assert saved["crops"] == "bands" and saved["settings"]["crops"] == "bands" and len(saved["tracklets"]["1"]["reads"]) == 80
    assert json.loads((priv / "reads_t.json").read_text())["crops"] == "torso"
    # the second form: the saved setting is used; contradicting it is an error; other band geometry is refused; reads without the key are torso reads
    agg = tmp_path / "agg.json"; base = ["jersey_read.py", "--game", "G30", "--out", str(priv), "--agg", str(agg), "--reads"]
    for extra in ([], ["--crops", "bands"]):
        monkeypatch.setattr(sys, "argv", base + [str(priv / "reads_b.json")] + extra); jr.main(); capsys.readouterr()
        again = json.loads(agg.read_text()); assert again == json.loads(json.dumps({**first, "teams_and_roster": again["teams_and_roster"]}))
    monkeypatch.setattr(sys, "argv", base + [str(priv / "reads_b.json"), "--crops", "torso"])
    with pytest.raises(RuntimeError, match="made with --crops bands, not torso"):
        jr.main()
    monkeypatch.setattr(sys, "argv", base + [str(priv / "reads_t.json"), "--crops", "bands"])
    with pytest.raises(RuntimeError, match="made with --crops torso, not bands"):
        jr.main()
    other = dict(saved); other["settings"] = {**saved["settings"], "bands": {**saved["settings"]["bands"], "BAND_HEIGHT": 0.6}}; (priv / "reads_other.json").write_text(json.dumps(other))
    monkeypatch.setattr(sys, "argv", base + [str(priv / "reads_other.json")])
    with pytest.raises(RuntimeError, match="other crop settings"):
        jr.main()
    old = json.loads((priv / "reads_t.json").read_text()); del old["crops"]
    for t in old["tracklets"].values():
        for r in t["reads"]:
            del r["crop"]                                                                                                  # a reads file as the first run wrote it
    (priv / "reads_old.json").write_text(json.dumps(old)); monkeypatch.setattr(sys, "argv", base + [str(priv / "reads_old.json")]); jr.main(); capsys.readouterr()
    assert json.loads(agg.read_text()) == json.loads(json.dumps({**torso, "teams_and_roster": again["teams_and_roster"]}))
    with pytest.raises(SystemExit):
        jr.parse_args(["--reads", "reads_G30.json", "--game", "G30", "--out", "o", "--crops", "tiles"])
    assert jr.parse_args(["--reads", "reads_G30.json", "--game", "G30", "--out", "o"]).crops == "" and jr.parse_args(["s.mp4", "t.json", "--game", "G30", "--out", "o", "--parseq-dir", "p", "--crops", "bands"]).crops == "bands"
    # the bands aggregate passes the notebooks' own filter with nothing dropped
    nb = json.loads(NB.read_text()); code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]; ns = {}
    exec(code[0], ns); ns.update(SEGMENTS_OK=True, TOOLS_OK=True); exec(code[7], ns); capsys.readouterr()
    clean, dropped = ns["aggregate_only"](json.loads(json.dumps(first))); assert dropped == [] and clean == json.loads(json.dumps(first))


def test_the_command_line_reads_a_drawn_clip_with_bands_through_the_recogniser_class(tmp_path, monkeypatch, capsys):
    """The video form with --crops bands through jersey_read.Parseq and the stand-in hub entry (frames decoded, four crops per
    box cut, padded, enlarged, read), next to the same clip with the default: the same looks, four times the reads."""
    pytest.importorskip("torch")
    monkeypatch.setenv("TORCH_HOME", str(tmp_path / "torch_home"))
    c = drawn_clip(tmp_path, "G30", "seg_G30_580_120.mp4"); stub = stub_recogniser(tmp_path / "recogniser"); priv = tmp_path / "private"; agg = tmp_path / "agg.json"
    base = ["jersey_read.py", c["segment"], c["tracks"]["t"], "--game", "G30", "--parseq-dir", stub, "--out", str(priv), "--kp", c["kp"], "--agg", str(agg), "--every", "3", "--device", "cpu"]
    got = {}
    for name, extra in (("default", []), ("torso", ["--crops", "torso"]), ("bands", ["--crops", "bands"])):
        monkeypatch.setattr(sys, "argv", base + ["--tag", name] + extra); jr.main(); capsys.readouterr(); got[name] = json.loads(agg.read_text())
    assert {k: v for k, v in got["default"].items() if k != "tracks"} == {k: v for k, v in got["torso"].items() if k != "tracks"}      # no flag = torso
    t, b = got["torso"], got["bands"]
    assert t["crops"] == "torso" and t["settings_sha256"] == FIRST_RUN_SETTINGS_SHA[3] and b["crops"] == "bands" and b["settings_sha256"] != t["settings_sha256"]
    assert b["crops_and_frames"]["crops"] == t["crops_and_frames"]["crops"] == 160 and b["crops_and_frames"]["band_crops"] == 480 and "band_crops" not in t["crops_and_frames"]
    assert b["all_tracklets"]["status_counts"] == t["all_tracklets"]["status_counts"] and b["all_tracklets"]["status_counts"]["agreed_unchecked"] == 6
    assert b["all_tracklets"]["reads"] == t["all_tracklets"]["reads"] and b["crops_detail"]["looks"] == {"frames": 160, "crop_reads": 640, "looks": 160, "frames_with_a_confident_look": 120,
                                                                                                     "frames_whose_crops_disagree": 0, "looks_from": {"band0": 160}}
    reads = json.loads((priv / "reads_bands.json").read_text())["tracklets"]["1"]["reads"]
    assert [r["crop"] for r in reads[:4]] == ["torso", "band0", "band1", "band2"] and {r["text"] for r in reads} == {"15"} and len(reads) == 80
    assert not [f for f in tmp_path.rglob("*") if f.suffix.lower() in (".png", ".jpg", ".jpeg") ]                           # no crop image is written under either setting


# ---------------------------------------------------------------- drawn torsos at realistic size and a stand-in recogniser that needs tall digits

def test_the_drawn_number_and_figure_have_the_sizes_asked_for():
    for d in (8, 10, 14, 15):
        m = jr.draw_number("23", d); assert m.shape[0] == d * 8 and set(np.unique(m)) == {0, 255} and m[0].any() and m[-1].any()
        assert jr.draw_number("7", d).shape[1] < m.shape[1] < 2.2 * d * 8
    for wh, torso_h, digit_h in list(jr.SYN_SIZES.values()) + [((1280, 720), 30, 8), ((1280, 720), 50, 14)]:
        sc = jr.draw_player(wh, torso_h, digit_h, "23"); f = sc["frame"]; assert f.shape == (wh[1], wh[0], 3) and f.dtype == np.uint8
        crop = jersey.torso_crop(sc["box"], wh, sc["kp"], sc["conf"])
        assert crop["ok"] and crop["source"] == "pose" and crop["side_on"] is False and crop["rect"][1] == sc["shoulder_y"] and crop["rect"][3] == sc["hip_y"] == sc["shoulder_y"] + torso_h
        x0, y0, x1, y1 = crop["rect"]; g = f[y0:y1, x0:x1].mean(2); rows = np.flatnonzero((g > 140).sum(1) >= 2)
        assert abs((rows[-1] - rows[0] + 1) - digit_h) <= 1 and abs(y0 + rows[0] - sc["digit_rows"][0]) <= 1                       # the digits are as tall as asked, where asked
        ink = jersey.ink_span(f[y0:y1, x0:x1]); assert ink["ink"] and not ink["touch_left"] and not ink["touch_right"]
        assert np.abs(g[:, :2] - jr.SYN_KIT).max() < 25 and f[:sc["shoulder_y"] - 2].mean() > jr.SYN_KIT + 40                  # kit to the crop's sides; nothing of the torso above the shoulder line
    a, b = jr.draw_player((1280, 720), 34, 10, "23", seed=0)["frame"], jr.draw_player((1280, 720), 34, 10, "23", seed=1)["frame"]
    assert (a != b).any() and (jr.draw_player((1280, 720), 34, 10, "23", seed=0)["frame"] == a).all()                           # noise per seed, the same picture per seed
    clean = jr.draw_player((1280, 720), 34, 10, "23", blur=0, noise=0, jpeg=0)["frame"].astype(int)
    assert np.abs(a.astype(int) - clean)[290:350, 380:420].mean() > 1.0                                                         # blur, noise and compression did change the pixels


def test_marks_in_input_and_the_stand_in_known_answers():
    blank = np.full((32, 128, 3), jr.SYN_KIT, np.uint8); assert jr.marks_in_input(blank) == (0, [])
    one = blank.copy(); one[8:22, 40:50] = jr.SYN_INK; assert jr.marks_in_input(one) == (14, [(40, 50)])
    two = one.copy(); two[8:22, 56:66] = jr.SYN_INK; assert jr.marks_in_input(two) == (14, [(40, 50), (56, 66)])
    speck = two.copy(); speck[3, 100] = jr.SYN_INK; assert jr.marks_in_input(speck) == (14, [(40, 50), (56, 66)])              # a single pixel is no mark
    rec = jr._SizeStandIn("23")
    assert rec.answer(blank) == ("", 0.3) and rec.answer(two) == ("23", round(0.5 + 0.49 * 2 / 4, 4)) and rec.answer(one) == ("2", 0.745)   # one mark left of the middle: the first digit alone
    right = blank.copy(); right[8:22, 90:100] = jr.SYN_INK; assert rec.answer(right) == ("3", 0.745)
    small = blank.copy(); small[10:21, 40:50] = jr.SYN_INK; small[10:21, 56:66] = jr.SYN_INK; assert rec.answer(small) == ("", 0.3)        # 11 pixels: under the reading line
    tall = blank.copy(); tall[6:24, 40:50] = jr.SYN_INK; tall[6:24, 56:66] = jr.SYN_INK; assert rec.answer(tall) == ("23", 0.99) and jr._SizeStandIn("7").answer(tall) == ("7", 0.99)
    probs = jr._SizeStandIn("23")([two, blank]); assert probs.shape == (2, 4, 11)
    assert jersey.decode_probs(probs[0], rec.itos, rec.eos) == ("23", [0.745, 0.745, 0.745]) and jersey.decode_probs(probs[1], rec.itos, rec.eos)[0] == ""
    assert "STAND-IN" in jr._SizeStandIn.__doc__ and "STAND-IN" in jr.synthetic_report.__doc__ + jr.synthetic_report()["what"]


@pytest.fixture(scope="module")
def report():
    return jr.synthetic_report()


def test_bands_deliver_a_taller_digit_to_the_input_than_the_torso_crop_at_720p_and_at_1080p(report):
    """The numbers of the second step. A digit of 10 px in a 34 px torso crop (720p) and of 15 px in a 51 px crop (1080p),
    drawn with blur, noise and JPEG: its height in the recogniser's input, measured on the input picture itself, under
    each crop setting. The stand-in recogniser (told the number; reads from 12 input pixels) then reads nothing from the
    torso crop and the number from the bands. Stand-in: this shows the geometry and the vote, not what PARSeq reads."""
    assert report["settings_sha256"]["torso"] == FIRST_RUN_SETTINGS_SHA[3] and report["bands"] == {"BAND_HEIGHT": 0.5, "BAND_TOPS": (0.0, 0.15, 0.3), "BAND_MAX_ASPECT": 4.0}
    want = {"720p": (34, 10, 9.4, 18.8, 10), "1080p": (51, 15, 9.4, 18.5, 15)}
    for size, (torso_h, digit_h, exp_torso, exp_band, source_px) in want.items():
        r = report["sizes"][size]; t, b = r["torso"], r["bands"]
        assert (r["torso_crop_height_px"], r["digit_height_px"]) == (torso_h, digit_h)
        assert t["digit_height_in_input_px_expected"] == {"torso": exp_torso} and abs(t["digit_height_in_input_px_measured"]["torso"] - exp_torso) <= 1.0
        assert b["digit_height_in_input_px_expected"] == {"torso": exp_torso, "band0": exp_band, "band1": exp_band, "band2": None}
        assert b["number_whole_in_crop"] == {"torso": True, "band0": True, "band1": True, "band2": False}                   # the lowest band cuts this number: it is still read, and weaker
        for k in ("band0", "band1"):
            assert abs(b["digit_height_in_input_px_measured"][k] - exp_band) <= 1.0
        assert b["digit_height_in_input_px_measured"]["torso"] == t["digit_height_in_input_px_measured"]["torso"]           # the torso crop of a bands run is the torso run's crop
        assert b["tallest_whole_digit_in_input_px"] >= 1.8 * t["tallest_whole_digit_in_input_px"]
        assert t["source_px_per_digit_that_reach_the_input"] == 9.4 and b["source_px_per_digit_that_reach_the_input"] == source_px   # at 1080p the torso crop throws a third of the pixels away
        assert t["stand_in_reads"] == {"torso": ["", 0.3]} and (t["vote_two_frames_12_apart"], t["number"]) == ("no_confident_read", None)   # as the first run
        assert b["stand_in_reads"]["band0"] == ["23", 0.99] and b["stand_in_reads"]["band1"] == ["23", 0.99] and b["stand_in_reads"]["band2"][1] < 0.9
        assert (b["vote_two_frames_12_apart"], b["number"]) == ("accepted", "23") and (t["crop_reads"], t["looks"], b["crop_reads"], b["looks"]) == (2, 2, 8, 2)
    # the torso crop delivers the same digit height at both sizes: more pixels never reach the digit; the bands deliver the recording's pixels
    assert report["sizes"]["720p"]["torso"]["tallest_whole_digit_in_input_px"] == report["sizes"]["1080p"]["torso"]["tallest_whole_digit_in_input_px"]
    assert report["sizes"]["1080p"]["bands"]["source_px_per_digit_that_reach_the_input"] == 1.5 * report["sizes"]["720p"]["bands"]["source_px_per_digit_that_reach_the_input"]


@pytest.mark.parametrize("torso_h, digit_h, number, top", [(30, 8, "23", 0.2), (40, 11, "15", 0.1), (50, 14, "23", 0.2), (34, 10, "7", 0.3), (44, 12, "40", 0.25)])
def test_bands_double_the_digit_across_the_realistic_sizes(torso_h, digit_h, number, top):
    """Digits of 8 to 14 px in torsos of 30 to 50 px, numbers at several heights on the torso: at least one band holds the
    whole number, and the digit is about twice as tall in the input as from the torso crop."""
    c = jr.synthetic_case((1280, 720), torso_h, digit_h, number, "bands", roster=frozenset({number})); pc = c["per_crop"]
    whole = [k for k, v in pc.items() if k != "torso" and v["number_rows_whole_in_crop"]]; assert whole and pc["torso"]["number_rows_whole_in_crop"]
    best = max(pc[k]["mark_height_measured_in_input_px"] for k in whole); torso = pc["torso"]["mark_height_measured_in_input_px"]
    assert abs(torso - digit_h * 32 / torso_h) <= 1.0 and abs(best - digit_h * 32 / round(0.5 * torso_h)) <= 1.5 and best >= 1.7 * torso
    assert all(v["rows_above_the_shoulder_line"] == 0 for v in pc.values())                                                # no crop reaches above the shoulder line: the head block is in none
    assert c["vote"]["status"] == "accepted" and c["vote"]["number"] == number and c["vote"]["looks"]["looks"] == 2
    t = jr.synthetic_case((1280, 720), torso_h, digit_h, number, "torso", roster=frozenset({number}))
    assert t["vote"]["status"] == "no_confident_read" and t["per_crop"]["torso"]["mark_height_measured_in_input_px"] == torso


def test_one_drawn_frame_is_one_look_whatever_the_number_of_crops(report):
    r = report["one_frame_is_one_look"]
    assert r["one_frame"] == {"crop_reads": 4, "confident_crop_reads": 2, "looks": 1, "status": "single_read"}             # two confident band reads of ONE frame: not "read twice", even with the frame gap at 0
    assert r["two_frames"] == {"crop_reads": 8, "looks": 2, "status": "accepted", "number": "23"}
    c = jr.synthetic_case((1280, 720), 34, 10, "23", "bands", frames=(0,), roster=frozenset({"23"}), p=VoteParams(min_gap_frames=0))
    assert vote(c["reads"], frozenset({"23"}), VoteParams(min_gap_frames=0))["status"] == "accepted"                      # the mistake the look rule prevents: crops counted as reads


def test_a_partly_hidden_drawn_two_digit_number_is_not_read_as_one_digit(report):
    """A "23" whose 3 is hidden, with a stand-in that then reads a sure "2" from the bands and a roster that has the number
    2: under another tracked box, under an untracked body of another lightness, and cut by the crop's side, no one-digit
    read passes the gate and no number is accepted."""
    h = report["a_partly_hidden_two_digit_number"]
    for case, reason in (("right_digit_under_another_tracked_box", "occluded"), ("right_digit_under_something_untracked_of_another_lightness", "edge"),
                         ("right_digit_under_something_untracked_a_little_lighter_than_the_kit", "edge"), ("number_cut_by_the_side_of_the_crop", "edge")):
        r = h[case]; assert r["one_digit_reads"] == 6 and r["of_those_at_or_above_the_confidence_line"] == 4, case           # the stand-in did read one sure digit from the bands
        assert r["of_those_confident_after_the_gate"] == 0 and r["gate_reasons"] == {reason: 4, "low_conf": 2} and (r["status"], r["number"]) == ("no_confident_read", None), case
    assert report["a_real_one_digit_number_square_on"] == {"status": "accepted", "number": "7"}                             # the gate does not simply refuse every one-digit number


def test_a_digit_hidden_by_an_untracked_body_as_dark_as_the_kit_is_stopped_under_bands_and_stays_a_gap_under_torso(report):
    """What hides a digit is no tracked box and about as dark as the kit: the mark test sees kit and nothing touches an
    edge. Under "bands" the digit that is left sits to one side of the crop and the centring test refuses the one-digit
    read (off_centre), whichever digit is hidden. "torso" is the first run's rule and has no such test: there the gap is
    open as soon as a recogniser reads the small digits (a stand-in with a lower reading line), and the text says so."""
    h = report["a_partly_hidden_two_digit_number"]
    for case in ("right_digit_under_something_untracked_as_dark_as_the_kit", "left_digit_under_something_untracked_as_dark_as_the_kit",
                 "right_digit_under_something_untracked_of_the_kits_own_grey"):
        r = h[case]; assert r["of_those_at_or_above_the_confidence_line"] == 4 and r["of_those_confident_after_the_gate"] == 0, case
        assert r["gate_reasons"] == {"off_centre": 4, "low_conf": 2} and (r["status"], r["number"]) == ("no_confident_read", None), case
    assert (h["under_torso_the_gap_stays"]["status"], h["under_torso_the_gap_stays"]["number"]) == ("accepted", "2")
    caveats = jr.public("G30", "x", 3, {}, {}, {}, {}, {}, {}, None, {}, "fitting", "bands")["caveats"]
    assert any("as light or dark as the kit" in c and "is not known" in c for c in caveats) and "about as light or dark as the kit" in jersey.__doc__
    assert not any("off the middle" in c for c in jr.public("G30", "x", 3, {}, {}, {}, {}, {}, {}, None, {}, "fitting")["caveats"])


def test_mark_offset_and_the_centring_gate_known_answers():
    assert jersey.mark_offset({"ink": False, "left": None, "right": None}) is None
    assert jersey.mark_offset({"ink": True, "left": 0.4, "right": 0.6}) == 0.0 and jersey.mark_offset({"ink": True, "left": 0.2, "right": 0.5}) == 0.15
    assert jersey.mark_offset({"ink": True, "left": 0.6, "right": 1.0}) == 0.3
    crop = np.full((20, 40), 50, np.uint8); crop[5:15, 26:34] = 240                        # a mark over columns 26 to 33 of 40: its middle is 30, 10 columns right of the crop's
    assert jersey.mark_offset(jersey.ink_span(crop)) == 0.25
    one = lambda off, text="7", crop="band0": Read(0, text, 0.97, 30, 30, False, False, 0.0, "pose", crop, off)
    assert jersey.is_confident(one(0.10)) == (True, "") and jersey.is_confident(one(0.1001)) == (False, "off_centre") and jersey.is_confident(one(0.0)) == (True, "")
    assert jersey.is_confident(one(None)) == (True, "") and jersey.is_confident(one(None, crop="torso")) == (True, "")     # not measured (the torso setting, older reads): judged as before
    assert jersey.is_confident(one(0.4, text="23")) == (True, "")                                                          # a two-digit read needs no centring
    assert jersey.is_confident(Read(0, "7", 0.97, 20, 30, False, True, 0.0, "pose", "band0", 0.4)) == (False, "edge")      # the older reasons keep their order
    assert jersey.is_confident(Read(0, "7", 0.97, 20, 30, True, False, 0.0, "pose", "band0", 0.4)) == (False, "not_square_on")
    r = one(0.0333); assert jersey.read_from_json(jersey.read_to_json(r)) == r
    old = jersey.read_to_json(r); del old["off_centre"]; assert jersey.read_from_json(old).off_centre is None


@pytest.mark.parametrize("torso_h, digit_h", [(34, 10), (51, 15), (30, 8), (50, 14), (44, 12)])
def test_centring_separates_a_true_one_digit_number_from_the_digit_left_of_a_hidden_one(torso_h, digit_h):
    """Drawn sizes of 720p and 1080p. A true one-digit number, also with the number 2 px off the crop's middle, stays
    within CENTRE_MAX on every crop and is accepted under bands; the digit left of a two-digit number whose other digit
    is under a cover of the kit's lightness is beyond it on every crop that has marks, whichever digit is hidden."""
    wh = (1920, 1080) if torso_h > 50 else (1280, 720)
    def offsets(number, **kw):
        sc = jr.draw_player(wh, torso_h, digit_h, number, **kw); crop = jersey.torso_crop(sc["box"], wh, sc["kp"], sc["conf"]); out = []
        for x0, y0, x1, y1 in [crop["rect"]] + [b["rect"] for b in jersey.band_crops(crop["rect"])]:
            ink = jersey.ink_span(sc["frame"][y0:y1, x0:x1]); assert ink["ink"] and not (ink["touch_left"] or ink["touch_right"])
            out.append(jersey.mark_offset(ink))
        return out
    for number in ("1", "7", "4", "8", "0"):
        for shift in (0, 1, 2, -2):
            assert max(offsets(number, shift=shift)) <= jersey.CENTRE_MAX, (number, shift)
    for number in ("23", "11", "10", "41"):
        for cover in ((401, 400 + torso_h), (400 - torso_h, 400)):
            assert min(offsets(number, cover=cover, cover_grey=jr.SYN_KIT + 15)) > jersey.CENTRE_MAX, (number, cover)
    c = jr.synthetic_case(wh, torso_h, digit_h, "7", "bands", roster=frozenset({"7"}), shift=2)
    assert (c["vote"]["status"], c["vote"]["number"]) == ("accepted", "7")
    for cover in ((401, 400 + torso_h), (400 - torso_h, 400)):
        c = jr.synthetic_case(wh, torso_h, digit_h, "23", "bands", roster=frozenset({"23", "2", "3"}), cover=cover, cover_grey=jr.SYN_KIT + 15)
        assert c["vote"]["number"] is None and c["vote"]["status"] == "no_confident_read" and not any(jersey.is_confident(r)[0] for r in c["reads"] if len(r.text) == 1)


def test_no_pixel_above_the_torso_crops_top_reaches_the_recogniser_under_bands():
    """Review test. Every pixel above the top row of each box's torso crop is painted white, everything else is one flat
    grey: under "bands" no recogniser input (torso crop or band, padded and enlarged) may hold anything but that grey.
    Boxes with a pose, without one, and with the head hanging into the torso rows."""
    rng = np.random.default_rng(7); W, H = 1280, 720; n_inputs = 0
    for trial in range(40):
        x = float(rng.uniform(50, 1100)); y = float(rng.uniform(20, 380)); w = float(rng.uniform(30, 110)); h = float(rng.uniform(110, 320)); box = [x, y, x + w, y + h]
        kp = np.zeros((17, 2)); conf = np.full(17, 0.9); kp[list(jersey.HEAD_KPS)] = [x + w / 2, y + rng.uniform(0.02, 0.45) * h]    # sometimes far down in the torso rows
        kp[[jersey.L_SH, jersey.R_SH]] = [[x + 0.8 * w, y + 0.2 * h + rng.normal(0, 4)], [x + 0.2 * w, y + 0.2 * h]]
        kp[[jersey.L_HIP, jersey.R_HIP]] = [[x + 0.7 * w, y + 0.55 * h], [x + 0.3 * w, y + 0.55 * h]]
        poses = {0: (np.array([box]), kp[None], conf[None])} if trial % 3 else {}
        plan, _ = jr.plan_crops({0: [(1, box)]}, poses, (W, H), 1, "bands")
        if not plan:
            continue
        crop = plan[0][0][1]; x0, y0, x1, y1 = crop["rect"]; floor = y + jersey.HEAD_FRAC * h
        if poses:
            floor = max(floor, kp[0, 1] + jersey.HEAD_PAD * h)
        assert y0 >= floor                                                                                              # the torso crop starts under both head lines
        frame = np.full((H, W, 3), 60, np.uint8); frame[:y0] = 255                                                      # everything above the crop's top: white
        rec = jr._Scripted([("23", 0.97)] * 4); reads, _ = jr.read_clip([(0, frame)], {0: [(1, box)]}, poses, rec, every=1, crops="bands")
        assert len(rec.seen) == 4 and [r.crop for r in reads[1]] == ["torso", "band0", "band1", "band2"]
        for im in rec.seen:
            assert int(im.min()) == 60 and int(im.max()) == 60; n_inputs += 1
        for b in crop["bands"]:
            assert b["rect"][1] >= y0 and b["rect"][3] <= y1 and x0 <= b["rect"][0] < b["rect"][2] <= x1
    assert n_inputs >= 100


def test_random_reads_an_accepted_number_under_bands_always_has_two_frames_far_enough_apart():
    """Review test. Random tracklets with up to four crop reads per frame: whatever the crops say, a number is accepted
    or agreed only when confident reads of it exist on two frames at least min_gap_frames apart and no confident read of
    any crop names another number; the order of the reads changes nothing; and the plainer rule (per_number=False)
    never gives a frame more than one look."""
    rng = np.random.default_rng(11); texts = ["23", "23", "23", "2", "3", "28", "", "x"]; crops = ["torso", "band0", "band1", "band2"]; seen = collections_counter()
    for trial in range(1500):
        frames = sorted(rng.choice(40, size=int(rng.integers(1, 6)), replace=False).tolist()); reads = []
        for f in frames:
            for c in crops[:int(rng.integers(1, 5))]:
                reads.append(Read(int(f), texts[int(rng.integers(len(texts)))], float(rng.choice([0.4, 0.6, 0.93, 0.99])), 20, 30, False, bool(rng.random() < 0.2), 0.0, "pose", c,
                                  float(rng.choice([0.0, 0.05, 0.2]))))
        p = VoteParams(min_gap_frames=int(rng.choice([0, 10]))); roster = frozenset({"23", "2", "3", "28"})
        v = jersey.vote_tracklet(reads, roster, p, "bands"); seen[v["status"]] += 1
        shuffled = [reads[i] for i in rng.permutation(len(reads))]; assert jersey.vote_tracklet(shuffled, roster, p, "bands") == v
        confident = [(r.frame, jersey.parse_number(r.text)) for r in reads if jersey.is_confident(r, p)[0]]
        looks, st = jersey.frame_looks(reads, p); per_frame = collections_counter((r.frame, jersey.parse_number(r.text)) for r in looks if jersey.is_confident(r, p)[0])
        assert max(per_frame.values(), default=1) == 1                                                                  # no number gets two looks from one frame
        one, st1 = jersey.frame_looks(reads, p, per_number=False); assert len(one) == len(frames) == st1["looks"] and len({r.frame for r in one}) == len(frames)
        if v["status"] in ("accepted", "agreed_unchecked", "off_roster", "may_be_partial"):
            fs = sorted(f for f, n in confident if n == v["agreed"])
            assert len(set(fs)) >= 2 and fs[-1] - fs[0] >= p.min_gap_frames and {n for _, n in confident} == {v["agreed"]}
        if v["status"] == "accepted" and len(v["number"]) == 1:
            assert not any(len(jersey.parse_number(r.text) or "") == 2 and v["number"] in r.text and r.conf >= p.weak_conf for r in reads)   # no crop saw two digits containing it
            assert all(r.off_centre <= jersey.CENTRE_MAX and r.edge is False for r in reads if jersey.is_confident(r, p)[0])
    assert seen["accepted"] > 20 and seen["disagreement"] > 20 and seen["single_read"] > 20 and seen["may_be_partial"] > 0


def collections_counter(*a):
    import collections
    return collections.Counter(*a)


def test_the_plain_look_rule_is_counted_beside_the_strict_one_in_a_bands_aggregate():
    """A frame whose crops read two different numbers with confidence blocks the tracklet under the setting's rule; the
    aggregate also says what the plainer rule (the frame's best read only) would have decided, so one run shows the cost."""
    two = lambda f: [rc("23", f, "torso", conf=0.96), rc("28", f, "band2", conf=0.93), rc("23", f, "band0", conf=0.99)]
    reads = {1: two(0) + two(12), 2: [rc("15", 0, "band0"), rc("15", 12, "band1")]}; tl = {t: {"n_frames": 13, "first": 0, "last": 12} for t in reads}
    roster = {"light": frozenset({"23", "15", "28"}), "dark": frozenset()}; teams = {1: "light", 2: "light"}
    votes = jr.decide(reads, tl, teams, roster, crops="bands"); assert votes[1]["status"] == "disagreement" and votes[2]["status"] == "accepted"
    assert jersey.vote_looks(reads[1], roster["light"], per_number=False)["status"] == "accepted" and jersey.vote_looks(reads[1], roster["light"], per_number=False)["number"] == "23"
    agg = jr.public("G30", "x", 3, tl, votes, teams, {}, {}, reads, roster, {}, "fitting", "bands"); alt = agg["crops_detail"]["if_a_frame_whose_crops_disagree_gave_only_its_best_read"]
    assert agg["all_tracklets"]["tracklets_with_an_accepted_number"]["k"] == 1 and alt["status_counts"]["accepted"] == 2 and alt["tracklets_whose_status_differs"] == 1
    assert agg["crops_detail"]["looks"]["frames_whose_crops_disagree"] == 2 and "not comparable with a torso run" in agg["crops_detail"]["top_level_numbers"]
    assert "crops_detail" not in jr.public("G30", "x", 3, tl, jr.decide(reads, tl, teams, roster), teams, {}, {}, reads, roster, {}, "fitting")


# ---------------------------------------------------------------- the resolution notebook runs the bands setting

def _res_nb():
    nb = json.loads(RES_NB.read_text()); code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]; ns = {}; exec(code[0], ns)
    return nb, code, ns


def test_the_resolution_notebook_reads_with_bands_into_its_own_folders():
    nb, code, ns = _res_nb(); text = "\n".join(code)
    assert ns["CROPS"] == "bands" and ns["OUT_DIR"].endswith("/work/vision_colab_out_res") and (ns["REPO_REF"] == ns["REPO_REF_PLACEHOLDER"] or ns["pin_problem"](ns["REPO_REF"]) == "")
    assert '"--crops", CROPS]' in code[8] and '"crops": CROPS' in code[8] and 'agg.get("crops") != CROPS' in code[8] and '"--crops"' in code[6]
    assert "jersey.vote_tracklet(" in code[8] and "saved.get('crops', 'torso')" in code[8] and "jersey.vote([jersey.read_from_json" not in code[8]   # the second count pools crops as the reader does
    assert "CROPS not in READER_FACTS[\"crop_settings\"]" in code[6] and "no_roster_pooled" in code[6]
    start = code[6].index("facts = ("); exec(code[6][start:code[6].index("\nr = subprocess", start)], ns)                     # the reader facts the notebook asks the cloned code for, run as it runs them
    out = subprocess.run([sys.executable, "-c", ns["facts"]], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(ROOT / "src")}); assert out.returncode == 0, out.stderr
    facts = json.loads(out.stdout.strip().splitlines()[-1])
    assert facts["crop_settings"] == ["torso", "bands"] and (facts["band_height"], facts["band_tops"]) == (0.5, [0.0, 0.15, 0.3]) and facts["gap"] == ns["BASELINE_GAP_FRAMES"]
    assert (facts["no_roster"], facts["no_roster_number"], facts["no_roster_pooled"], facts["no_roster_pooled_number"]) == ("agreed_unchecked", None, "agreed_unchecked", None)
    row = ns["side_by_side"]
    first = json.loads((ROOT / "results" / "vision" / "jersey_run1.json").read_text())["runs"]["G30_rtdetr_r18_640_v2_frozen"]
    assert row(first, True, 32)["crops"] == "torso" and row(first, True, 32)["by_crop_height_and_input_px_per_source_px_p10_p50_p90"] is None   # the first run's file has no key: torso
    here = {"crops": "bands", "all_tracklets": {"tracklets": 10, "status_counts": {"agreed_unchecked": 3, "no_confident_read": 7}}, "crop_height_px_p10_p50_p90": [40.0, 51.0, 65.0],
            "crops_and_frames": {"boxes_on_sampled_frames": 100, "crops": 90, "band_crops": 270, "not_read_too_small": 10},
            "crops_detail": {"by_crop": {"torso": {"crop_height_px_p10_p50_p90": [40.0, 51.0, 65.0], "input_px_per_source_px_p10_p50_p90": [0.49, 0.63, 0.8]},
                                         "band0": {"crop_height_px_p10_p50_p90": [20.0, 26.0, 32.0], "input_px_per_source_px_p10_p50_p90": [1.0, 1.23, 1.6]}}, "looks": {"looks": 90}}}
    r = row(here, False, 32); assert r["crops"] == "bands" and r["band_crops_read"] == 270 and r["looks"] == {"looks": 90}
    assert r["by_crop_height_and_input_px_per_source_px_p10_p50_p90"]["band0"] == [[20.0, 26.0, 32.0], [1.0, 1.23, 1.6]] and r["crop_height_p50_over_recogniser_input_height"] == 1.59
    everything = "\n".join("".join(c["source"]) for c in nb["cells"])
    assert "`bands`" in "".join(nb["cells"][0]["source"]) and "crop setting torso" in code[9] and "/Users/" not in everything and "@" not in everything


def test_the_resolution_notebooks_second_count_pools_the_crops_of_a_frame(tmp_path):
    """The notebook's own re-vote script, run as it runs it, on a saved bands reads file where four crops of one frame agree:
    it must not count them as two looks at any gap, and must agree with the reader on a torso reads file."""
    _, code, _ = _res_nb(); start = code[8].index("REVOTE = ("); ns = {}; exec(code[8][start:code[8].index("\n\n", start)], ns)
    one_frame = [rc("23", 0, c, conf=0.99) for c in ("torso", "band0", "band1", "band2")]; two = one_frame + [rc("23", 24, "band0", conf=0.99)]
    for name, crops, tracklets in (("bands", "bands", {"1": one_frame, "2": two, "3": []}), ("torso", "torso", {"1": [rd("23", 0), rd("23", 12)], "2": [rd("23", 0), rd("23", 24)]})):
        f = tmp_path / f"reads_{name}.json"; f.write_text(json.dumps({"crops": crops, "tracklets": {t: {"reads": [jersey.read_to_json(r) for r in L]} for t, L in tracklets.items()}}))
        for gap, want in ((0, None), (10, None), (20, None)):
            out = subprocess.run([sys.executable, "-c", ns["REVOTE"], str(f), str(gap)], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
            assert out.returncode == 0, out.stderr
            got = json.loads(out.stdout.strip().splitlines()[-1]); p = VoteParams(min_gap_frames=gap)
            assert got == {s: [jersey.vote_tracklet(L, None, p, crops)["status"] for L in tracklets.values()].count(s) for s in jersey.STATUSES}
            if name == "bands":
                assert got["single_read"] == 1 and got["agreed_unchecked"] == 1 and got["no_confident_read"] == 1          # one frame: one look; two frames 24 apart: agreed at every gap here
            else:
                assert got["agreed_unchecked"] == (2 if gap <= 10 else 1) and got["reads_too_close"] == (0 if gap <= 10 else 1)
