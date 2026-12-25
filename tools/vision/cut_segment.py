#!/usr/bin/env python3
"""Cut one segment from a private recording WITHOUT re-encoding (ffmpeg stream copy), for training games only.

  PYTHONPATH=src python tools/vision/cut_segment.py RECORDING --start 600 --length 60 --out-dir PRIVATE_DIR
        [--start-basis "recording time: ..."] [--register games.json] [--dry-run]
  python tools/vision/cut_segment.py --selfcheck

Order of work, and nothing is opened before step 1 has passed:
1. GUARD, on the recording's NAME only. The private game register must call the recording a development training game
   (msu_alpha.vision.labels.require_training: the register and events.TRAINING_GAMES must both say so) AND the gold
   sampler's leak check (tools/specgen/gold/sampler.py, leak_check: the function behind `sampler.py --leak-check`) must
   name exactly that game as development_training with no leak. A holdout game, a gold game, a second recording of a gold
   game or a name the register does not know is refused: no probe, no cut, no manifest.
2. ffprobe reads the container header (frame rate, picture size, codec) and the packet list around the start. No frame
   is decoded.
3. ffmpeg copies the video stream of [start, start + length) into seg_<game>_<start>_<length>.mp4. Stream copy can only
   start on a keyframe, so the segment starts on the last keyframe at or before --start; the manifest says where that
   is. Audio, subtitles and container metadata are left out.
4. ffprobe reads the written file; picture size, frame rate and codec must equal the recording's (a re-encode would
   show here), then the file is hashed.
5. A manifest seg_<game>_<start>_<length>.manifest.json is written next to the segment: start, length, frame rate,
   resolution, sha256. It names the recording, so it is PRIVATE like the segment.

The output folder must lie in the private folder (~/MSU-Alpha-3-private) or in the project's folder on a mounted Google
Drive, never in the repository. Whole seconds only, at most MAX_SEGMENT_S seconds per segment.
"""
from __future__ import annotations

import argparse, hashlib, importlib.util, json, math, os, subprocess, sys, time
from fractions import Fraction
from pathlib import Path

from msu_alpha.vision import labels

MAX_SEGMENT_S = 300              # a segment is a clip, not a game
KEYFRAME_LOOKBACK_S = 20         # the packet list is read from this many seconds before --start
FPS_TOLERANCE = 0.01             # frames per second the written file may differ from the recording
NOT_ALLOWED_IN_CUT = ("-vf", "-filter:v", "-filter_complex", "-c:v", "-vcodec", "-crf", "-b:v", "-preset", "-r", "-s")
REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLER = REPO_ROOT / "tools" / "specgen" / "gold" / "sampler.py"


class CutRefused(Exception):
    """The recording, the arguments or the output folder is refused; nothing was cut and nothing was written."""


# ----------------------------------------------------------------------------------------------------------- guard
def _sampler_leak_check():
    """The gold sampler's leak_check function (the project's own leak check), loaded from its file."""
    spec = importlib.util.spec_from_file_location("_gold_sampler_for_cut_segment", SAMPLER)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod.leak_check


def recording_key(recording) -> str:
    """The register key of a recording file: its file name without the extension."""
    return Path(str(recording)).stem


