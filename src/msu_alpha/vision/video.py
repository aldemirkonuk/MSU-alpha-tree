"""Frame reading for a segment of a recording (OpenCV, BGR uint8)."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import cv2


def probe(path: str | Path) -> dict:
    cap = cv2.VideoCapture(str(path))
    try:
        return {
            "fps": cap.get(cv2.CAP_PROP_FPS),
            "frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
            "width": int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
            "height": int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        }
    finally:
        cap.release()


def frames(path: str | Path, start: int = 0, stop: int | None = None, step: int = 1) -> Iterator[tuple[int, "cv2.Mat"]]:
    """Yield (frame_index, image) for start <= index < stop, every `step`-th frame."""
    cap = cv2.VideoCapture(str(path))
    try:
        if start:
            cap.set(cv2.CAP_PROP_POS_FRAMES, start)
        i = start
        while stop is None or i < stop:
            ok, img = cap.read()
            if not ok:
                break
            if (i - start) % step == 0:
                yield i, img
            i += 1
    finally:
        cap.release()


def frames_reverse(path: str | Path, start: int, stop: int = 0, chunk: int = 120) -> Iterator[tuple[int, "cv2.Mat"]]:
    """Yield (frame_index, image) for start-1 down to stop, decoding `chunk` frames at a time (memory stays small)."""
    hi = start
    while hi > stop:
        lo = max(stop, hi - chunk)
        buf = list(frames(path, lo, hi))
        for i, im in reversed(buf):
            yield i, im
        hi = lo
