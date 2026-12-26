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