def require_training_recording(recording, register_path=None, leak_check=None) -> dict:
    """{"code", "role": "training", "leak_check": the sampler's answer} when the recording is a development training
    game; CutRefused otherwise. Only the NAME is used: nothing of the recording is opened here.

    Three things must agree: the register calls it training and events.TRAINING_GAMES holds its code
    (labels.require_training), the sampler's leak check reports no leak and no holdout game, and the one training game
    it reports is that code. The leak check reads the whole path as text (as given and with links resolved), so a file
    with a training name that lies in a folder named after a held-out or holdout recording is refused too. A link
    whose target has another name is refused (the name must be the file's own).
    What this cannot see: a held-out recording whose file was RENAMED to a training name. The register holds names,
    not hashes, so the name is all there is to check."""
    path = Path(str(recording)); key = recording_key(path)
    if not key:
        raise CutRefused("no recording name given; nothing was opened")
    if path.is_symlink() or (path.exists() and path.resolve().name != path.name):
        raise CutRefused("the recording path is a link to a file of another name; give the file itself. Nothing was opened")
    register_path = Path(register_path) if register_path else labels.REGISTER
    try:
        raw = json.loads(register_path.read_text()); reg = labels.load_register(register_path)
    except (OSError, ValueError) as e:
        raise CutRefused(f"the private game register cannot be read ({type(e).__name__}); without it no recording has a role. Nothing was opened")
    try:
        code = labels.require_training(reg, key=key)
    except labels.LabelRefused as e:
        raise CutRefused(f"refused: {str(e).split(';')[0]}; nothing was opened, nothing was cut")
    try:
        where = sorted({str(path), str(path.resolve())})
    except (OSError, RuntimeError):
        raise CutRefused("the recording path cannot be resolved; nothing was opened")
    res = (leak_check or _sampler_leak_check())("\n".join(where), raw)
    if res.get("leak") or res.get("held_out") or res.get("development_holdout") or res.get("development_training") != [code]:
        raise CutRefused(f"refused: the leak check on this recording name does not say 'training game {code}, no leak' "
                         f"(leak: {bool(res.get('leak'))}, held out: {len(res.get('held_out') or [])}, holdout: {len(res.get('development_holdout') or [])}, "
                         f"training games named: {len(res.get('development_training') or [])}); the whole path is read, folders included; "
                         f"nothing was opened, nothing was cut")
    return {"code": code, "role": "training", "leak_check": res}


# ------------------------------------------------------------------------------------------------------- arguments
def check_times(start, length, max_len: int = MAX_SEGMENT_S) -> tuple[int, int]:
    """(start, length) as whole seconds; CutRefused for anything else: not a number, not whole, a negative start, a
    length of zero or less, or a length above max_len."""
    out = []
    for name, v in (("start", start), ("length", length)):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v != int(v):
            raise CutRefused(f"--{name} must be a whole number of seconds, got {v!r}")
        out.append(int(v))
    if out[0] < 0:
        raise CutRefused("--start must not be negative")
    if not 0 < out[1] <= max_len:
        raise CutRefused(f"--length must be between 1 and {max_len} seconds")
    return out[0], out[1]


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve()); return True
    except ValueError:
        return False


def out_dir_problem(out_dir, home=None, repo_root=None) -> str:
    """Empty text when out_dir is a place a private segment may go: under <home>/MSU-Alpha-3-private, or under
    <home>/Library/CloudStorage/GoogleDrive-<account>/My Drive/MSU-Alpha-3/work. Otherwise the reason. The repository is
    refused first, wherever it lies."""
    home = Path(home) if home else Path.home(); repo_root = Path(repo_root) if repo_root else REPO_ROOT
    p = Path(str(out_dir)).expanduser()
    if not str(out_dir).strip():
        return "no output folder given"
    if _inside(p, repo_root):
        return "the output folder is inside the repository; segments and their manifests are private"
    if _inside(p, home / "MSU-Alpha-3-private"):
        return ""
    cloud = (home / "Library" / "CloudStorage").resolve()
    try:
        parts = p.resolve().relative_to(cloud).parts
    except ValueError:
        parts = ()
    if len(parts) >= 4 and parts[0].startswith("GoogleDrive-") and parts[1:4] == ("My Drive", "MSU-Alpha-3", "work"):
        return ""
    return "the output folder is neither in the private folder nor in the project's work folder on the mounted Google Drive"


def segment_name(code: str, start: int, length: int) -> str:
    """seg_<game>_<start>_<length>.mp4, the naming of the segments the notebooks whitelist."""
    return f"seg_{code}_{int(start)}_{int(length)}.mp4"


# -------------------------------------------------------------------------------------------- ffprobe and ffmpeg
def probe_cmd(path) -> list:
    """ffprobe on the container header: stream facts only, no frame is decoded."""
    return ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
            "stream=codec_name,width,height,r_frame_rate,avg_frame_rate,nb_frames,duration:format=duration", "-of", "json", str(path)]


