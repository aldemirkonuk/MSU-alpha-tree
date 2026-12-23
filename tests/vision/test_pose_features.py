import numpy as np
from msu_alpha.vision import pose_features as pf


def _standing():
    kp = np.zeros((17, 2))
    kp[pf.L_SH], kp[pf.R_SH] = (90, 100), (110, 100)
    kp[pf.L_HIP], kp[pf.R_HIP] = (92, 160), (108, 160)
    kp[pf.L_KN], kp[pf.R_KN] = (92, 210), (108, 210)
    kp[pf.L_AN], kp[pf.R_AN] = (92, 260), (108, 260)
    kp[pf.L_EL], kp[pf.R_EL] = (90, 140), (110, 140)
    kp[pf.L_WR], kp[pf.R_WR] = (90, 180), (110, 180)
    return kp


def test_straight_limbs_are_180_and_upright():
    f = dict(zip(pf.NAMES, pf.frame_features(_standing())))
    assert abs(f["knee_l"] - 180) < 1e-6 and abs(f["elbow_r"] - 180) < 1e-6
    assert abs(f["torso_lean"]) < 1e-6 and abs(f["shoulder_tilt"]) < 1e-6
    assert abs(f["stance_width"] - 16 / 160) < 1e-6 and abs(f["height_px"] - 160) < 1e-6


def test_bent_knee_and_lean():
    kp = _standing(); kp[pf.L_AN] = (142, 210)  # shin turned 90 degrees at the knee
    assert abs(pf.frame_features(kp)[0] - 90) < 1e-6
    kp = _standing(); kp[pf.L_SH] += (20, 0); kp[pf.R_SH] += (20, 0)
    assert pf.frame_features(kp)[6] > 10  # leans toward image right


def test_low_confidence_gives_nan_and_profile_skips_it():
    conf = np.ones(17); conf[pf.L_KN] = 0.1
    f = pf.frame_features(_standing(), conf)
    assert np.isnan(f[0]) and not np.isnan(f[1])
    prof = pf.track_profile(np.tile(pf.frame_features(_standing()), (10, 1)))
    assert prof["knee_r"]["median"] == 180 and prof["knee_l"]["n"] == 10
