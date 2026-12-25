"""tools/vision/cut_segment.py: the training-game guard, the argument checks and the cut itself with a scripted ffprobe/ffmpeg.
Everything here is hand-made: an invented register, invented recording names, invented ffprobe text. No video is read and
neither ffmpeg nor ffprobe is started."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("_cut_segment_for_tests", ROOT / "tools" / "vision" / "cut_segment.py")
tool = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(tool)

TRAIN, HOLD, GOLD, RATE, ODD = "rec_train_x_1080p60", "rec_hold", "rec_gold", "rec_rate_720p60", "rec_odd"
REGISTER = {"codes": {TRAIN: "G38", HOLD: "G25", GOLD: "G05", RATE: "G37", ODD: "G99"},
            "roles": {"development": [TRAIN, HOLD, ODD], "extra": [GOLD], "frame_rate_tier": [RATE]},
            "development_training": [TRAIN, ODD], "development_holdout": [HOLD], "held_out": [GOLD, RATE], "same_game": {RATE: GOLD}}
SRC_PROBE = {"streams": [{"codec_name": "h264", "width": 1920, "height": 1080, "r_frame_rate": "60000/1001", "avg_frame_rate": "60000/1001",
                          "nb_frames": "431568", "duration": "7200.0"}], "format": {"duration": "7200.0"}}
SEG_PROBE = {"streams": [{"codec_name": "h264", "width": 1920, "height": 1080, "r_frame_rate": "60000/1001", "avg_frame_rate": "60000/1001",
                          "nb_frames": "3615", "duration": "60.31"}], "format": {"duration": "60.31"}}
PACKETS = "596.0,K_\n597.0,__\n599.7,K_\n599.9,__\n600.4,__\n602.0,K_\n"
SEG_BYTES = b"not a video: the scripted ffmpeg writes these bytes"


@pytest.fixture
def world(tmp_path):
    """A home folder with a private folder, a mounted Drive, a repository, a register file and a recording file per role."""
    home = tmp_path / "home"; repo = tmp_path / "repo"; vid = home / "MSU-Alpha-3-private" / "video"
    drive = home / "Library" / "CloudStorage" / "GoogleDrive-someone" / "My Drive" / "MSU-Alpha-3" / "work" / "segs"
    for d in (vid, drive, repo / "results"):
        d.mkdir(parents=True)
    reg = home / "MSU-Alpha-3-private" / "games.json"; reg.write_text(json.dumps(REGISTER))
    recs = {}
    for name in (TRAIN, HOLD, GOLD, RATE, ODD, "rec_unknown"):
        recs[name] = vid / (name + ".mp4"); recs[name].write_bytes(b"x")
    return SimpleNamespace(home=home, repo=repo, reg=reg, recs=recs, drive=drive, private=home / "MSU-Alpha-3-private" / "work" / "out")


class Scripted:
    """Stands in for subprocess: answers ffprobe with invented text, and for ffmpeg writes SEG_BYTES to the output path."""

    def __init__(self, seg_probe=SEG_PROBE, ffmpeg_rc=0, packets=PACKETS):
        self.calls, self.seg_probe, self.ffmpeg_rc, self.packets = [], seg_probe, ffmpeg_rc, packets

    def __call__(self, cmd):
        self.calls.append(list(cmd))
        if cmd[0] == "ffmpeg":
            if self.ffmpeg_rc == 0:
                Path(cmd[-1]).write_bytes(SEG_BYTES)
            return SimpleNamespace(returncode=self.ffmpeg_rc, stdout="", stderr="scripted failure")
        if "-read_intervals" in cmd:
            return SimpleNamespace(returncode=0, stdout=self.packets, stderr="")
        return SimpleNamespace(returncode=0, stdout=json.dumps(self.seg_probe if cmd[-1].endswith(".part") else SRC_PROBE), stderr="")


def do_cut(world, name=TRAIN, start=600, length=60, out=None, run=None, **kw):
    run = run or Scripted()
    return tool.cut(world.recs[name], start, length, out or world.drive, register_path=world.reg, run=run, home=world.home, repo_root=world.repo, **kw), run


# ------------------------------------------------------------------------------------------------------------ guard
def test_guard_passes_the_training_recording_with_its_code_and_the_leak_check_answer(world):
    g = tool.require_training_recording(world.recs[TRAIN], world.reg)
    assert g["code"] == "G38" and g["role"] == "training"
    assert g["leak_check"] == {"held_out": [], "development_holdout": [], "development_training": ["G38"], "leak": False}


@pytest.mark.parametrize("name, word", [(HOLD, "holdout"), (GOLD, "gold"), (RATE, "gold"), ("rec_unknown", "not in the register"),
                                        (ODD, "not in events.TRAINING_GAMES")])
def test_guard_refuses_every_role_but_training(world, name, word):
    """A holdout game, a gold game, the second recording of a gold game, a name the register does not know, and a game the
    register calls training while the code's own list does not."""
    with pytest.raises(tool.CutRefused, match=word):
        tool.require_training_recording(world.recs[name], world.reg)


