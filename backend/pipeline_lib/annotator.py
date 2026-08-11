"""
annotator.py
------------
Step 4 of the pipeline: for every tile produced by tiler.py, search for each
symbol template from legend_extractor.py using OpenCV multi-scale template
matching, then translate matches back into full-page coordinates and merge
overlapping detections with non-max suppression.

Why template matching (and not a trained detector) for v1:
- SLD symbols are drawn with a small, fixed vocabulary of shapes (breaker
  box, CT circle, disconnector slash, PT triangle...) that repeat verbatim
  across a drawing, just rotated/scaled slightly between sheets.
- It needs zero labeled training data, which matters since this project's
  whole point is to REDUCE the two-hours-per-image manual Roboflow
  annotation cost, not require an even bigger upfront annotation effort to
  train a model first.
- It is a stepping stone: the auto-generated COCO/JSON output from this
  stage is exactly the format needed to bootstrap a trained detector
  (e.g. YOLO) later, once enough auto+corrected labels exist.

Multi-scale matching handles the fact that a symbol may render at a
slightly different pixel size on different sheets/zoom levels.
"""

import os
from typing import Dict, List

import cv2
import numpy as np

from legend_extractor import TemplateLibrary


def _multi_scale_match(tile_gray: np.ndarray, template_gray: np.ndarray,
                        scales: List[float], threshold: float) -> List[Dict]:
    """Slide `template_gray` over `tile_gray` at several scales, return all
    matches above `threshold` as {"x","y","w","h","score"} in tile-local
    pixel coordinates.
    """
    matches = []
    t_h, t_w = template_gray.shape[:2]

    for scale in scales:
        resized = cv2.resize(template_gray, (max(1, int(t_w * scale)), max(1, int(t_h * scale))))
        rh, rw = resized.shape[:2]
        if rh >= tile_gray.shape[0] or rw >= tile_gray.shape[1]:
            continue  # template larger than tile at this scale, skip

        result = cv2.matchTemplate(tile_gray, resized, cv2.TM_CCOEFF_NORMED)
        locations = np.where(result >= threshold)

        for y, x in zip(*locations):
            matches.append({
                "x": int(x), "y": int(y),
                "w": int(rw), "h": int(rh),
                "score": float(result[y, x]),
            })
    return matches


def _non_max_suppression(boxes: List[Dict], iou_threshold: float = 0.3) -> List[Dict]:
    """Standard greedy NMS to collapse overlapping matches (multi-scale
    matching produces many near-duplicate boxes around a true detection).
    """
    if not boxes:
        return []

    boxes_sorted = sorted(boxes, key=lambda b: b["score"], reverse=True)
    kept = []

    def iou(a, b):
        ax1, ay1, ax2, ay2 = a["x"], a["y"], a["x"] + a["w"], a["y"] + a["h"]
        bx1, by1, bx2, by2 = b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]
        inter_x1, inter_y1 = max(ax1, bx1), max(ay1, by1)
        inter_x2, inter_y2 = min(ax2, bx2), min(ay2, by2)
        inter_area = max(0, inter_x2 - inter_x1) * max(0, inter_y2 - inter_y1)
        area_a = (ax2 - ax1) * (ay2 - ay1)
        area_b = (bx2 - bx1) * (by2 - by1)
        union = area_a + area_b - inter_area
        return inter_area / union if union > 0 else 0

    while boxes_sorted:
        best = boxes_sorted.pop(0)
        kept.append(best)
        boxes_sorted = [b for b in boxes_sorted if iou(best, b) < iou_threshold]

    return kept


def annotate_tile(tile: Dict, library: TemplateLibrary, threshold: float = 0.75,
                   scales: List[float] = None) -> List[Dict]:
    """Run all templates in `library` against a single tile.

    Returns a list of detections in FULL-PAGE coordinates:
        {"class_name", "score", "x", "y", "width", "height", "page_number"}
    """
    scales = scales or [0.8, 0.9, 1.0, 1.1, 1.2]

    tile_img = cv2.imread(tile["path"])
    tile_gray = cv2.cvtColor(tile_img, cv2.COLOR_BGR2GRAY)

    all_matches = []
    for template_entry in library.templates:
        template_img = cv2.imread(template_entry["path"])
        template_gray = cv2.cvtColor(template_img, cv2.COLOR_BGR2GRAY)

        matches = _multi_scale_match(tile_gray, template_gray, scales, threshold)
        for m in matches:
            m["class_name"] = template_entry["class_name"]
        all_matches.extend(matches)

    # NMS per class (don't suppress a breaker detection because it overlaps a CT detection)
    final = []
    for class_name in set(m["class_name"] for m in all_matches):
        class_matches = [m for m in all_matches if m["class_name"] == class_name]
        final.extend(_non_max_suppression(class_matches))

    # translate tile-local -> full page coordinates
    detections = []
    for m in final:
        detections.append({
            "class_name": m["class_name"],
            "score": round(m["score"], 4),
            "x": tile["x_offset"] + m["x"],
            "y": tile["y_offset"] + m["y"],
            "width": m["w"],
            "height": m["h"],
            "page_number": tile.get("page_number", 1),
        })
    return detections


def annotate_tiles(tiles: List[Dict], library: TemplateLibrary, threshold: float = 0.75) -> List[Dict]:
    """Run annotate_tile across every tile, then do a second, page-level NMS
    pass to clean up duplicate detections coming from overlapping tiles
    (recall tiler.py deliberately overlaps tiles so nothing is missed —
    that means real detections near a tile boundary get found twice).
    """
    per_tile_detections = []
    for tile in tiles:
        dets = annotate_tile(tile, library, threshold)
        per_tile_detections.extend(dets)
        if dets:
            print(f"[annotator] {os.path.basename(tile['path'])}: {len(dets)} detection(s)")

    # page-level dedup across overlapping tiles, grouped by page + class
    final = []
    pages = set(d["page_number"] for d in per_tile_detections)
    for page in pages:
        classes = set(d["class_name"] for d in per_tile_detections if d["page_number"] == page)
        for class_name in classes:
            group = [d for d in per_tile_detections
                      if d["page_number"] == page and d["class_name"] == class_name]
            # reuse NMS logic (expects x,y,w,h,score keys matching our detection dict)
            normalized = [{"x": d["x"], "y": d["y"], "w": d["width"], "h": d["height"],
                           "score": d["score"], "_orig": d} for d in group]
            deduped = _non_max_suppression(normalized, iou_threshold=0.4)
            final.extend(d["_orig"] for d in deduped)

    print(f"[annotator] {len(per_tile_detections)} raw detections -> {len(final)} after cross-tile de-dup")
    return final


if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser(description="Auto-annotate tiles using a template library")
    parser.add_argument("tiles_json", help="JSON file listing tiles (as produced by tiler.py / pipeline)")
    parser.add_argument("--library-dir", default="legends", help="Template library directory")
    parser.add_argument("--threshold", type=float, default=0.75)
    parser.add_argument("--out", default="output/detections.json")
    args = parser.parse_args()

    with open(args.tiles_json) as f:
        tiles = json.load(f)

    library = TemplateLibrary(args.library_dir)
    detections = annotate_tiles(tiles, library, args.threshold)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(detections, f, indent=2)
    print(f"Wrote {len(detections)} detections to {args.out}")
