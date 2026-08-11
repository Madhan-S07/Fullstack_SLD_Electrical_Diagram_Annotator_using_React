"""
visualize.py
------------
Draws detected bounding boxes + class labels back onto the full page image,
so you can visually sanity-check auto-annotation quality before trusting
the exported COCO/JSON (this is the fast feedback loop that replaces
eyeballing everything by hand in Roboflow).
"""

import os
from typing import Dict, List

import cv2
import numpy as np

_PALETTE = [
    (66, 133, 244), (219, 68, 55), (244, 180, 0), (15, 157, 88),
    (171, 71, 188), (255, 112, 67), (0, 172, 193), (124, 179, 66),
]


def _color_for_class(class_name: str, class_list: List[str]):
    idx = class_list.index(class_name) % len(_PALETTE)
    return _PALETTE[idx]


def draw_detections(detections: List[Dict], pages: List[Dict], out_dir: str) -> List[str]:
    os.makedirs(out_dir, exist_ok=True)
    class_list = sorted(set(d["class_name"] for d in detections))

    preview_paths = []
    for page in pages:
        img = cv2.imread(page["path"])
        if img is None:
            continue

        page_detections = [d for d in detections if d["page_number"] == page["page_number"]]
        for d in page_detections:
            color = _color_for_class(d["class_name"], class_list)
            x, y, w, h = d["x"], d["y"], d["width"], d["height"]
            cv2.rectangle(img, (x, y), (x + w, y + h), color, 2)
            label = f"{d['class_name']} {d['score']:.2f}"
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(img, (x, y - th - 6), (x + tw + 4, y), color, -1)
            cv2.putText(img, label, (x + 2, y - 4), cv2.FONT_HERSHEY_SIMPLEX,
                        0.5, (255, 255, 255), 1, cv2.LINE_AA)

        out_path = os.path.join(out_dir, f"preview_page_{page['page_number']}.png")
        cv2.imwrite(out_path, img)
        preview_paths.append(out_path)

    return preview_paths


def previews_to_pdf(preview_paths: List[str], out_pdf_path: str) -> str:
    """Combine the annotated preview PNGs (one per page) into a single PDF,
    in the same page order as the original drawing -- the "same PDF but with
    bounding boxes drawn on it" deliverable.
    """
    from PIL import Image

    if not preview_paths:
        raise ValueError("No preview images to combine into a PDF.")

    images = [Image.open(p).convert("RGB") for p in preview_paths]
    os.makedirs(os.path.dirname(out_pdf_path) or ".", exist_ok=True)
    first, rest = images[0], images[1:]
    first.save(out_pdf_path, save_all=True, append_images=rest)
    return out_pdf_path
