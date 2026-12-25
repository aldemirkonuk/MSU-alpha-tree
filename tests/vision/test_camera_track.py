"""Bridging short camera gaps (src/msu_alpha/vision/camera_track.py, tools/vision/camera_track.py) on drawn cameras with known
answers. No footage and no private file."""
import json, sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "tools" / "vision") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools" / "vision"))
import importlib.util  # noqa: E402
import ptz_clip_check as pcc, ptz_to_h as p2h  # noqa: E402
from msu_alpha.vision import camera_track as ct, ptz  # noqa: E402

_spec = importlib.util.spec_from_file_location("camera_track_tool", ROOT / "tools" / "vision" / "camera_track.py")   # same file name as the module
tool = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(tool)

C = np.array([24.3, 12.87, -8.5]); FPS = 30.0


def drawn(cams, hole=(), game="G32", C=C, still="Drawn_1", names=None):
    """A record whose frames in `hole` are refused by one source only; every frame's sources sit on its true camera."""
    ok = [i not in set(hole) for i in range(len(cams))]
    rec, H = p2h.example(cams, game=game, accepted=ok, C=C); rec |= {"still": still, "frames_per_second": FPS}
    for i, (r, cam) in enumerate(zip(rec["rows"], cams)):
        n = 2 if ok[i] else 1
        r.update(n_sources=n, in_step=True, keyframes=[dict(zip(("pan", "tilt", "f"), cam), keyframe=k) for k in ((names or {}).get(i, ("K1", "K2")))[:n]])
        if not ok[i]:
            r.update(score_m=None, score_max_m=None)
    return rec, H


def clip_of(*a, **k):
    return ct.Clip(*drawn(*a, **k), tool.rules())


def pans(pan, tilt=0.31, f=2300.0):
    return [(float(p), tilt, f) for p in pan]


STEADY = pans(3.0 + 0.002 * np.arange(40))


def gap_of(clip, limit=5):
    (g,) = ct.bridge(clip, limit)["gaps"]
    return g


# ------------------------------------------------------------------ the line
def test_constant_rate_is_recovered_and_the_homography_is_the_cameras():
    n = np.arange(40); cams = [(3.0 + 0.002 * i, 0.31 - 0.0004 * i, 2300.0 * np.exp(0.001 * i)) for i in n]
    clip = clip_of(cams, range(18, 23)); b = ct.bridge(clip, 5)
    for k in range(18, 23):
        r = b["rows"][k]
        assert np.allclose((r["pan"], r["tilt"], r["f"] / 2300), (*cams[k][:2], cams[k][2] / 2300), atol=1e-9, rtol=0)
        assert np.allclose(b["H"][k], clip.H[k], rtol=1e-8, atol=1e-9)
        assert (r["camera_source"], r["accepted"], r["gap_len"], r["anchor_frames"]) == ("filled", False, 5, [17, 23])
    assert [b["rows"][k]["frames_to_nearest_measured"] for k in range(17, 24)] == [0, 1, 2, 3, 2, 1, 0]


def test_constant_acceleration_errs_by_the_formula():
    acc = 0.4; t = np.arange(40) / FPS; cams = pans(3.0 + 0.5 * acc * (t - t[20]) ** 2)
    clip = clip_of(cams, range(18, 23)); cam = ct.line(clip.rows[17], clip.rows[23], 20, pcc.turn)
    assert cam[0] - cams[20][0] == pytest.approx(acc * (6 / FPS) ** 2 / 8, abs=1e-12)


def test_a_pan_across_180_degrees_goes_the_short_way():
    wrap = lambda p: (p + np.pi) % (2 * np.pi) - np.pi
    true = np.pi - 0.02 + 0.002 * np.arange(40); clip = clip_of(pans(wrap(true)), range(8, 13)); b = ct.bridge(clip, 5)
    assert clip.rows[7]["pan"] > 3 and clip.rows[13]["pan"] < -3 and gap_of(clip)["filled"]
    for k in range(8, 13):
        assert abs(pcc.turn(true[k], b["rows"][k]["pan"])) < 1e-9 and np.allclose(b["H"][k], clip.H[k], rtol=1e-8, atol=1e-8)


def test_five_fill_and_six_stay_open():
    assert gap_of(clip_of(STEADY, range(10, 15)))["filled"]
    g = gap_of(clip_of(STEADY, range(10, 16)))
    assert not g["filled"] and g["vetoes"] is None and g["len"] == 6
    assert not gap_of(clip_of(STEADY, range(10, 15)), limit=3)["filled"]


