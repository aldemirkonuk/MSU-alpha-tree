"""Object detection for players, referees and the ball (Hugging Face detectors, permissive licences only).

COCO has no referee or ball-in-hand class; 'person' covers players and referees (told apart later by kit colour) and
'sports ball' is the ball. Every model used must be recorded in the bake-off with its licence (docs/build/MISSION.md).
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import torch
from PIL import Image
from transformers import AutoImageProcessor, AutoModelForObjectDetection

KEEP = ("person", "sports ball")


@dataclass
class Det:
    x1: float
    y1: float
    x2: float
    y2: float
    score: float
    label: str


class HFDetector:
    def __init__(self, repo: str, device: str = "cpu", input_wh: tuple[int, int] | None = None, score_thr: float = 0.25):
        self.repo, self.device, self.score_thr = repo, device, score_thr
        self.proc = AutoImageProcessor.from_pretrained(repo)
        self.model = AutoModelForObjectDetection.from_pretrained(repo).to(device).eval()
        self.input_wh = input_wh
        self.id2label = self.model.config.id2label
        # RT-DETR style processors only resize and rescale (no mean/std), so a direct OpenCV path is equivalent and ~4x faster.
        self.fast = not getattr(self.proc, "do_normalize", True) and device != "cpu"
        self.fast_default = True
        self.half = device == "mps"
        if self.half:
            self.model = self.model.half()
        self.fast_size = tuple(input_wh) if input_wh else (640, 640)
        self.n_params = sum(p.numel() for p in self.model.parameters())

    @torch.inference_mode()
    def __call__(self, bgr_images: list[np.ndarray]) -> list[list[Det]]:
        if self.fast and self.input_wh is not None or self.fast and self.fast_default:
            return self._fast(bgr_images)
        imgs = [Image.fromarray(b[:, :, ::-1]) for b in bgr_images]
        kw = {}
        if self.input_wh:
            kw["size"] = {"height": self.input_wh[1], "width": self.input_wh[0]}
        inp = self.proc(images=imgs, return_tensors="pt", **kw).to(self.device)
        if self.half:
            inp["pixel_values"] = inp["pixel_values"].half()
        out = self.model(**inp)
        if self.half:
            out.logits = out.logits.float(); out.pred_boxes = out.pred_boxes.float()
        sizes = torch.tensor([[im.height, im.width] for im in imgs])
        res = self.proc.post_process_object_detection(out, threshold=self.score_thr, target_sizes=sizes)
        dets = []
        for r in res:
            one = []
            for s, l, b in zip(r["scores"].tolist(), r["labels"].tolist(), r["boxes"].tolist()):
                name = self.id2label[l]
                if name in KEEP:
                    one.append(Det(*b, s, name))
            dets.append(one)
        return dets


def _fast_impl(self, bgr_images):
    import cv2
    w, h = self.fast_size
    a = np.stack([cv2.resize(b, (w, h), interpolation=cv2.INTER_LINEAR)[:, :, ::-1] for b in bgr_images]).astype(np.float32) / 255.0
    x = torch.from_numpy(a).permute(0, 3, 1, 2).contiguous().to(self.device)
    x = x.half() if self.half else x
    out = self.model(pixel_values=x)
    if self.half:
        out.logits = out.logits.float(); out.pred_boxes = out.pred_boxes.float()
    sizes = torch.tensor([[b.shape[0], b.shape[1]] for b in bgr_images])
    res = self.proc.post_process_object_detection(out, threshold=self.score_thr, target_sizes=sizes)
    dets = []
    for r in res:
        one = []
        for sc, lb, bx in zip(r["scores"].tolist(), r["labels"].tolist(), r["boxes"].tolist()):
            nm = self.id2label[lb]
            if nm in KEEP:
                one.append(Det(*bx, sc, nm))
        dets.append(one)
    return dets


HFDetector._fast = torch.inference_mode()(_fast_impl)


def timed(det: HFDetector, imgs: list[np.ndarray], warmup: int = 1) -> tuple[list[list[Det]], float]:
    """Run frame by frame; return detections and mean seconds per frame after warmup."""
    for _ in range(warmup):
        det([imgs[0]])
    out, t0 = [], time.perf_counter()
    for im in imgs:
        out.append(det([im])[0])
    if det.device == "mps":
        torch.mps.synchronize()
    return out, (time.perf_counter() - t0) / len(imgs)