def parse_fps(text) -> float:
    """Frames per second from ffprobe's fraction ("60000/1001" -> 59.94...). ValueError when it is not a positive rate."""
    f = Fraction(str(text).strip())
    if f <= 0:
        raise ValueError(f"not a frame rate: {text!r}")
    return float(f)


def parse_probe(text: str) -> dict:
    """{"width", "height", "fps", "fps_fraction", "codec", "frames" (None when the header does not say), "duration_s"}
    from the JSON of probe_cmd. ValueError when there is no video stream or a field is missing."""
    d = json.loads(text); streams = d.get("streams") or []
    if not streams:
        raise ValueError("no video stream")
    s = streams[0]
    frac = s.get("avg_frame_rate") if s.get("avg_frame_rate") not in (None, "", "0/0") else s.get("r_frame_rate")
    dur = s.get("duration") if s.get("duration") not in (None, "N/A") else (d.get("format") or {}).get("duration")
    frames = s.get("nb_frames")
    return {"width": int(s["width"]), "height": int(s["height"]), "fps": round(parse_fps(frac), 4), "fps_fraction": str(frac), "codec": str(s["codec_name"]),
            "frames": int(frames) if frames not in (None, "N/A") else None, "duration_s": round(float(dur), 3) if dur not in (None, "N/A") else None}


def keyframe_cmd(path, start: int, lookback: int = KEYFRAME_LOOKBACK_S) -> list:
    """ffprobe on the packet list from `lookback` seconds before start to one second after it: times and flags only."""
    lo = max(0, int(start) - lookback)
    return ["ffprobe", "-v", "error", "-select_streams", "v:0", "-read_intervals", f"{lo}%{int(start) + 1}", "-show_entries", "packet=pts_time,flags",
            "-of", "csv=p=0", str(path)]


def parse_keyframe_before(text: str, start: float) -> float | None:
    """Time of the last keyframe packet at or before start in the csv of keyframe_cmd ("pts_time,flags" per line; a
    keyframe has K in its flags). None when the list holds none: the true start of the cut is then not known."""
    best = None
    for line in text.splitlines():
        cells = [c.strip() for c in line.split(",")]
        if len(cells) < 2 or "K" not in cells[1]:
            continue
        try:
            t = float(cells[0])
        except ValueError:
            continue
        if t <= start + 1e-6 and (best is None or t > best):
            best = t
    return best


def cut_cmd(src, start: int, length: int, out) -> list:
    """The one video operation: stream copy of the first video stream, no audio, no subtitles, no container metadata.
    -n: an existing file is never overwritten. The seek stands before the input, so the copy starts on the keyframe at or
    before start."""
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-n", "-ss", str(int(start)), "-i", str(src), "-t", str(int(length)), "-map", "0:v:0", "-c", "copy",
           "-an", "-sn", "-dn", "-map_metadata", "-1", "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", "-f", "mp4", str(out)]
    require_stream_copy(cmd)
    return cmd


def require_stream_copy(cmd: list) -> None:
    """CutRefused unless cmd is an ffmpeg call that copies the stream: "-c copy" present, no filter, encoder, rate or size option."""
    if not cmd or cmd[0] != "ffmpeg" or not any(a == "-c" and b == "copy" for a, b in zip(cmd, cmd[1:])):
        raise CutRefused("the cut command is not an ffmpeg stream copy")
    bad = [a for a in cmd if a in NOT_ALLOWED_IN_CUT]
    if bad:
        raise CutRefused(f"the cut command holds {bad}: that would re-encode or change the picture")


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def same_stream_problem(src: dict, seg: dict, length: int) -> str:
    """Empty text when the written segment has the recording's picture size, codec and frame rate and is not longer
    than asked by more than the keyframe lookback; otherwise what differs (the sign of a re-encode or a wrong cut)."""
    if (seg["width"], seg["height"]) != (src["width"], src["height"]):
        return f"picture size {seg['width']}x{seg['height']} is not the recording's {src['width']}x{src['height']}"
    if seg["codec"] != src["codec"]:
        return f"codec {seg['codec']} is not the recording's {src['codec']}"
    if abs(seg["fps"] - src["fps"]) > FPS_TOLERANCE:
        return f"frame rate {seg['fps']} is not the recording's {src['fps']}"
    if seg["duration_s"] is None or not length - 1 <= seg["duration_s"] <= length + KEYFRAME_LOOKBACK_S:
        return f"duration {seg['duration_s']} s does not fit the {length} s asked for"
    return ""


