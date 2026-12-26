"""Known-answer tests of the drawing model behind the jersey reader (decision record 03, amendment of 2026-12-26). Everything is
drawn here; no footage, no font file, no roster."""
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2"); torch = pytest.importorskip("torch")
from msu_alpha.vision import jersey, jersey_synth as synth

N = {n: i for i, n in enumerate(jersey.LEGAL_NUMBERS)}


@pytest.fixture(scope="module")
def atlas():
    return synth.build_atlas(synth.block_sets(), 0)


def plain(atlas, number, n=1, kind="number", **change):
    """n samples of one number, upright, centred, large, uncovered, without distractors, blur or noise; `change` sets single parameters."""
    q = synth.draw_params(np.random.default_rng(0), n, atlas, [N[number]] * n, [kind] * n,
                          {"crop_h": (48, 48), "aspect": (1.4, 1.4), "digit_px": (16.0, 16.0), "centre_x": (0.0, 0.0), "top": (0.3, 0.3), "yaw": 0.0, "roll": 0.0, "pitch": 0.0, "fold": 0.0, "shade": 0.0,
                           "cover_share": 0.0, "outlines": (0, 0), "blur": (0.05, 0.05), "motion": (0.0, 0.0), "halo_share": 0.0, "noise": (0.0, 0.0), "panel_share": 0.0, "stripe_share": 0.0, "line_share": 0.0,
                           "quality": (100, 100), "contrast": (150.0, 150.0), "real_texture_share": 0.0})
    for k, v in change.items():
        q[k] = np.broadcast_to(np.asarray(v), q[k].shape).astype(q[k].dtype).copy()
    q["readable"] = synth.is_readable(q, atlas)
    return q


def test_the_101_numbers_are_drawn_alike_often_and_no_leading_zero_exists(atlas):
    assert len(jersey.LEGAL_NUMBERS) == 101 and not {f"0{d}" for d in range(1, 10)} & set(jersey.LEGAL_NUMBERS) and {"0", "00"} <= set(jersey.LEGAL_NUMBERS)
    q = synth.compose(np.random.default_rng(4), 8000, atlas); c = np.bincount(q["number"][q["readable"]], minlength=101); e = c.sum() / 101
    assert q["readable"].mean() == 0.55 and ((c - e) ** 2 / e).sum() < 150            # chi-square with 100 degrees of freedom: 150 is about the 0.1 percent point
    lab = synth.labels(q); two = np.array([len(jersey.LEGAL_NUMBERS[i]) == 2 for i in q["number"]]) & q["readable"]
    assert (lab["tens"][two] > 0).all() and (lab["tens"][q["readable"] & ~two] == 0).all()
    assert not ((lab["tens"] == 1) & (lab["units"] > 0)).any()                         # tens digit 0 goes with units 0 only: 00


def test_zero_and_double_zero_look_and_are_labelled_different(atlas):
    a, b = plain(atlas, "0"), plain(atlas, "00"); T = synth.atlas_to(atlas); la, lb = synth.labels(a), synth.labels(b)
    assert (la["tens"][0], la["units"][0]) == (0, 0) and (lb["tens"][0], lb["units"][0]) == (1, 0) and la["readable"][0] == lb["readable"][0] == 1
    b["set"], b["shift"], b["scale"] = a["set"], a["shift"], a["scale"]
    assert (synth.render(a, T).float() - synth.render(b, T).float()).abs().max() > 100


def test_a_hidden_digit_makes_the_number_unreadable_never_one_digit(atlas):
    q = plain(atlas, "17"); assert q["readable"][0] and np.allclose(synth.visible_share(q, atlas), 1)
    q["cov_on"][:] = True; q["cov_half"][:] = 1e6; q["cov_at"][:] = 0.0; q["cov_p"][:] = [q["cx"][0], 0.0]
    q["cov_n"][:] = [-1.0, 0.0]; v = synth.visible_share(q, atlas)[0]; assert v[0] > 0.95 and v[1] < 0.1       # everything right of the middle is covered: the 7 is gone
    q["readable"] = synth.is_readable(q, atlas); lab = synth.labels(q); assert lab["readable"][0] == 0 and lab["tens"][0] == lab["units"][0] == 0
    one = plain(atlas, "7"); assert one["readable"][0] and synth.labels(one)["units"][0] == 7
    out = plain(atlas, "17", cx=60.0, w=67); assert synth.visible_share(out, atlas)[0, 1] < 1 and synth.visible_share(plain(atlas, "17", cx=66.0, w=67), atlas)[0, 1] < 0.6   # cut by the crop's side
    assert not synth.is_readable(plain(atlas, "17", digit_h=4.9), atlas)[0] and synth.is_readable(plain(atlas, "17", digit_h=5.0), atlas)[0]