def test_guard_uses_the_name_only_and_needs_no_file(world):
    assert tool.require_training_recording("/nowhere/" + TRAIN + ".mkv", world.reg)["code"] == "G38"
    assert tool.recording_key("/a/b/" + TRAIN + ".mp4") == TRAIN


def test_guard_refuses_when_the_leak_check_disagrees_with_the_register(world):
    """Each answer of the leak check other than 'this training game, no leak' stops the cut, also when the register alone would pass."""
    answers = [{"held_out": [{"code": "G05", "role": "extra"}], "development_holdout": [], "development_training": ["G38"], "leak": True},
               {"held_out": [], "development_holdout": ["G25"], "development_training": ["G38"], "leak": False},
               {"held_out": [], "development_holdout": [], "development_training": ["G30"], "leak": False},
               {"held_out": [], "development_holdout": [], "development_training": ["G30", "G38"], "leak": False},
               {"held_out": [], "development_holdout": [], "development_training": [], "leak": False}]
    for ans in answers:
        with pytest.raises(tool.CutRefused, match="leak check"):
            tool.require_training_recording(world.recs[TRAIN], world.reg, leak_check=lambda text, reg, ans=ans: ans)


def test_guard_refuses_a_name_that_holds_a_held_out_name(world):
    """The leak check reads names as text: a training name that contains a held-out recording's name is a leak."""
    reg = json.loads(json.dumps(REGISTER)); long = TRAIN + "_" + GOLD
    reg["codes"][long] = "G36"; reg["roles"]["development"].append(long); reg["development_training"].append(long)
    world.reg.write_text(json.dumps(reg))
    with pytest.raises(tool.CutRefused, match="leak check"):
        tool.require_training_recording("/v/" + long + ".mp4", world.reg)


def test_guard_refuses_a_link_and_a_missing_or_broken_register(world, tmp_path):
    link = world.recs[TRAIN].parent / "link" / (TRAIN + ".mp4"); link.parent.mkdir(); link.symlink_to(world.recs[GOLD])
    with pytest.raises(tool.CutRefused, match="link"):
        tool.require_training_recording(link, world.reg)
    with pytest.raises(tool.CutRefused, match="register cannot be read"):
        tool.require_training_recording(world.recs[TRAIN], tmp_path / "no_register.json")
    world.reg.write_text("{not json")
    with pytest.raises(tool.CutRefused, match="register cannot be read"):
        tool.require_training_recording(world.recs[TRAIN], world.reg)


@pytest.mark.parametrize("name", [HOLD, GOLD, RATE, "rec_unknown", ODD])
def test_a_refused_recording_starts_no_ffprobe_no_ffmpeg_and_writes_nothing(world, name):
    run = Scripted()
    with pytest.raises(tool.CutRefused):
        do_cut(world, name, run=run)
    assert run.calls == [] and list(world.drive.iterdir()) == []


def test_the_real_leak_check_is_the_one_the_tool_loads():
    """The guard's default is the gold sampler's own function, read from its file in the repository."""
    f = tool._sampler_leak_check()
    assert f.__name__ == "leak_check" and tool.SAMPLER.is_file()
    assert f("x " + GOLD + " y", REGISTER)["leak"] is True and f(TRAIN, REGISTER)["development_training"] == ["G38"]
    assert f(RATE, REGISTER)["held_out"] == [{"code": "G37", "role": "frame_rate_tier", "same_game_as": "G05"}]


# -------------------------------------------------------------------------------------------------------- arguments
def test_times_known_answers():
    assert tool.check_times(600, 60) == (600, 60) and tool.check_times(0.0, 300.0) == (0, 300)
    assert tool.check_times(5, 7, max_len=7) == (5, 7)


@pytest.mark.parametrize("start, length", [(-1, 60), (600, 0), (600, -5), (600, tool.MAX_SEGMENT_S + 1), (600.5, 60), (600, 59.9),
                                           (float("nan"), 60), (600, float("inf")), ("600", 60), (None, 60), (True, 60)])
def test_times_refused(start, length):
    with pytest.raises(tool.CutRefused):
        tool.check_times(start, length)


def test_output_folder_rule(world):
    ok = lambda p: tool.out_dir_problem(p, world.home, world.repo)
    assert ok(world.private) == "" and ok(world.drive) == "" and ok(world.drive / "deeper") == ""
    assert "repository" in ok(world.repo / "results") and "repository" in ok(world.repo)
    cloud = world.home / "Library" / "CloudStorage"
    for bad in (world.home / "Desktop", cloud / "GoogleDrive-someone" / "My Drive" / "Other" / "work",
                cloud / "GoogleDrive-someone" / "My Drive" / "MSU-Alpha-3", cloud / "Dropbox" / "My Drive" / "MSU-Alpha-3" / "work",
                world.home / "MSU-Alpha-3-private" / ".." / "elsewhere", ""):
        assert ok(bad), bad
    inside = world.home / "MSU-Alpha-3-private" / "repo_copy"   # a repository that lies inside the private folder is still refused
    assert "repository" in tool.out_dir_problem(inside / "results", world.home, inside)


def test_segment_name():
    assert tool.segment_name("G38", 600, 60) == "seg_G38_600_60.mp4" and tool.segment_name("G30", 580, 120) == "seg_G30_580_120.mp4"