def build_manifest(name: str, guard: dict, recording, start: int, length: int, keyframe_s, src: dict, seg: dict, sha: str, size: int, cmd: list,
                   start_basis: str, now_utc: str) -> dict:
    """The private manifest of one segment. start_s is where the segment really starts in the recording (the keyframe),
    requested_start_s what was asked; they differ by less than the keyframe distance."""
    paths = {str(recording), cmd[-1]}
    return {"what": "one segment cut from a private recording by stream copy (no re-encode); PRIVATE, like the segment",
            "segment": name, "game": guard["code"], "role": guard["role"], "leak_check": guard["leak_check"],
            "recording": Path(str(recording)).name, "recording_bytes": os.path.getsize(recording) if os.path.exists(recording) else None,
            "requested_start_s": start, "requested_length_s": length, "start_basis": start_basis,
            "start_s": keyframe_s, "start_is_keyframe_before_request": keyframe_s is not None,
            "length_s": seg["duration_s"], "frames": seg["frames"], "fps": seg["fps"], "fps_fraction": seg["fps_fraction"],
            "resolution": [seg["width"], seg["height"]], "codec": seg["codec"], "audio": "left out",
            "recording_stream": {k: src[k] for k in ("width", "height", "fps", "fps_fraction", "codec", "duration_s")},
            "bytes": size, "sha256": sha, "ffmpeg_args": [a for a in cmd if a not in paths], "cut_utc": now_utc}


# ------------------------------------------------------------------------------------------------------------- cut
def _run(cmd: list):
    return subprocess.run(cmd, capture_output=True, text=True)