def test_the_visible_share_from_geometry_agrees_with_the_drawn_strokes(atlas):
    """The label's geometry against the pixels: strokes left in the crop under the renderer's own cover, over the strokes without cover in a wide crop."""
    rng = np.random.default_rng(11); q = synth.compose(rng, 60, atlas, {"fold": 0.0}, readable_share=1.0); T = synth.atlas_to(atlas); q = {k: v.copy() for k, v in q.items()}; big = {k: v.copy() for k, v in q.items()}
    big["cov_on"][:] = False; big["cx"] = big["cx"] + 30; big["cy"] = big["cy"] + 30; big["w"][:] = 130; big["h"][:] = 110
    seen = synth._render_chunk(q, T, None)[1]; every = synth._render_chunk(big, T, None)[1]; P = synth.PAD
    for i in range(60):
        inside = float(seen[i, P:P + q["h"][i], P:P + q["w"][i]].sum()); total = float(every[i].sum()); v = q["visible"][i]; two = q["digits"][i, 0] < 10
        lo, hi = (min(v[0], v[1]), max(v[0], v[1])) if two else (v[1], v[1]); assert lo - 0.06 <= inside / total <= hi + 0.06, (i, inside / total, v)


def test_same_seed_same_picture_and_another_seed_another(atlas):
    T = synth.atlas_to(atlas); a = synth.draw_batch([5, 1], 40, atlas, T); b = synth.draw_batch([5, 1], 40, atlas, T); c = synth.draw_batch([5, 2], 40, atlas, T)
    assert torch.equal(a[0], b[0]) and all((a[1][k] == b[1][k]).all() for k in a[1]) and not torch.equal(a[0], c[0])
    assert a[0].shape == (40, 3, 64, 64) and a[0].dtype == torch.uint8


def test_a_drawn_digit_has_the_height_and_contrast_asked_for(atlas):
    T = synth.atlas_to(atlas); q = plain(atlas, "8", n=12); ink = synth._render_chunk(q, T, None)[1]
    for i in range(12):
        rows = ink[i].amax(1); assert abs(float(rows.clamp(0, 1).sum()) - 16) < 0.8                          # 16 source px
    grey = np.array([0.299, 0.587, 0.114]); assert np.allclose(abs(q["ink"] @ grey - q["kit"] @ grey), 150, atol=0.01)
    x = synth.render(q, T).float().permute(0, 2, 3, 1).numpy() @ grey; assert (np.ptp(x.reshape(12, -1), axis=1) > 120).all()


def test_every_parameter_stays_in_its_range_and_the_gate_ranges_hold(atlas):
    q = synth.compose(np.random.default_rng(1), 3000, atlas); r = q["readable"]
    assert q["h"].min() == 24 and q["h"].max() == 50 and q["w"].min() >= 16 and q["w"].max() <= 70 and (q["digit_h"][r] >= 5).all() and q["digit_h"].max() <= 20
    assert (q["visible"][r] >= 0.6).all() and set(q["kind"][~r]) == set(synth.NEG_KINDS) and (q["kind"][r] == "number").all()
    assert ((q["quality"] >= 25) & (q["quality"] <= 85)).all() and np.hypot(*q["motion"].T).max() <= 5 and q["blur"].min() >= 0.4 and q["blur"].max() <= 1.5
    g = synth.compose(np.random.default_rng(1), 500, atlas, synth.GATE_D, readable_share=1.0)
    assert g["readable"].all() and g["digit_h"].min() >= 9 and g["digit_h"].max() <= 11 and g["blur"].max() <= 1.0 and not g["cov_on"].any()
    b = synth.compose(np.random.default_rng(1), 300, atlas, readable_share=0.0, neg_kinds=synth.BLANK_KINDS, neg_shares=[1] * 5); assert (b["number"] == -1).all() and (b["digits"] == 10).all()