# ------------------------------------------------------------------------------------------------- ffprobe, ffmpeg
def test_parse_fps_known_answers():
    assert tool.parse_fps("60000/1001") == pytest.approx(59.94006, abs=1e-5) and tool.parse_fps("30/1") == 30.0 and tool.parse_fps("25") == 25.0
    for bad in ("0/1", "-30/1", "abc"):
        with pytest.raises(ValueError):
            tool.parse_fps(bad)


def test_parse_probe_known_answers():
    p = tool.parse_probe(json.dumps(SRC_PROBE))
    assert p == {"width": 1920, "height": 1080, "fps": 59.9401, "fps_fraction": "60000/1001", "codec": "h264", "frames": 431568, "duration_s": 7200.0}
    thin = {"streams": [{"codec_name": "vp9", "width": 1280, "height": 720, "r_frame_rate": "30/1", "avg_frame_rate": "0/0", "nb_frames": "N/A"}], "format": {"duration": "12.5"}}
    assert tool.parse_probe(json.dumps(thin)) == {"width": 1280, "height": 720, "fps": 30.0, "fps_fraction": "30/1", "codec": "vp9", "frames": None, "duration_s": 12.5}
    with pytest.raises(ValueError, match="no video stream"):
        tool.parse_probe(json.dumps({"streams": [], "format": {}}))


def test_keyframe_before_known_answers():
    assert tool.parse_keyframe_before(PACKETS, 600) == 599.7
    assert tool.parse_keyframe_before(PACKETS, 599.7) == 599.7 and tool.parse_keyframe_before(PACKETS, 599.0) == 596.0
    assert tool.parse_keyframe_before("599.0,__\n600.0,__\n", 600) is None and tool.parse_keyframe_before("", 600) is None
    assert tool.parse_keyframe_before("junk\nN/A,K_\n598.5,K__,extra\n", 600) == 598.5
    cmd = tool.keyframe_cmd("rec.mp4", 600)
    assert cmd[0] == "ffprobe" and cmd[cmd.index("-read_intervals") + 1] == "580%601" and tool.keyframe_cmd("rec.mp4", 5)[6] == "0%6"


def test_the_cut_command_is_a_stream_copy_and_nothing_else():
    cmd = tool.cut_cmd("/v/rec.mp4", 600, 60, "/o/seg.mp4.part")
    assert cmd[0] == "ffmpeg" and cmd[cmd.index("-c") + 1] == "copy" and cmd[cmd.index("-ss") + 1] == "600" and cmd[cmd.index("-t") + 1] == "60"
    assert cmd.index("-ss") < cmd.index("-i") and "-an" in cmd and "-n" in cmd and "-y" not in cmd and cmd[-1] == "/o/seg.mp4.part"
    assert cmd[cmd.index("-map_metadata") + 1] == "-1" and not set(cmd) & set(tool.NOT_ALLOWED_IN_CUT)
    for extra in (["-vf", "scale=1280:720"], ["-c:v", "libx264"], ["-crf", "23"], ["-r", "30"], ["-s", "1280x720"], ["-filter_complex", "x"]):
        with pytest.raises(tool.CutRefused, match="re-encode"):
            tool.require_stream_copy(cmd[:-1] + extra + cmd[-1:])
    for not_copy in ([], ["ffprobe", "-c", "copy"], ["ffmpeg", "-i", "a", "b"], ["ffmpeg", "-c", "libx264", "-i", "a", "b"]):
        with pytest.raises(tool.CutRefused, match="stream copy"):
            tool.require_stream_copy(not_copy)
    assert all(c[0] == "ffprobe" for c in (tool.probe_cmd("a"), tool.keyframe_cmd("a", 0)))


def test_same_stream_problem_known_answers():
    src = tool.parse_probe(json.dumps(SRC_PROBE)); seg = tool.parse_probe(json.dumps(SEG_PROBE))
    assert tool.same_stream_problem(src, seg, 60) == ""
    assert "picture size" in tool.same_stream_problem(src, {**seg, "width": 1280, "height": 720}, 60)
    assert "codec" in tool.same_stream_problem(src, {**seg, "codec": "hevc"}, 60)
    assert "frame rate" in tool.same_stream_problem(src, {**seg, "fps": 29.97}, 60)
    for dur in (None, 58.9, 60 + tool.KEYFRAME_LOOKBACK_S + 0.1):
        assert "duration" in tool.same_stream_problem(src, {**seg, "duration_s": dur}, 60)


def test_sha256_known_answer(tmp_path):
    p = tmp_path / "f.bin"; p.write_bytes(b"abc")
    assert tool.sha256_file(p) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