def cut(recording, start, length, out_dir, start_basis: str = "", register_path=None, run=_run, leak_check=None, dry_run: bool = False,
        home=None, repo_root=None) -> dict:
    """Guard, probe, cut, verify, hash, write the manifest; returns the manifest. CutRefused before anything is opened
    when the recording is not a training game or an argument is unusable; RuntimeError when ffprobe or ffmpeg fails or
    the written file is not a copy of the recording's stream (it is then removed)."""
    guard = require_training_recording(recording, register_path, leak_check)       # first: nothing is opened before this
    start, length = check_times(start, length)
    why = out_dir_problem(out_dir, home, repo_root)
    if why:
        raise CutRefused(why)
    if not os.path.isfile(recording):
        raise CutRefused("the recording file is not there")
    out_dir = Path(str(out_dir)).expanduser(); name = segment_name(guard["code"], start, length)
    out, part, man = out_dir / name, out_dir / (name + ".part"), out_dir / (name[:-4] + ".manifest.json")
    man_part = out_dir / (man.name + ".part")
    if out.exists() or man.exists():
        raise CutRefused(f"{name} or its manifest is already in the output folder; nothing was overwritten")

    def call(cmd, what):
        r = run(cmd)
        if r.returncode != 0:
            raise RuntimeError(f"{what} failed: {(r.stderr or '')[-600:]}")
        return r.stdout

    src = parse_probe(call(probe_cmd(recording), "ffprobe on the recording"))
    if src["duration_s"] is not None and start + length > src["duration_s"]:
        raise CutRefused(f"the segment ends at {start + length} s but the recording is {src['duration_s']} s long")
    keyframe = parse_keyframe_before(call(keyframe_cmd(recording, start), "ffprobe on the packet list"), start)
    cmd = cut_cmd(recording, start, length, part)
    if dry_run:
        return {"dry_run": True, "segment": name, "game": guard["code"], "role": guard["role"], "start_s": keyframe, "recording_stream": src,
                "ffmpeg_args": [a for a in cmd if a not in (str(recording), str(part))]}
    out_dir.mkdir(parents=True, exist_ok=True)
    placed = False
    try:
        for p in (part, man_part):
            if p.exists():
                p.unlink()
        call(cmd, "the ffmpeg stream copy")
        seg = parse_probe(call(probe_cmd(part), "ffprobe on the segment"))
        why = same_stream_problem(src, seg, length)
        if why:
            raise RuntimeError(f"the written segment is not a plain copy of the recording's stream: {why}; it was removed")
        sha, size = sha256_file(part), os.path.getsize(part)
        manifest = build_manifest(name, guard, recording, start, length, keyframe, src, seg, sha, size, cmd,
                                  start_basis or "recording time (no game-clock alignment given)", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
        man_part.write_text(json.dumps(manifest, indent=1))    # the manifest is complete on disk before the segment gets its name
        os.replace(part, out); placed = True
        os.replace(man_part, man)
    except BaseException:
        for p in (part, man_part) + ((out, man) if placed else ()):   # a segment without its manifest is not left behind
            try:
                if p.is_file():
                    p.unlink()
            except OSError:
                pass
        raise
    return manifest


# ------------------------------------------------------------------------------------------------------- selfcheck
def selfcheck() -> None:
    """The checks that need no video, no register and no ffmpeg."""
    assert check_times(600, 60) == (600, 60) and segment_name("G38", 600, 60) == "seg_G38_600_60.mp4"
    for bad in ((-1, 60), (0, 0), (0, MAX_SEGMENT_S + 1), (1.5, 60), (float("nan"), 60), ("600", 60)):
        try:
            check_times(*bad); raise AssertionError(f"{bad} was not refused")
        except CutRefused:
            pass
    c = cut_cmd("in.mp4", 600, 60, "out.mp4"); assert c[c.index("-c") + 1] == "copy" and c.index("-ss") < c.index("-i")
    try:
        require_stream_copy(c[:-1] + ["-vf", "scale=1280:720", c[-1]]); raise AssertionError("a filter was not refused")
    except CutRefused:
        pass
    assert abs(parse_fps("60000/1001") - 59.94) < 0.001 and parse_keyframe_before("598.0,K_\n599.0,__\n601.0,K_\n", 600) == 598.0
    assert out_dir_problem(REPO_ROOT / "results") and not out_dir_problem(Path.home() / "MSU-Alpha-3-private" / "work" / "x")
    print("cut_segment selfcheck ok")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("recording", help="a private recording of a development training game")
    ap.add_argument("--start", type=float, required=True, help="whole seconds from the start of the recording")
    ap.add_argument("--length", type=float, required=True, help=f"whole seconds, at most {MAX_SEGMENT_S}")
    ap.add_argument("--out-dir", required=True, help="PRIVATE folder for the segment and its manifest")
    ap.add_argument("--start-basis", default="", help="how the start was chosen (game clock from play-by-play, or recording time); goes into the manifest")
    ap.add_argument("--register", default="", help="the private game register (default: the project's own)")
    ap.add_argument("--dry-run", action="store_true", help="guard, argument checks and the two ffprobe header reads; nothing is cut or written")
    a = ap.parse_args(argv)
    try:
        m = cut(a.recording, a.start, a.length, a.out_dir, a.start_basis, a.register or None, dry_run=a.dry_run)
    except CutRefused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    except (RuntimeError, ValueError, OSError) as e:      # ffprobe or ffmpeg failed, or the written file was not a plain copy
        print(f"FAILED: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    show = ("dry_run", "segment", "game", "role", "requested_start_s", "start_s", "length_s", "frames", "fps", "resolution", "codec", "bytes", "sha256")
    print(json.dumps({k: m[k] for k in show if k in m}, indent=1))
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selfcheck"]:
        selfcheck()
    else:
        sys.exit(main())
