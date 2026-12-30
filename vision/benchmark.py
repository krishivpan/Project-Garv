"""
Speed benchmark for the Project Garv vision pipeline.

Two parts:
  1. Main table: three pipelines (detection, detection + tracking, pose + tracking)
     at two image sizes, on the Apple GPU (MPS) and on the CPU.
  2. Tracker comparison: detection + tracking at 640 px on MPS with different
     tracker settings, to find where the tracker's time goes.

What is timed: reading each video frame plus the model (and tracker) on it.
What is NOT timed: drawing overlays, writing video or CSV. This measures the AI.
The first WARMUP frames are skipped, because the first frames are slow while
the model loads onto the device.

Usage:
  python benchmark.py             # full run: main table + tracker comparison (overwrites the file)
  python benchmark.py --trackers  # tracker comparison only, appended to the existing file

Results are printed and saved to vision/results/speed_table.md.
"""

import sys
import time
from pathlib import Path
from statistics import mean

import yaml  # PyYAML, installed with ultralytics
from ultralytics import YOLO

VISION = Path("/Users/krishivpanchal/Desktop/Project-Garv/vision")
VIDEO = str(VISION / "test_footage.mp4")
TRACKER = VISION / "custom_botsort.yaml"
OUT = VISION / "results" / "speed_table.md"
VARIANT_DIR = VISION / "results" / "tracker_variants"  # generated configs, safe to delete

WARMUP = 10    # frames skipped before timing starts
FRAMES = 200   # frames timed after warm-up (fewer if the clip is shorter)

# Main table: (label, weights file, use tracker?)
PIPELINES = [
    ("detect", "yolo26n.pt", False),
    ("detect + track", "yolo26n.pt", True),
    ("pose + track", "yolo26n-pose.pt", True),
]
IMAGE_SIZES = [640, 320]
DEVICES = ["mps", "cpu"]


def make_variant(name, **changes):
    """Copy custom_botsort.yaml with some settings changed; return the new file's path."""
    cfg = yaml.safe_load(TRACKER.read_text())
    cfg.update(changes)
    VARIANT_DIR.mkdir(parents=True, exist_ok=True)
    path = VARIANT_DIR / f"{name}.yaml"
    path.write_text(yaml.safe_dump(cfg, sort_keys=False))
    return str(path)


def tracker_variants():
    """Tracker settings to compare: (label, tracker config path)."""
    return [
        ("BoT-SORT custom (GMC sparseOptFlow + ReID)", str(TRACKER)),
        ("BoT-SORT custom, GMC off", make_variant("botsort_no_gmc", gmc_method="none")),
        ("BoT-SORT custom, GMC off, ReID off",
         make_variant("botsort_no_gmc_no_reid", gmc_method="none", with_reid=False)),
        ("ByteTrack (Ultralytics default)", "bytetrack.yaml"),
    ]


def run(weights, tracker, imgsz, device):
    """Return (fps, ms_per_frame, avg_inference_ms, frames_timed) for one setup.

    tracker=None runs detection only; otherwise it's a tracker config path.
    """
    model = YOLO(weights)  # fresh model each run, so tracker state never carries over
    kwargs = dict(source=VIDEO, stream=True, imgsz=imgsz, device=device,
                  classes=[0], verbose=False)
    results = model.track(tracker=tracker, **kwargs) if tracker else model.predict(**kwargs)

    start = None
    timed = 0
    inference_ms = []

    for n, result in enumerate(results):
        if n == WARMUP - 1:
            start = time.perf_counter()        # clock starts once warm-up is done
        elif n >= WARMUP:
            timed += 1
            inference_ms.append(result.speed["inference"])  # Ultralytics' own figure
            if timed == FRAMES:
                break

    if timed == 0:
        raise RuntimeError(f"Clip is too short: need more than {WARMUP} frames.")

    elapsed = time.perf_counter() - start
    fps = timed / elapsed
    return fps, 1000 / fps, mean(inference_ms), timed


def main_table():
    rows = []
    for label, weights, use_tracker in PIPELINES:
        for imgsz in IMAGE_SIZES:
            for device in DEVICES:
                print(f"Running {label}, {imgsz}px, {device} ...", flush=True)
                tracker = str(TRACKER) if use_tracker else None
                fps, ms, infer, timed = run(weights, tracker, imgsz, device)
                rows.append((label, weights, imgsz, device, fps, ms, infer, timed))
                print(f"  {fps:.1f} FPS ({ms:.1f} ms/frame, model alone {infer:.1f} ms)")

    lines = [
        "# Vision pipeline speed (MacBook Pro M2)",
        "",
        f"Clip: `{Path(VIDEO).name}`. Warm-up {WARMUP} frames skipped. "
        "Timing includes reading frames and the model/tracker; drawing is excluded.",
        "",
        "| Pipeline | Model | imgsz | Device | FPS | ms/frame | Model alone (ms) | Frames timed |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for label, weights, imgsz, device, fps, ms, infer, timed in rows:
        lines.append(f"| {label} | {weights} | {imgsz} | {device} | {fps:.1f} | {ms:.1f} | {infer:.1f} | {timed} |")
    lines += ["", "Target from the handoff doc: about 10-15 updates per second for pose + track."]
    return lines


def tracker_table():
    weights, imgsz, device = "yolo26n.pt", 640, "mps"
    rows = []
    for label, tracker in tracker_variants():
        print(f"Running tracker: {label} ...", flush=True)
        fps, ms, infer, timed = run(weights, tracker, imgsz, device)
        rows.append((label, fps, ms, infer, timed))
        print(f"  {fps:.1f} FPS ({ms:.1f} ms/frame)")

    lines = [
        "",
        "## Tracker comparison",
        "",
        f"Detection + tracking, `{weights}`, imgsz {imgsz}, {device}. Same clip and timing method as above.",
        "",
        "| Tracker settings | FPS | ms/frame | Model alone (ms) | Frames timed |",
        "|---|---|---|---|---|",
    ]
    for label, fps, ms, infer, timed in rows:
        lines.append(f"| {label} | {fps:.1f} | {ms:.1f} | {infer:.1f} | {timed} |")
    return lines


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)

    if "--trackers" in sys.argv:
        lines = tracker_table()
        existing = OUT.read_text() if OUT.exists() else ""
        OUT.write_text(existing + "\n".join(lines) + "\n")
    else:
        lines = main_table() + tracker_table()
        OUT.write_text("\n".join(lines) + "\n")

    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()