# --------------------------------------------------------------------------------------------------------- the cut
def test_cut_writes_the_segment_and_a_manifest_with_the_known_answers(world):
    m, run = do_cut(world, start_basis="recording time: 10 minutes after the start")
    seg = world.drive / "seg_G38_600_60.mp4"; man = world.drive / "seg_G38_600_60.manifest.json"
    assert sorted(p.name for p in world.drive.iterdir()) == [man.name, seg.name] and seg.read_bytes() == SEG_BYTES
    assert json.loads(man.read_text()) == m
    assert (m["segment"], m["game"], m["role"], m["recording"]) == (seg.name, "G38", "training", TRAIN + ".mp4")
    assert (m["requested_start_s"], m["requested_length_s"], m["start_s"], m["length_s"], m["frames"]) == (600, 60, 599.7, 60.31, 3615)
    assert (m["fps"], m["fps_fraction"], m["resolution"], m["codec"]) == (59.9401, "60000/1001", [1920, 1080], "h264")
    assert m["sha256"] == tool.sha256_file(seg) and m["bytes"] == len(SEG_BYTES) and m["start_basis"].startswith("recording time")
    assert m["leak_check"]["leak"] is False and m["leak_check"]["development_training"] == ["G38"]
    assert not any(str(world.home) in a for a in m["ffmpeg_args"]) and m["ffmpeg_args"][m["ffmpeg_args"].index("-c") + 1] == "copy"
    kinds = [c[0] for c in run.calls]
    assert kinds == ["ffprobe", "ffprobe", "ffmpeg", "ffprobe"]            # header, packet list, the one copy, header of the result
    assert sum(k == "ffmpeg" for k in kinds) == 1 and all(c[c.index("-c") + 1] == "copy" for c in run.calls if c[0] == "ffmpeg")


def test_cut_goes_to_the_private_folder_too_and_never_into_the_repository(world):
    m, _ = do_cut(world, out=world.private)
    assert (world.private / m["segment"]).is_file()
    run = Scripted()
    with pytest.raises(tool.CutRefused, match="repository"):
        do_cut(world, out=world.repo / "results", run=run)
    assert run.calls == [] and list((world.repo / "results").iterdir()) == []


def test_cut_refuses_bad_times_a_segment_past_the_end_and_an_existing_segment(world):
    for start, length in ((-5, 60), (600, 0), (600, 1000)):
        run = Scripted()
        with pytest.raises(tool.CutRefused):
            do_cut(world, start=start, length=length, run=run)
        assert run.calls == []
    run = Scripted()
    with pytest.raises(tool.CutRefused, match="recording is 7200.0 s long"):
        do_cut(world, start=7190, length=60, run=run)
    assert [c[0] for c in run.calls] == ["ffprobe"] and list(world.drive.iterdir()) == []
    do_cut(world)
    run = Scripted()
    with pytest.raises(tool.CutRefused, match="already"):
        do_cut(world, run=run)
    assert run.calls == []


def test_a_result_that_is_not_a_plain_copy_is_removed(world):
    """A written file with another picture size (what a re-encode or a wrong stream would give) leaves nothing behind."""
    small = json.loads(json.dumps(SEG_PROBE)); small["streams"][0].update(width=1280, height=720)
    with pytest.raises(RuntimeError, match="not a plain copy"):
        do_cut(world, run=Scripted(seg_probe=small))
    assert list(world.drive.iterdir()) == []
    with pytest.raises(RuntimeError, match="stream copy failed"):
        do_cut(world, run=Scripted(ffmpeg_rc=1))
    assert list(world.drive.iterdir()) == []


def test_dry_run_reads_headers_only(world):
    m, run = do_cut(world, dry_run=True)
    assert m["dry_run"] is True and m["segment"] == "seg_G38_600_60.mp4" and m["start_s"] == 599.7
    assert [c[0] for c in run.calls] == ["ffprobe", "ffprobe"] and list(world.drive.iterdir()) == []


def test_start_without_a_keyframe_in_the_list_is_recorded_as_unknown(world):
    m, _ = do_cut(world, run=Scripted(packets="599.0,__\n"))
    assert m["start_s"] is None and m["start_is_keyframe_before_request"] is False


def test_main_prints_a_refusal_and_returns_2(world, capsys):
    rc = tool.main([str(world.recs[GOLD]), "--start", "600", "--length", "60", "--out-dir", str(world.drive), "--register", str(world.reg)])
    assert rc == 2 and "REFUSED" in capsys.readouterr().err and list(world.drive.iterdir()) == []


def test_selfcheck_passes(capsys):
    tool.selfcheck()
    assert "selfcheck ok" in capsys.readouterr().out


# ------------------------------------------------------------------------------- review: attempts to get past it
@pytest.mark.parametrize("folder, why", [(GOLD, "a gold recording"), (RATE, "the second recording of a gold game"), (HOLD, "a holdout recording"),
                                         (ODD, "another recording the register calls training")])
def test_a_training_name_in_a_folder_named_after_another_recording_is_refused(world, folder, why):
    """The leak check reads the whole path: a file with the training name that lies in a folder carrying another recording's
    name (an unpacked or mislabelled copy) is refused before anything is started."""
    inner = world.recs[TRAIN].parent / folder; inner.mkdir(); rec = inner / (TRAIN + ".mp4"); rec.write_bytes(b"x")
    with pytest.raises(tool.CutRefused, match="leak check"):
        tool.require_training_recording(rec, world.reg)
    run = Scripted()
    with pytest.raises(tool.CutRefused, match="leak check"):
        tool.cut(rec, 600, 60, world.drive, register_path=world.reg, run=run, home=world.home, repo_root=world.repo)
    assert run.calls == [] and list(world.drive.iterdir()) == [], why