def test_the_glyph_sets_keep_their_pieces_and_holes_at_both_ends_of_the_stroke_range(atlas):
    for s in range(len(atlas["names"])):
        lo, hi = atlas["shift"][s]; assert lo < 0 <= hi
        for o in (lo, 0.0, hi):
            for d in range(10):
                pieces, holes = synth._shape(atlas["field"][s, d] + o > 0); assert pieces == 1 and holes in ((0, 1) if d == 4 else (synth.HOLES[d],)), (atlas["names"][s], d)
    broken = synth.block_digits(0.2, 0.6, 0.0); broken[0] = np.ones_like(broken[0]) & (np.indices(broken[0].shape).sum(0) >= 0)   # a 0 without its hole
    with pytest.raises(ValueError, match="glyph set bad"):
        synth.build_atlas([("bad", "x", broken)])


def test_the_batched_input_is_the_readers_own_input():
    """to_input (torch, a batch) against jersey.drawn_input (OpenCV, one crop): the net must see at reading time what it saw in training."""
    rng = np.random.default_rng(2)
    for h, w in ((24, 16), (33, 24), (34, 34), (50, 70), (41, 57), (64, 30)):
        im = cv2.GaussianBlur(rng.integers(0, 256, (90, 90, 3), np.uint8), (0, 0), 1.0); oy, ox = 7, 5; crop = im[oy:oy + h, ox:ox + w]
        t = lambda v: torch.tensor([v]); got = synth.to_input(torch.as_tensor(im.transpose(2, 0, 1)[None].copy()).float(), t(h), t(w), t(oy), t(ox))[0].permute(1, 2, 0).numpy()
        want = jersey.drawn_input(crop).astype(float); assert abs(got - want).max() <= 3 and abs(got - want).mean() < 0.3, (h, w, abs(got - want).max())


def test_compression_keeps_a_flat_picture_and_loses_more_at_low_quality():
    flat = torch.full((1, 3, 32, 32), 120.0); assert (synth.compress(flat, np.array([50])) - flat).abs().max() < 2.5
    x = torch.as_tensor(np.random.default_rng(0).uniform(60, 200, (1, 1, 32, 32)).astype(np.float32)).repeat(1, 3, 1, 1); err = [float((synth.compress(x, np.array([q])) - x).abs().mean()) for q in (25, 50, 85)]
    assert err[0] > err[1] > err[2]
    ok = cv2.imdecode(cv2.imencode(".jpg", x[0, 0].numpy().round().astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 50])[1], 0).astype(float)
    assert abs(ok - synth.compress(x.round(), np.array([50]))[0, 0].numpy()).mean() < 1.0                       # the same loss as a real JPEG of that quality


def test_real_cloth_goes_under_the_number_only_where_asked(atlas):
    T = synth.atlas_to(atlas); q = plain(atlas, "8", n=2); q["texture"] = np.array([0.0, -1.0]); cloth = torch.zeros((1, 3, 58, 78), dtype=torch.uint8); cloth[:, 1] = 200       # a pure green cloth
    x = synth.render(q, T, cloth).float(); corner = x[:, :, 32, 4]; assert corner[0, 1] > 180 and corner[0, 0] < 25 and not (corner[1, 1] > 180 and corner[1, 0] < 25 and corner[1, 2] < 25)


def test_the_dot_inside_a_zero_goes_and_nothing_else_does():
    zero = synth.block_digits(0.16, 0.62, 0.0)[0]; ys, xs = np.nonzero(zero); cy, cx = (ys.min() + ys.max()) // 2, (xs.min() + xs.max()) // 2; k = max(2, (ys.max() - ys.min()) // 12)
    dotted = zero.copy(); dotted[cy - k:cy + k, cx - k:cx + k] = True
    assert synth._shape(dotted) == (2, 1) and np.array_equal(synth.plain_zero(dotted), zero) and np.array_equal(synth.plain_zero(zero), zero)
    beside = np.pad(zero, ((0, 0), (0, 6 * k))); beside[cy - k:cy + k, -3 * k:-k] = True             # a dot outside the ring stays, and the shape check refuses it
    assert np.array_equal(synth.plain_zero(beside), beside) and synth._shape(synth.plain_zero(beside))[0] == 2
    slashed = zero.copy(); slashed[cy - 1:cy + 1, xs.min():xs.max() + 1] = True                     # a bar through the ring is one piece with two holes: left for the check
    assert np.array_equal(synth.plain_zero(slashed), slashed) and synth._shape(slashed) == (1, 2)


