"""
legend_extractor.py
-------------------
Step 3 of the pipeline: build a library of "template" symbols (circuit
breaker box, CT circle, disconnector slash, PT triangle, bus-PT winding
symbol, etc.) that the auto-annotator will search for inside each tile.

Two ways to build the template library:

1. from_legend_region() - if the drawing has a legend/key box (common in
   engineering SLDs), crop that region once and let the user (or a simple
   contour-based splitter) chop it into individual symbol templates.

2. from_manual_crops() - simplest and most robust in practice: the user
   supplies a handful of small crops of each recurring symbol (one crop per
   symbol type is enough), taken directly from the drawing itself. This
   sidesteps legend-detection entirely and is what we recommend to start
   with, since SLD legends are not standardized across drawings.

Each template is stored as a small PNG plus a JSON sidecar describing the
component class name, so the annotator can label detections with meaningful
names (e.g. "circuit_breaker", "current_transformer", "disconnector",
"potential_transformer") instead of just "symbol_1".
"""

import json
import os
from typing import Dict, List

import cv2
import numpy as np


class TemplateLibrary:
    """A named collection of symbol templates used for matching."""

    def __init__(self, library_dir: str):
        self.library_dir = library_dir
        os.makedirs(library_dir, exist_ok=True)
        self.index_path = os.path.join(library_dir, "index.json")
        self.templates: List[Dict] = self._load_index()

    def _load_index(self) -> List[Dict]:
        if os.path.exists(self.index_path):
            with open(self.index_path) as f:
                return json.load(f)
        return []

    def _save_index(self):
        with open(self.index_path, "w") as f:
            json.dump(self.templates, f, indent=2)

    def add_template(self, image_crop: np.ndarray, class_name: str,
                      notes: str = "") -> Dict:
        """Register a new symbol template (e.g. a crop of a circuit-breaker box)."""
        existing = [t for t in self.templates if t["class_name"] == class_name]
        variant = len(existing) + 1
        file_name = f"{class_name}_{variant}.png"
        file_path = os.path.join(self.library_dir, file_name)
        cv2.imwrite(file_path, image_crop)

        entry = {
            "class_name": class_name,
            "path": file_path,
            "width": image_crop.shape[1],
            "height": image_crop.shape[0],
            "notes": notes,
        }
        self.templates.append(entry)
        self._save_index()
        return entry

    def add_template_from_file(self, crop_path: str, class_name: str, notes: str = "") -> Dict:
        crop = cv2.imread(crop_path)
        if crop is None:
            raise FileNotFoundError(f"Could not read template crop: {crop_path}")
        return self.add_template(crop, class_name, notes)

    def list_classes(self) -> List[str]:
        return sorted(set(t["class_name"] for t in self.templates))


def from_manual_crops(crops_dir: str, library_dir: str) -> TemplateLibrary:
    """Build a template library from a folder of manually cropped symbol
    images. Expected naming convention: `<class_name>__<anything>.png`,
    e.g. `circuit_breaker__box1.png`, `disconnector__slash1.png`.

    This is the recommended starting point: open one tile in any image
    viewer, crop out one clean example of each recurring symbol, and drop
    the crops in `crops_dir` with this naming convention.
    """
    library = TemplateLibrary(library_dir)
    for fname in sorted(os.listdir(crops_dir)):
        if not fname.lower().endswith((".png", ".jpg", ".jpeg")):
            continue
        class_name = fname.split("__")[0]
        library.add_template_from_file(os.path.join(crops_dir, fname), class_name)
    return library


def from_legend_region(page_image_path: str, legend_bbox: Dict, library_dir: str,
                        min_symbol_area: int = 150) -> TemplateLibrary:
    """Crop a legend/key box from the page and auto-split it into individual
    symbol templates using contour detection. Falls back to manual naming
    (`legend_symbol_1`, `legend_symbol_2`, ...) since legend text labels
    vary too much to reliably OCR/name automatically -- rename the output
    PNGs afterwards to meaningful class names, then re-load with
    TemplateLibrary(library_dir).

    legend_bbox: {"x": int, "y": int, "width": int, "height": int}
    """
    img = cv2.imread(page_image_path)
    if img is None:
        raise FileNotFoundError(f"Could not read image: {page_image_path}")

    x, y, w, h = legend_bbox["x"], legend_bbox["y"], legend_bbox["width"], legend_bbox["height"]
    legend_crop = img[y:y + h, x:x + w]

    gray = cv2.cvtColor(legend_crop, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, 240, 255, cv2.THRESH_BINARY_INV)
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    library = TemplateLibrary(library_dir)
    count = 0
    for c in contours:
        area = cv2.contourArea(c)
        if area < min_symbol_area:
            continue
        bx, by, bw, bh = cv2.boundingRect(c)
        symbol_crop = legend_crop[by:by + bh, bx:bx + bw]
        count += 1
        library.add_template(symbol_crop, class_name=f"legend_symbol_{count}",
                              notes="auto-split from legend region; rename class_name in index.json")

    print(f"[legend_extractor] Auto-split {count} candidate symbol(s) from legend region. "
          f"Review {library.index_path} and rename class_name fields to meaningful labels.")
    return library


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Build a symbol template library")
    parser.add_argument("mode", choices=["manual", "legend"])
    parser.add_argument("--crops-dir", help="For 'manual' mode: folder of cropped symbol images")
    parser.add_argument("--page-image", help="For 'legend' mode: full page image path")
    parser.add_argument("--legend-x", type=int)
    parser.add_argument("--legend-y", type=int)
    parser.add_argument("--legend-w", type=int)
    parser.add_argument("--legend-h", type=int)
    parser.add_argument("--library-dir", default="legends", help="Output template library dir")
    args = parser.parse_args()

    if args.mode == "manual":
        lib = from_manual_crops(args.crops_dir, args.library_dir)
    else:
        bbox = {"x": args.legend_x, "y": args.legend_y, "width": args.legend_w, "height": args.legend_h}
        lib = from_legend_region(args.page_image, bbox, args.library_dir)

    print("Classes in library:", lib.list_classes())