# ------------------------------------------------------------------ the vetoes, one at a time
def test_veto_1_jump():
    # 45 degrees per second across the gap and beside it: under the cut rule, over half of it, and no floor step out of line
    clip = clip_of(pans(3.0 + np.radians(1.5) * (np.arange(12) - 6)), (6,))
    assert pcc.cut_frames(clip.rec["rows"], FPS) == []
    g = gap_of(clip); assert g["vetoes"] == {"jump"} and not g["filled"]


@pytest.mark.parametrize("change", [{"status": "lost", "pan": None, "tilt": None, "f": None}, {"status": "chained"}, {"f": 500.0}, {"in_step": False}, None])
def test_veto_2_bad_or_missing_frame(change):
    rec, H = drawn(STEADY, range(10, 13))
    if change is None:
        del rec["rows"][11]
    else:
        rec["rows"][11].update(change)
    g = gap_of(ct.Clip(rec, H, tool.rules()))
    assert "bad_frame_inside" in g["vetoes"] and not g["filled"] and g["len"] == 3
    if change is not None:
        assert g["vetoes"] == {"bad_frame_inside"}


def test_veto_3_and_nothing_is_filled_at_the_ends():
    b = ct.bridge(clip_of(STEADY, [0, 1, 38, 39]), 5)
    assert [g["vetoes"] for g in b["gaps"]] == [{"clip_end"}] * 2 and [r["camera_source"] for r in b["rows"]] == [None] * 2 + ["measured"] * 36 + [None] * 2
    assert np.isnan(b["H"][[0, 1, 38, 39]]).all()
    empty = ct.bridge(clip_of(STEADY, range(40)), 5)
    assert not any(r["camera_source"] for r in empty["rows"]) and np.isnan(empty["H"]).all()


def test_veto_4_floor_step():
    p = 3.0 + 0.0 * np.arange(40); p[12:] += 0.02      # 1.1 degrees over a still camera's gap: no jump by the cut limits, about half a metre on the floor
    clip = clip_of(pans(p), (10, 11)); mid = {"pan": 3.01, "tilt": 0.31, "f": 2300.0}
    for k in (10, 11):
        clip.rows[k]["keyframes"][0].update(mid)
    assert gap_of(clip)["vetoes"] == {"floor_step"}
    lone = clip_of(STEADY[:12], [0, 1, 2, 3, 5, 7, 8, 9, 10, 11])   # two accepted frames with no neighbour to compare with: infinite
    assert "floor_step" in ct.gap_vetoes(lone, 4, 6)


def test_veto_5_no_source_near():
    clip = clip_of(STEADY, range(10, 13)); clip.rows[11]["keyframes"][0]["pan"] += 0.05
    assert gap_of(clip)["vetoes"] == {"no_source_near"}
    clip.rows[11]["keyframes"].append(dict(zip(("pan", "tilt", "f"), STEADY[11]), keyframe="K3"))   # one near source is enough
    assert gap_of(clip)["filled"]


# ------------------------------------------------------------------ what is measured stays measured
def test_accepted_rows_and_homographies_do_not_change():
    hole = [5, 6, 20, 21, 22, 30, 31, 32, 33, 34, 35, 36]; rec, H = drawn(STEADY, hole); text = json.dumps(rec); H0 = H.copy(); clip = ct.Clip(rec, H, tool.rules())
    b = ct.bridge(clip, 5); keep = [i for i in range(40) if i not in hole]
    assert np.array_equal(b["H"][keep], H0[keep]) and np.array_equal(H, H0) and json.dumps(rec) == text
    assert sum(r["accepted"] for r in b["rows"]) == len(keep) == sum(r["accepted"] for r in rec["rows"])
    assert all((r["pan"], r["tilt"], r["f"]) == STEADY[r["frame"]] for r in b["rows"] if r["camera_source"] == "measured")


def test_speed_windows_need_half_measured_and_say_when_they_use_a_fill():
    rows = [{"frame": i, "camera_source": "filled" if i in (10, 11) else "measured"} for i in range(30)]
    w = ct.speed_windows(rows, set(), 3)
    assert [x["frame"] for x in w] == list(range(3, 27)) and [x["frame"] for x in w if x["uses_filled"]] == list(range(7, 15)) and [x["frame"] for x in w if x["filled_itself"]] == [10, 11]
    assert [x["frame"] for x in ct.speed_windows(rows, {15}, 3)] == list(range(3, 12)) + list(range(18, 27))
    for i in range(8, 13):
        rows[i]["camera_source"] = "filled"      # windows of 7 with 4 or 5 filled are refused: 3 measured of 7 is under a half
    assert [x["frame"] for x in ct.speed_windows(rows, set(), 3)] == [*range(3, 8), *range(13, 27)]
    rows[20]["camera_source"] = None
    assert max(x["frame"] for x in ct.speed_windows(rows, set(), 3) if x["frame"] < 20) == 16