def test_a_folder_link_to_a_folder_named_after_a_held_out_recording_is_refused(world):
    """The path as given looks clean; resolved, it lies under a held-out recording's name."""
    real = world.recs[TRAIN].parent / GOLD; real.mkdir(); (real / (TRAIN + ".mp4")).write_bytes(b"x")
    plain = world.recs[TRAIN].parent / "plain"; plain.symlink_to(real, target_is_directory=True)
    rec = plain / (TRAIN + ".mp4")
    assert GOLD not in str(rec) and not rec.is_symlink()
    run = Scripted()
    with pytest.raises(tool.CutRefused, match="leak check"):
        tool.cut(rec, 600, 60, world.drive, register_path=world.reg, run=run, home=world.home, repo_root=world.repo)
    assert run.calls == [] and list(world.drive.iterdir()) == []


@pytest.mark.parametrize("name", [TRAIN + "_copy", TRAIN.upper(), " " + TRAIN, TRAIN + ".mp4", TRAIN[:-1], "seg_G38_600_60", "G38", ""])
def test_names_that_only_look_like_the_training_recording_are_refused(world, name):
    """The register key must be the file name exactly: no copy suffix, other case, leading blank, double extension, game code or segment name."""
    rec = world.recs[TRAIN].parent / (name + ".mp4"); rec.write_bytes(b"x"); run = Scripted()
    with pytest.raises(tool.CutRefused):
        tool.cut(rec, 600, 60, world.drive, register_path=world.reg, run=run, home=world.home, repo_root=world.repo)
    assert run.calls == [] and list(world.drive.iterdir()) == []


def test_the_guard_runs_before_the_argument_and_folder_checks(world):
    """A held-out name with unusable times and a forbidden folder is refused for its role: nothing else is looked at first."""
    run = Scripted()
    with pytest.raises(tool.CutRefused, match="gold"):
        tool.cut(world.recs[RATE], -5, 0, world.repo / "results", register_path=world.reg, run=run, home=world.home, repo_root=world.repo)
    assert run.calls == [] and list((world.repo / "results").iterdir()) == []


def test_an_output_folder_that_is_a_link_into_the_repository_is_refused(world):
    (world.home / "MSU-Alpha-3-private" / "work").mkdir(); sneaky = world.home / "MSU-Alpha-3-private" / "work" / "sneaky"
    sneaky.symlink_to(world.repo / "results", target_is_directory=True)
    assert "repository" in tool.out_dir_problem(sneaky, world.home, world.repo) and "repository" in tool.out_dir_problem(sneaky / "deeper", world.home, world.repo)
    run = Scripted()
    with pytest.raises(tool.CutRefused, match="repository"):
        do_cut(world, out=sneaky, run=run)
    assert run.calls == [] and list((world.repo / "results").iterdir()) == []


def test_nothing_is_left_when_a_step_after_the_copy_fails(world, monkeypatch):
    """The probe of the written file fails, the manifest cannot be built, or the last rename fails: no segment, no manifest, no part file."""
    class ProbeOfSegmentFails(Scripted):
        def __call__(self, cmd):
            r = super().__call__(cmd)
            return SimpleNamespace(returncode=1, stdout="", stderr="scripted") if cmd[0] == "ffprobe" and cmd[-1].endswith(".part") else r
    with pytest.raises(RuntimeError, match="ffprobe on the segment failed"):
        do_cut(world, run=ProbeOfSegmentFails())
    assert list(world.drive.iterdir()) == []
    with monkeypatch.context() as mp:
        mp.setattr(tool, "build_manifest", lambda *a, **k: (_ for _ in ()).throw(KeyError("scripted")))
        with pytest.raises(KeyError):
            do_cut(world)
    assert list(world.drive.iterdir()) == []
    real = tool.os.replace; seen = []
    def second_rename_fails(a, b):
        seen.append(Path(b).name)
        if len(seen) == 2:
            raise OSError("scripted: the manifest could not be put in place")
        return real(a, b)
    with monkeypatch.context() as mp:
        mp.setattr(tool.os, "replace", second_rename_fails)
        with pytest.raises(OSError, match="scripted"):
            do_cut(world)
    assert seen == ["seg_G38_600_60.mp4", "seg_G38_600_60.manifest.json"] and list(world.drive.iterdir()) == []   # a segment without its manifest is not left
    m, _ = do_cut(world)                                                                                             # and the same cut works afterwards
    assert sorted(p.name for p in world.drive.iterdir()) == ["seg_G38_600_60.manifest.json", "seg_G38_600_60.mp4"] and m["sha256"] == tool.sha256_file(world.drive / m["segment"])


def test_a_dry_run_does_not_make_the_output_folder(world):
    fresh = world.home / "MSU-Alpha-3-private" / "work2" / "new"
    m, run = do_cut(world, out=fresh, dry_run=True)
    assert m["dry_run"] is True and not fresh.exists() and all(c[0] == "ffprobe" for c in run.calls)


