"""
Pretrained (COCO) vs fine-tuned (VisDrone) person detection on drone-view images.

The two models use different class lists, so their mAP can't be compared directly.
Instead, both run on the same VisDrone validation images and we measure:
  - recall: % of real people (VisDrone classes 0 "pedestrian" and 1 "people") found,
  - recall on small people (smaller than 32x32 px, the usual "small object" cutoff),
  - precision: % of the model's person detections that matched a real person.
A detection counts as finding a person if its box overlaps that person's
labelled box with IoU >= 0.5 (each real person can be matched only once).

Also saves a few side-by-side images (left: pretrained, right: fine-tuned).

Run on the PC from C:\\garv\\vision:  python compare_visdrone.py
Results: results\\visdrone_compare\\visdrone_compare.md and the side-by-side images.
"""

import random
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

ROOT = Path(r"C:\garv\vision")
IMAGES = ROOT / "datasets" / "VisDrone" / "images" / "val"
LABELS = ROOT / "datasets" / "VisDrone" / "labels" / "val"
OUT_DIR = ROOT / "results" / "visdrone_compare"

N_IMAGES = 100    # validation images to test (random but fixed sample)
N_SAMPLES = 5     # side-by-side images to save
IOU_MATCH = 0.5   # overlap needed to count a detection as a found person
CONF = 0.25       # detection confidence threshold (Ultralytics' default)
SMALL_PX = 32     # "small" person: box area under 32 x 32 pixels
IMGSZ = 640
DEVICE = 0

# (label, weights, which classes count as "person" for that model)
MODELS = [
    ("pretrained (COCO)", "yolo26n.pt", [0]),
    ("fine-tuned (VisDrone)", str(ROOT / "runs" / "detect" / "visdrone_n" / "weights" / "best.pt"), [0, 1]),
]


def load_people(label_path, w, h):
    """Real people in one image, as pixel boxes [x1, y1, x2, y2]."""
    boxes = []
    if label_path.exists():
        for line in label_path.read_text().splitlines():
            parts = line.split()
            if len(parts) < 5 or int(parts[0]) not in (0, 1):
                continue
            cx, cy, bw, bh = map(float, parts[1:5])  # YOLO format, normalized
            boxes.append([(cx - bw / 2) * w, (cy - bh / 2) * h,
                          (cx + bw / 2) * w, (cy + bh / 2) * h])
    return np.array(boxes, dtype=float).reshape(-1, 4)


def iou_matrix(a, b):
    """IoU between every box in a (N, 4) and every box in b (M, 4)."""
    x1 = np.maximum(a[:, None, 0], b[None, :, 0])
    y1 = np.maximum(a[:, None, 1], b[None, :, 1])
    x2 = np.minimum(a[:, None, 2], b[None, :, 2])
    y2 = np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x2 - x1, 0, None) * np.clip(y2 - y1, 0, None)
    area_a = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    area_b = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (area_a[:, None] + area_b[None, :] - inter + 1e-9)


def match(pred, conf, gt):
    """Greedy one-to-one matching, highest-confidence detections first.
    Returns a boolean array: which real people were found."""
    found = np.zeros(len(gt), dtype=bool)
    if len(pred) == 0 or len(gt) == 0:
        return found
    ious = iou_matrix(pred[np.argsort(-conf)], gt)
    for row in ious:
        row = np.where(found, -1.0, row)
        j = int(row.argmax())
        if row[j] >= IOU_MATCH:
            found[j] = True
    return found


def main():
    images = sorted(IMAGES.glob("*.jpg"))
    if not images:
        raise FileNotFoundError(f"No images in {IMAGES}. Check where VisDrone was saved (run: yolo settings).")
    random.seed(0)
    images = random.sample(images, min(N_IMAGES, len(images)))
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    stats = {}
    plots = {}
    for label, weights, classes in MODELS:
        model = YOLO(weights)
        s = dict(gt=0, gt_small=0, found=0, found_small=0, preds=0)
        plots[label] = []
        for k, img_path in enumerate(images):
            r = model.predict(str(img_path), imgsz=IMGSZ, device=DEVICE, conf=CONF,
                              classes=classes, max_det=400, verbose=False)[0]
            h, w = r.orig_shape
            gt = load_people(LABELS / (img_path.stem + ".txt"), w, h)
            pred = r.boxes.xyxy.cpu().numpy()
            conf = r.boxes.conf.cpu().numpy()

            found = match(pred, conf, gt)
            small = (gt[:, 2] - gt[:, 0]) * (gt[:, 3] - gt[:, 1]) < SMALL_PX ** 2

            s["gt"] += len(gt)
            s["gt_small"] += int(small.sum())
            s["found"] += int(found.sum())
            s["found_small"] += int((found & small).sum())
            s["preds"] += len(pred)

            if k < N_SAMPLES:
                plots[label].append(r.plot(line_width=1, labels=False))
        stats[label] = s
        print(f"{label}: found {s['found']}/{s['gt']} people")

    # Side-by-side images: left pretrained, right fine-tuned
    left, right = MODELS[0][0], MODELS[1][0]
    for k in range(min(N_SAMPLES, len(images))):
        a, b = plots[left][k].copy(), plots[right][k].copy()
        cv2.putText(a, left, (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 255), 3)
        cv2.putText(b, right, (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 255), 3)
        cv2.imwrite(str(OUT_DIR / f"side_by_side_{k + 1}.jpg"), cv2.hconcat([a, b]))

    def pct(n, d):
        return f"{100 * n / d:.1f}%" if d else "n/a"

    lines = [
        "# Pretrained vs fine-tuned: people in drone-view images",
        "",
        f"{len(images)} VisDrone validation images (random, seed 0). imgsz {IMGSZ}, conf {CONF}, "
        f"match at IoU >= {IOU_MATCH}. People = VisDrone 'pedestrian' + 'people'. "
        f"Small = box under {SMALL_PX}x{SMALL_PX} px.",
        "",
        "| Model | People found (recall) | Small people found | Precision | Real people | Small | Detections |",
        "|---|---|---|---|---|---|---|",
    ]
    for label, _, _ in MODELS:
        s = stats[label]
        lines.append(
            f"| {label} | {pct(s['found'], s['gt'])} | {pct(s['found_small'], s['gt_small'])} | "
            f"{pct(s['found'], s['preds'])} | {s['gt']} | {s['gt_small']} | {s['preds']} |"
        )
    out = OUT_DIR / "visdrone_compare.md"
    out.write_text("\n".join(lines) + "\n")
    print("\n" + "\n".join(lines))
    print(f"\nSaved {out} and {min(N_SAMPLES, len(images))} side-by-side images in {OUT_DIR}")


if __name__ == "__main__":
    main()