# ------------------------------------------------------------------ the scorer
def test_the_scorer_returns_a_planted_error(monkeypatch):
    clip = clip_of(STEADY); assert ct.score(clip, 10, 16)["error_m"] < 1e-9
    true = clip.floor_at(13); on = pcc.on_court(true, tool.rules().court); lo, hi = 0.0, 0.05
    size = lambda d: ct.floor_gap(clip.floor((STEADY[13][0] + d, *STEADY[13][1:])), true, on)
    for _ in range(60):
        mid = (lo + hi) / 2; lo, hi = (mid, hi) if size(mid) < 0.20 else (lo, mid)
    real_line = ct.line                                    # the filled camera of frame 13 is put 0.20 m off the hidden one
    monkeypatch.setattr(ct, "line", lambda a, b, k, turn: (real_line(a, b, k, turn)[0] + (lo if k == 13 else 0.0), *real_line(a, b, k, turn)[1:]))
    s = ct.score(clip, 10, 16)
    assert s["error_m"] == pytest.approx(0.20, abs=1e-6) and s["vetoed"] == [] and s["len"] == 5


def test_a_distance_that_is_not_finite_fails():
    X = np.zeros((3, 2)); Y = X.copy(); Y[1] = np.nan
    assert ct.floor_gap(X, Y, np.ones(3, bool)) == np.inf and ct.floor_gap(X, Y, np.array([1, 0, 1], bool)) == 0 and ct.floor_gap(X, X, np.zeros(3, bool)) == np.inf
    assert ct.quantile([0.01] * 9 + [np.inf], 0.95) == np.inf and ct.quantile([0.01] * 99 + [np.inf], 0.5) == 0.01


def test_hidden_frames_have_no_say_in_the_vetoes():
    clip = clip_of(STEADY); full = p2h.floor_steps(clip.H, [k for k in range(40) if not 10 < k < 16], (720, 1280))[1][10]
    clip.H[11:16] = np.nan
    assert np.isfinite(full) and ct.score(clip, 10, 16)["vetoed"] == []


def test_stretches_hard_or_easy_and_never_overlapping():
    clip = clip_of(STEADY, (20,), names={2: ("K1", "K9")}); c = ct.candidates(clip, 2)
    assert all(not x["a"] <= 20 <= x["b"] for x in c)
    hard = {x["a"] for x in c if x["hard"]}
    assert hard == {2} | set(range(12, 17)) | set(range(21, 26))       # b = 2 needs a = -1; borders within 5 frames of frame 20
    g = ct.greedy(c); assert [x["a"] for x in g] == [*range(0, 16, 3), *range(21, 37, 3)]
    pool = [{**x, "clip": "d", "move_m": 0.1} for x in c]; real = [{"len": 2, "move_m": 0.1}] * 30 + [{"len": 2, "move_m": 0.2}]
    draw, got = ct.matched_draw(real, pool, np.random.default_rng(1)); again, _ = ct.matched_draw(real, pool, np.random.default_rng(1))
    assert draw == again and got[0] == 3 and got[-1] == 0 and not any(ct.overlaps(x, y) for i, x in enumerate(draw) for y in draw[:i])


# ------------------------------------------------------------------ the tool: order, one run, refusals
def folder(tmp, wobble=0.0, seed=20261225):
    """Two games of drawn clips, 1,500 frames each, with short holes. wobble: radians of independent pan noise per frame."""
    runs = tmp / "runs"; runs.mkdir(); rng = np.random.default_rng(seed); t = np.arange(1500)
    for game in ("G32", "G35"):
        for n in (1, 2):
            cams = pans(3.0 + 0.12 * np.sin(t / 60 + n) + wobble * rng.standard_normal(len(t))); hole = set()
            for s in range(30, 1480, 25):
                hole |= set(range(s, s + int(rng.integers(1, 6))))
            rec, H = drawn(cams, hole, game=game, still=f"Drawn_{n}")
            np.save(runs / f"ptzloo_{game}_Drawn_{n}_H.npy", H); (runs / f"ptzloo_{game}_Drawn_{n}_rows.json").write_text(json.dumps(rec))
    return ["--rows-dir", str(runs), "--private", str(tmp / "priv"), "--out", str(tmp / "out.json")]