def test_main_reports_a_failed_copy_in_one_line_and_returns_1(world, monkeypatch, capsys):
    """main with a scripted subprocess (no ffmpeg, no ffprobe is started): a failed copy is exit code 1, a refusal stays 2."""
    run = Scripted(ffmpeg_rc=1)
    monkeypatch.setattr(tool.subprocess, "run", lambda cmd, **kw: run(cmd))
    monkeypatch.setattr(Path, "home", staticmethod(lambda: world.home)); monkeypatch.setattr(tool, "REPO_ROOT", world.repo)
    argv = [str(world.recs[TRAIN]), "--start", "600", "--length", "60", "--out-dir", str(world.drive), "--register", str(world.reg)]
    assert tool.main(argv) == 1 and "FAILED" in capsys.readouterr().err and list(world.drive.iterdir()) == []
    assert [c[0] for c in run.calls] == ["ffprobe", "ffprobe", "ffmpeg"]
    assert tool.main(argv[:2] + ["600.5"] + argv[3:]) == 2 and "REFUSED" in capsys.readouterr().err and len(run.calls) == 3


# ------------------------------------------------- the resolution notebook that reads the segment this tool cuts
NB = ROOT / "tools" / "vision" / "colab" / "vision_resolution_colab.ipynb"
GOOD_MANIFEST = {"segment": "seg_G38_600_60.mp4", "game": "G38", "role": "training", "bytes": 11, "sha256": "ab" * 32, "resolution": [1920, 1080], "fps": 59.9401, "frames": 3616,
                 "leak_check": {"held_out": [], "development_holdout": [], "development_training": ["G38"], "leak": False}}


def _nb():
    nb = json.loads(NB.read_text()); code = ["".join(c["source"]) for c in nb["cells"] if c["cell_type"] == "code"]
    ns = {}; exec(code[0], ns)                                           # the settings cell uses the standard library only
    return nb, code, ns


def test_the_resolution_notebook_keeps_the_safety_design():
    import ast, re
    from msu_alpha.vision import jersey
    nb, code, ns = _nb(); text = "\n".join(code); everything = "\n".join("".join(c["source"]) for c in nb["cells"])
    assert nb["metadata"]["accelerator"] == "GPU" and nb["metadata"]["colab"]["gpuType"] == "T4" and ns["GPU_REQUIRED"] == "T4"
    for src in code:
        ast.parse(src)                                                   # every cell is plain Python: no shell magics
    assert all(not c.get("outputs") for c in nb["cells"] if c["cell_type"] == "code")
    assert ns["SEGMENTS"] == {"G38": "seg_G38_600_60.mp4"} and ns["CLIP"] == "G38"                     # the one whitelisted training segment
    assert set(ns["TRAINING_GAMES"]) == set(jersey.TRAINING_GAMES) and ns["CLIP"] in ns["TRAINING_GAMES"]
    assert len(ns["SEGMENT_SHA256"]) == 64 and int(ns["SEGMENT_SHA256"], 16) >= 0 and ns["SEGMENT_BYTES"] > 0     # pinned by size and hash
    assert ns["REPO_REF"] == ns["REPO_REF_PLACEHOLDER"] or ns["pin_problem"](ns["REPO_REF"]) == ""  # the placeholder until the push, then a full hash
    assert code[1].lstrip().splitlines()[1].startswith("if pin_problem(REPO_REF):") and "drive.mount" in code[2]   # an unpinned repo stops the run before Drive is mounted
    assert ns["SEG_DIR"].endswith("/work/vision_res_segments") and ns["PRIV_DIR"].endswith("/work/vision_colab_private") and ns["OUT_DIR"].endswith("/work/vision_colab_out_res")
    assert "private" not in ns["OUT_DIR"] and len({ns["SEG_DIR"], ns["PRIV_DIR"], ns["OUT_DIR"]}) == 3
    assert (ns["FLOOR_THR"], ns["FOOT_THR"], ns["DET_WH"], dict(ns["TRACK_RUNS"])["v2_frozen"]) == ("26", "0.25", "640,640", True)   # the frozen settings
    frozen = json.loads((ROOT / "results" / "vision" / "m0_redo_frozen_settings.json").read_text())
    assert float(frozen["floor_mask"]["threshold_lab"]) == float(ns["FLOOR_THR"]) and float(frozen["floor_mask"]["foot_test_min_floor_share"]) == float(ns["FOOT_THR"])
    assert frozen["detector"]["repo"].split(" ")[0] == ns["DET_REPO"]
    assert ns["BASELINE_GAP_FRAMES"] == jersey.VoteParams().min_gap_frames and (ROOT / ns["BASELINE_FILE"]).is_file()
    assert int(ns["EVERY"]) / ns["EXPECT_FPS"] == pytest.approx(ns["BASELINE_EVERY"] / ns["BASELINE_FPS"], rel=0.01)          # the same reads per second
    assert ns["EQUAL_TIME_GAP_FRAMES"] / ns["EXPECT_FPS"] == pytest.approx(ns["BASELINE_GAP_FRAMES"] / ns["BASELINE_FPS"], rel=0.01)   # the same seconds between two looks
    reader_call = code[8][code[8].index('args = ["tools/vision/jersey_read.py"'):]; reader_call = reader_call[:reader_call.index("\n")]
    assert "--roster" not in reader_call and "--teams" not in reader_call and "--kit-light" not in reader_call          # no roster exists: none is passed
    assert "although no roster was given" in code[8] and 'sc.get("accepted")' in code[8]                           # an accepted number stops the run
    assert not re.search(r"G2[5-9]|G0\d|G1\d|G37", everything) and "HF_TOKEN" in text and "STOP:" in text
    assert "pip install" not in text.replace('"-m", "pip", "install"', "") and "!" not in [s.lstrip()[:1] for src in code for s in src.splitlines()]
    assert "@" not in everything and "/Users/" not in everything and not re.search(r"michigan|illinois|duke|detroit|penn", everything, re.I)   # no address, no home path, no team
    for word in ("imwrite", "VideoWriter", "files.download", "drive.MountFile", "ffmpeg"):
        assert word not in text
    assert tool.segment_name(ns["CLIP"], 600, 60) == ns["SEGMENT"] and ns["MANIFEST"] == ns["SEGMENT"][:-4] + ".manifest.json"   # the names cut_segment.py writes