# ---------------------------------------------------------------- the second attempt: other fonts, milder pictures, track pieces

def test_the_pictures_of_the_first_attempt_are_unchanged(atlas):
    """Values taken from the code before swap_set and draw_pieces were added (all 174 arrays were compared bit for bit then)."""
    T = synth.atlas_to(atlas)
    for seed, spec, kw, mean, scale, off in (([5, 1], None, {}, 131.95810869004993, 971.1927186279272, 450.52107171307534), ([7, 2], synth.GATE_D, {"readable_share": 1.0}, 110.00009155273438, 969.1260518270287, 605.3843436987333)):
        x, _, q = synth.draw_batch(seed, 96, atlas, T, spec, **kw); assert float(x.float().mean()) == pytest.approx(mean, abs=0.01) and q["scale"].sum() == pytest.approx(scale, rel=1e-5) and abs(q["off"]).sum() == pytest.approx(off, rel=1e-5)


@pytest.fixture(scope="module")
def families():
    return synth.build_atlas([(n, "abc"[i // 2], m) for i, (n, _, m) in enumerate(synth.block_sets())], 1)


def test_swapping_the_font_and_back_gives_the_same_sample(families):
    q = synth.compose(np.random.default_rng(3), 200, families, synth.GATE_D, readable_share=1.0); other = synth.swap_set(q, (q["set"] + 2) % 6, families); back = synth.swap_set(other, q["set"], families)
    assert all(np.array_equal(back[k], q[k]) for k in q) and not np.allclose(other["off"], q["off"]) and all(np.array_equal(other[k], q[k]) for k in ("H", "kit", "ink", "digit_h", "motion", "number", "cx"))
    lo, hi = families["shift"][other["set"]].T; assert (other["shift"] >= lo).all() and (other["shift"] <= hi).all()


def test_paired_samples_differ_in_the_font_only(families):
    g = synth.paired_params(np.random.default_rng(1), 400, families, {"x": ["a", "b"], "y": ["c"]}, synth.GATE_D); x, y = g["x"], g["y"]; font = {"set", "shift", "scale", "off", "num_w", "visible"}
    assert all(np.array_equal(x[k], y[k]) == (k not in font) for k in x) and x["readable"].all() and y["readable"].all() and set(x["set"]) == {0, 1, 2, 3} and set(y["set"]) == {4, 5}
    c = np.bincount(synth.paired_params(np.random.default_rng(2), 5050, families, {"x": ["a"]}, synth.GATE_D)["x"]["number"], minlength=101); assert ((c - 50) ** 2 / 50).sum() < 150       # numbers stay uniform though unreadable places are refused
    with pytest.raises(RuntimeError, match="found no place"):
        synth.paired_params(np.random.default_rng(1), 20, families, {"x": ["a"]}, {"digit_px": (3.0, 4.0)}, tries=3)


def test_each_rung_makes_one_thing_mild(families):
    q = synth.compose(np.random.default_rng(5), 300, families, synth.GATE_D, readable_share=1.0); grey = np.array([0.299, 0.587, 0.114])
    changed = {r: {k for k in q if not np.array_equal(q[k], synth.milder(q, r)[k])} for r in (*synth.RUNGS, "all_mild")}
    assert changed["motion"] == {"motion"} and changed["contrast"] == {"kit", "ink", "kit_grey", "contrast"} and changed["noise_and_compression"] == {"noise", "quality"} and changed["folds_and_outlines"] == {"fold_amp", "shade", "ol1", "ol2"}
    assert changed["all_mild"] == set().union(*(changed[r] for r in synth.RUNGS))
    m = synth.milder(q, "all_mild"); L = np.hypot(*m["motion"].T); assert L.max() <= 1 + 1e-9 and np.allclose(L, np.minimum(1, np.hypot(*q["motion"].T))) and m["contrast"].min() == 100 and (m["quality"] == 85).all() and m["noise"].max() <= 1
    assert np.allclose(abs(m["ink"] @ grey - m["kit"] @ grey), m["contrast"], atol=0.01) and all(m[k].min() >= -0.01 and m[k].max() <= 255.01 for k in ("ink", "kit"))
    with pytest.raises(ValueError):
        synth.milder(q, "sharp")


def test_what_stays_and_what_changes_in_a_track_piece(families):
    P = synth.draw_pieces(np.random.default_rng(3), 2000, families); q, pi = P["q"], P["piece"]; same = pi[1:] == pi[:-1]; steady = lambda v: np.array_equal(v[1:][same], v[:-1][same]); lag = lambda v: np.corrcoef(v[1:][same], v[:-1][same])[0, 1]
    assert all(steady(q[k]) for k in ("set", "stroke_t", "gap", "h", "w", "kit", "ink", "contrast", "noise", "quality", "side", "cx", "cy", "cov_n")) and np.array_equal(np.bincount(pi), P["looks"]) and set(P["looks"]) == {3, 4, 5, 6, 7, 8, 9, 10, 12}
    assert not any(steady(q[k]) for k in ("fold_k", "noise_at", "grid", "motion", "blur", "digit_h", "ang")); assert (P["looks"] == 12).mean() == pytest.approx(128 / 320, abs=0.04) and (P["looks"] == 3).mean() == pytest.approx(47 / 320, abs=0.03)
    mot = np.hypot(*q["motion"].T); assert lag(P["yaw"]) == pytest.approx(0.8, abs=0.04) and lag(mot) == pytest.approx(0.7, abs=0.05) and lag(q["blur"]) == pytest.approx(0.7, abs=0.05)
    for v, (lo, hi) in ((P["yaw"], (-50, 50)), (mot, (0, 5)), (q["blur"], (0.4, 1.5))):               # a single look is distributed as in training: uniform over the whole range, never gate D's narrower one
        assert lo <= v.min() < lo + 0.02 * (hi - lo) and hi - 0.02 * (hi - lo) < v.max() <= hi and np.allclose(np.quantile(v, [0.25, 0.5, 0.75]), np.linspace(lo, hi, 5)[1:4], atol=0.03 * (hi - lo))
    assert 9 <= q["digit_h"].min() and q["digit_h"].max() <= 11 and 0.45 < q["cov_on"].mean() < 0.55
    no = ~q["has"]; runs = [len(r) for i in np.flatnonzero(P["looks"] == 12) for r in "".join("x" if v else " " for v in no[pi == i]).split()]; assert no.mean() == pytest.approx(0.30, abs=0.02) and 2 < np.mean(runs) < 3.2        # runs of mean 3, cut by the piece's ends
    assert set(q["kind"][no]) == {"cloth", "lettering"} and (q["number"][no] == -1).all() and not q["readable"][no].any() and all((s is False) == (abs(y) < 40) for s, y in zip(P["side_on"], P["yaw"]))
    a = synth.draw_pieces(np.random.default_rng(3), 50, families, family="b"); assert set(a["family"]) == {"b"} and set(a["q"]["set"]) == {2, 3} and np.array_equal(a["readable_looks"], np.bincount(a["piece"], a["q"]["readable"]))


def test_blank_and_half_hidden_pieces(families):
    b = synth.draw_pieces(np.random.default_rng(4), 200, families, "blank"); assert (b["number"] == -1).all() and not b["q"]["has"].any() and set(b["q"]["kind"]) == set(synth.BLANK_KINDS)
    P = synth.draw_pieces(np.random.default_rng(4), 300, families, "half_hidden"); assert P["valid"].mean() > 0.9 and all(len(jersey.LEGAL_NUMBERS[n]) == 2 for n in P["number"])
    K = synth.only_pieces(P, P["valid"]); v = K["q"]["visible"]; low = v < synth.MIN_VISIBLE; assert (low.sum(1) == 1).all() and not K["q"]["readable"].any() and K["q"]["has"].all()
    assert all(len(set(low[K["piece"] == i].argmax(1))) == 1 for i in range(len(K["looks"]))) and 0.35 < low[:, 0].mean() < 0.65                       # the same digit in every look of a piece; tens and units alike often
    ink, cover = synth._render_chunk({k: v[:12] for k, v in K["q"].items()}, synth.atlas_to(families), None)[1], K["q"]["visible"][:12]; assert (ink.sum((1, 2)) > 0).all() and cover.max(1).min() >= synth.MIN_VISIBLE
    with pytest.raises(ValueError):
        synth.draw_pieces(np.random.default_rng(4), 3, families, "other")