def test_the_whole_order_on_drawn_clips(tmp_path, capsys):
    a = folder(tmp_path)
    with pytest.raises(SystemExit, match="frozen settings"):
        tool.main(["--confirm", *a])
    tool.main(["--choose", *a]); out = json.loads((tmp_path / "out.json").read_text())
    assert out["choice"]["chosen_limit_frames"] == 5 and "confirmation" not in out
    with pytest.raises(SystemExit, match="after --confirm"):
        tool.main(["--coverage", *a])
    with pytest.raises(SystemExit, match="not adopted"):
        tool.main(["--write", str(tmp_path / "w"), "--clip", "G32_Drawn_1", *a])
    tool.main(["--confirm", *a]); out = json.loads((tmp_path / "out.json").read_text())
    assert out["adoption"]["adopted"] and out["confirmation"]["larger_p95_m"] < 0.02
    for again in ("--confirm", "--choose"):
        with pytest.raises(SystemExit, match="has been run"):
            tool.main([again, *a])
    tool.main(["--coverage", *a]); g = json.loads((tmp_path / "out.json").read_text())["coverage"]["games"]["G35"]
    s = g["frames_that_can_carry_a_speed"]
    ok = [[r["accepted"] for r in json.loads((tmp_path / "runs" / f"ptzloo_G35_Drawn_{n}_rows.json").read_text())["rows"]] for n in (1, 2)]
    assert s["before"] == sum(all(v[i - 12:i + 13]) for v in ok for i in range(12, 1488)) > 0 and s["after"] == 2 * (1500 - 24)
    assert g["accepted_count_unchanged"] and g["gaps"]["filled"] == g["gaps"]["all"]
    tool.main(["--write", str(tmp_path / "w"), "--clip", "G32_Drawn_1", *a]); rec = json.loads((tmp_path / "w" / "bridged_rows.json").read_text())
    assert np.load(tmp_path / "w" / "H_bridged.npy").shape == (1500, 3, 3) and {r["camera_source"] for r in rec["rows"]} == {"measured", "filled"} and rec["breaks"] == [0]


def test_a_shaking_camera_passes_no_limit_and_the_second_game_is_not_run(tmp_path, capsys):
    a = folder(tmp_path, wobble=0.004)
    tool.main(["--choose", *a]); out = json.loads((tmp_path / "out.json").read_text())
    assert out["choice"]["chosen_limit_frames"] is None and [t["limit_frames"] for t in out["choice"]["tried"]] == [5, 3, 2] and out["adoption"]["adopted"] is False
    with pytest.raises(SystemExit, match="frozen settings"):
        tool.main(["--confirm", *a])


def test_a_confirmed_result_is_not_overwritten_and_changed_fill_code_is_not_covered_by_it(tmp_path, capsys, monkeypatch):
    a = folder(tmp_path); tool.main(["--choose", *a]); tool.main(["--confirm", *a]); text = (tmp_path / "out.json").read_text()
    other = [*a[:2], "--private", str(tmp_path / "priv2"), *a[4:]]
    with pytest.raises(SystemExit, match="has been run"):
        tool.main(["--choose", *other])
    write = ["--write", str(tmp_path / "w"), "--clip", "G35_Drawn_1"]
    for args in (["--coverage", *other], [*write, *other]):                # no frozen settings there
        with pytest.raises(SystemExit, match="does not cover"):
            tool.main(args)
    print_ = tool.fingerprints; monkeypatch.setattr(tool, "fingerprints", lambda: {**print_(), "msu_alpha/vision/camera_track.py": "changed"})
    for args in (["--coverage", *a], [*write, *a]):
        with pytest.raises(SystemExit, match="does not cover"):
            tool.main(args)
    assert (tmp_path / "out.json").read_text() == text and not (tmp_path / "w").exists()


def test_a_gap_without_a_finite_movement_is_not_matched_to_everything(monkeypatch):
    clip = clip_of(STEADY, (20,)); assert tool.test_game([clip], 2)["arm_A_real_mix"]["real_gaps"] == 1
    move = ct.movement; monkeypatch.setattr(ct, "movement", lambda c, a, b: np.inf if (a, b) == (19, 21) else move(c, a, b))
    with pytest.raises(SystemExit, match="finite floor movement"):
        tool.test_game([clip], 2)


def test_the_held_camera_is_scored_from_the_nearer_border():
    s = ct.score(clip_of(STEADY), 10, 16); clip = clip_of(STEADY); T = clip.floor_at(13); on = pcc.on_court(T, tool.rules().court)
    assert s["hold_m"] == pytest.approx(ct.floor_gap(clip.floor_at(10), T, on), rel=0.05) and s["hold_m"] > 0.1       # three frames of pan away from either border