def test_the_resolution_notebook_manifest_check_one_by_one():
    _, _, ns = _nb(); bad = ns["manifest_problem"]; m = GOOD_MANIFEST
    ok = lambda d: bad(d, "seg_G38_600_60.mp4", "G38", 11, "ab" * 32, [1920, 1080], 59.94)
    assert ok(m) == ""
    lc = m["leak_check"]
    wrong = [None, [], {}, {**m, "segment": "seg_G30_580_120.mp4"}, {**m, "game": "G30"}, {**m, "role": "holdout"}, {**m, "role": "gold (extra)"},
             {**m, "leak_check": None}, {**m, "leak_check": {**lc, "leak": True}}, {**m, "leak_check": {**lc, "held_out": [{"code": "G05"}]}},
             {**m, "leak_check": {**lc, "development_holdout": ["G25"]}}, {**m, "leak_check": {**lc, "development_training": ["G30"]}},
             {**m, "leak_check": {**lc, "development_training": ["G30", "G38"]}}, {**m, "leak_check": {k: v for k, v in lc.items() if k != "leak"}},
             {**m, "bytes": 12}, {**m, "sha256": "cd" * 32}, {**m, "resolution": [1280, 720]}, {**m, "fps": 29.97}, {**m, "fps": None}, {**m, "fps": True},
             {**m, "frames": 0}, {**m, "frames": None}, {**m, "frames": 3616.5}]
    assert all(ok(w) for w in wrong), [w for w in wrong if not ok(w)]
    assert "training game" in ok({**m, "role": "holdout"}) and "leak check" in ok({**m, "leak_check": {**lc, "leak": True}}) and "sha256" in ok({**m, "bytes": 12})


def test_the_resolution_notebook_manifest_check_takes_what_the_tool_writes(world):
    """The manifest cut_segment.py writes is one the notebook accepts, with the notebook's own size and hash pinned to that file."""
    _, _, ns = _nb(); m, _ = do_cut(world)
    assert ns["manifest_problem"](m, ns["SEGMENT"], ns["CLIP"], m["bytes"], m["sha256"], ns["EXPECT_RESOLUTION"], ns["EXPECT_FPS"]) == ""
    assert ns["sha_file"](world.drive / m["segment"]) == m["sha256"]
    assert ns["manifest_problem"](m, ns["SEGMENT"], ns["CLIP"], ns["SEGMENT_BYTES"], ns["SEGMENT_SHA256"], ns["EXPECT_RESOLUTION"], ns["EXPECT_FPS"]) != ""   # not the pinned file


def test_the_resolution_notebook_numbers_known_answers():
    from msu_alpha.vision import jersey
    _, _, ns = _nb(); wilson, two, per_min, row = ns["wilson"], ns["two_agreeing"], ns["per_true_minute"], ns["side_by_side"]
    for k, n in ((0, 200), (1, 354), (7, 12), (12, 12), (0, 0)):
        assert wilson(k, n) == jersey.wilson(k, n)                       # the same interval as the reader's own
    assert wilson(5, 10) == [0.2366, 0.7634]                             # Wilson 95 percent of 5 of 10
    sc = {"accepted": 1, "agreed_unchecked": 4, "off_roster": 2, "may_be_partial": 3, "disagreement": 5, "reads_too_close": 6, "single_read": 7, "no_confident_read": 72}
    assert two(sc) == {"k": 7, "n": 100, "share": 0.07, "interval_95_wilson": jersey.wilson(7, 100)}
    assert two(sc, 200)["n"] == 200 and two({}, 0) == {"k": 0, "n": 0, "share": None, "interval_95_wilson": None} and two(None)["n"] == 0
    assert set(ns["AGREED"]) == {"accepted", "agreed_unchecked", "off_roster"} and set(ns["AGREED"]) <= set(jersey.STATUSES)
    assert per_min(30.0, 60.0) == 60.0 and per_min(30.0, 30.0) == 30.0 and per_min(10.0, 59.94) == 20.0 and per_min(None, 59.94) is None
    base = {"tracklets": 200, "status_counts": {"agreed_unchecked": 0, "no_confident_read": 200}, "crop_height_px_p10_p50_p90": [27.0, 34.0, 43.0],
            "read_confidence_p10_p50_p90": [0.2, 0.36, 0.88], "crops_and_frames": {"boxes_on_sampled_frames": 1000, "crops": 850, "not_read_too_small": 150, "frames_read": 1184}}
    r = row(base, True)
    assert (r["tracklets"], r["crop_height_px_p10_p50_p90"], r["crops_read"], r["frames_read"], r["is_the_720p_run"]) == (200, [27.0, 34.0, 43.0], 850, 1184, True)
    assert r["tracklets_with_two_agreeing_confident_reads"]["k"] == 0 and r["boxes_not_read_as_too_small"]["share"] == 0.15
    here = {"all_tracklets": {"tracklets": 10, "status_counts": {"agreed_unchecked": 3, "no_confident_read": 7}}, "crop_height_px_p10_p50_p90": [40.0, 51.0, 65.0],
            "read_confidence_p10_p50_p90": [0.3, 0.5, 0.9], "crops_and_frames": {"boxes_on_sampled_frames": 0}}
    r = row(here, False)
    assert r["tracklets_with_two_agreeing_confident_reads"] == {"k": 3, "n": 10, "share": 0.3, "interval_95_wilson": jersey.wilson(3, 10)}
    assert r["boxes_not_read_as_too_small"]["share"] is None and r["is_the_720p_run"] is False and row(None, False)["tracklets"] is None