def test_matching_keeps_length_and_movement():
    pool = [{"clip": "d", "a": 20 * i, "b": 20 * i + n + 1, "move_m": m} for i, (n, m) in enumerate((n, m) for n in (1, 2) for m in (0.01, 0.035, 0.05, 0.16, 0.24, 0.27))]
    got = lambda n, m: sorted((x["b"] - x["a"] - 1, x["move_m"]) for x in ct.matched_draw([{"len": n, "move_m": m}], pool, np.random.default_rng(0))[0])
    assert got(1, 0.02) == [(1, 0.01), (1, 0.035)] and got(2, 0.02) == [(2, 0.01), (2, 0.035)]      # within 0.02 m
    assert got(1, 0.2) == [(1, 0.16), (1, 0.24)]                                                     # within 25%
    assert got(3, 0.02) == []


@pytest.mark.parametrize("one, two", [(0.02, 0.07), (0.07, 0.02)])
def test_the_number_is_the_worse_arm_without_the_vetoed_stretches(monkeypatch, one, two):
    clip = clip_of(pans(3.0 + 0.002 * np.arange(200)), range(20, 200, 20))       # real gaps of 1 frame; limit 2, so arm A has length 1 and arm B length 2
    def score(c, a, b):
        veto = a % 4 == 0
        return {"vetoed": ["floor_step"] if veto else [], "error_m": 9.0 if veto else {1: one, 2: two}[b - a - 1], "hold_m": 9.0 if veto else 0.5, "move_m": 0.05, "len": b - a - 1}
    monkeypatch.setattr(ct, "score", score); t = tool.test_game([clip], 2)
    A, B = t["arm_A_real_mix"]["hard"], t["arm_B_longest"]["hard"]
    assert (t["larger_p95_m"], A["error_m"]["max"], B["error_m"]["max"], t["hold_nearest_camera_larger_p95_m"]) == (0.07, one, two, 0.5) and A["vetoed"] > 0 and B["vetoed"] > 0
    for least_a, least_b, enough in ((0, 0, True), (A["stretches"], B["stretches"], True), (A["stretches"] + 1, 0, False), (0, B["stretches"] + 1, False)):
        monkeypatch.setattr(tool, "MIN_A", least_a); monkeypatch.setattr(tool, "MIN_B", least_b)
        assert tool.test_game([clip], 2)["enough_stretches"] is enough


def test_too_few_stretches_are_not_adopted(tmp_path, capsys, monkeypatch):
    a = folder(tmp_path); monkeypatch.setattr(tool, "MIN_B", 10 ** 6); tool.main(["--choose", *a]); tool.main(["--confirm", *a])
    out = json.loads((tmp_path / "out.json").read_text())["adoption"]
    assert out["number_met"] and not out["adopted"] and "inconclusive" in out["why"]
    with pytest.raises(SystemExit, match="not adopted"):
        tool.main(["--write", str(tmp_path / "w"), "--clip", "G35_Drawn_1", *a])


def test_changed_code_is_refused(tmp_path, capsys, monkeypatch):
    a = folder(tmp_path); tool.main(["--choose", *a]); monkeypatch.setattr(tool, "PASS_M", 0.2)
    with pytest.raises(SystemExit, match="not the frozen ones"):
        tool.main(["--confirm", *a])
    assert not (tmp_path / "priv" / tool.CONFIRMED).exists()


def test_a_holdout_game_and_an_output_in_the_repository_are_refused(tmp_path):
    a = ["--rows-dir", str(tmp_path), "--out", str(tmp_path / "o.json")]
    with pytest.raises(SystemExit, match="inside the repository"):
        tool.main(["--choose", *a, "--private", str(ROOT / "results")])
    with pytest.raises(SystemExit):
        tool.load(str(tmp_path), "G26")
    with pytest.raises(SystemExit, match="--rows-dir"):
        tool.main(["--choose", "--rows-dir", str(tmp_path / "G05"), "--private", str(tmp_path / "p"), "--out", str(tmp_path / "o.json")])
    (tmp_path / "o.json").write_text(json.dumps({"adoption": {"adopted": True}, "choice": {"chosen_limit_frames": 5}}))
    with pytest.raises(SystemExit, match="inside the repository"):
        tool.main(["--write", str(ROOT / "results"), "--clip", "G32_X", *a, "--private", str(tmp_path / "p")])
    with pytest.raises(SystemExit, match="G26"):
        tool.main(["--write", str(tmp_path / "w"), "--clip", "G26_X", *a, "--private", str(tmp_path / "p")])