def test_the_reader_reports_an_agreement_without_a_roster_as_unchecked_never_accepted():
    """What the notebook relies on (and checks again on Colab): with no roster, two agreeing confident reads are agreed_unchecked and carry no number."""
    from msu_alpha.vision import jersey
    reads = [jersey.Read(f, "23", 0.99, 60, 60, False, False, 0.0) for f in (0, 60)]
    v = jersey.vote(reads, None)
    assert v["status"] == "agreed_unchecked" and v["number"] is None and v["roster_checked"] is False and v["agreed"] == "23"
    assert jersey.vote(reads, frozenset({"23"}))["status"] == "accepted"                                   # only a roster can accept
    near = [jersey.Read(f, "23", 0.99, 60, 60, False, False, 0.0) for f in (0, 12)]                        # two samples at every sixth frame
    assert jersey.vote(near, None)["status"] == "agreed_unchecked"                                         # 12 frames pass the 10-frame gap of the code
    assert jersey.vote(near, None, jersey.VoteParams(min_gap_frames=20))["status"] == "reads_too_close"    # not at the gap that is the same time at 59.94 fps


def test_the_resolution_notebook_says_that_crops_are_shrunk_to_the_recogniser_input():
    """Review: the recogniser reads a 32-pixel-high input, so a taller crop is shrunk. The comparison row says by how much,
    and the notebook says in its notes and in how_to_read_it what a 'no better' result would therefore not show."""
    nb, code, ns = _nb(); row = ns["side_by_side"]
    base = {"tracklets": 200, "status_counts": {"no_confident_read": 200}, "crop_height_px_p10_p50_p90": [27.0, 34.0, 43.0]}
    assert row(base, True, 32)["crop_height_p50_over_recogniser_input_height"] == 1.06           # 34 / 32: read at nearly its own size
    assert row({**base, "crop_height_px_p10_p50_p90": [40.0, 51.0, 65.0]}, False, 32)["crop_height_p50_over_recogniser_input_height"] == 1.59   # 51 / 32: shrunk
    assert row(base, True)["crop_height_p50_over_recogniser_input_height"] is None and row(None, False, 32)["crop_height_p50_over_recogniser_input_height"] is None
    run1 = json.loads((ROOT / "results" / "vision" / "jersey_run1.json").read_text())
    assert run1["recogniser"]["input_hw"][0] == 32                                               # the input height the 720p run recorded
    assert '"reader_input"' in code[8] and "SHRUNK" in code[8] and 'FRAME_RATE_NOTES["reader_input"]' in code[9]
    assert "side_by_side(here, False, IN_H)" in code[9] and "resized to it" in "".join(nb["cells"][0]["source"])
    for word in ("court.floor_region", "kit-colour memory", "confirmed after 2 matched frames"):   # frame and pixel constants the first draft left out
        assert word in code[8], word


def test_the_resolution_notebook_pins_the_segment_the_frame_arithmetic_holds():
    """Known answers for the numbers the notebook's notes are built from."""
    import math
    _, _, ns = _nb(); fps, every = ns["EXPECT_FPS"], int(ns["EVERY"])
    assert round(fps / every, 2) == 9.99 and ns["BASELINE_FPS"] / ns["BASELINE_EVERY"] == 10.0
    first_gap = lambda gap, step: math.ceil(gap / step) * step                                    # the first sampled distance that passes the gap
    assert first_gap(10, every) == 12 and round(12 / fps, 2) == 0.20 and first_gap(10, 3) == 12 and 12 / 30.0 == 0.40
    assert first_gap(ns["EQUAL_TIME_GAP_FRAMES"], every) == 24 and round(24 / fps, 2) == 0.40
    assert round(60 / fps, 2) == 1.00 and ns["per_true_minute"](30.0, 59.9401) == 59.9          # 60 lost frames in seconds; a per-minute count corrected
