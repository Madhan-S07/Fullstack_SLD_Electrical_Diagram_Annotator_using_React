"""
coco_export.py
--------------
Step 5 of the pipeline: convert the detections produced by annotator.py into
industry-standard annotation formats so they can be downloaded and dropped
straight into existing tooling / training pipelines:

- COCO JSON (images / annotations / categories) - the format most object
  detection training frameworks (Detectron2, MMDetection, Ultralytics via
  converter, etc.) expect, and also what Roboflow itself can import.
- A simpler flat JSON (one entry per detection) for quick inspection or for
  teams that just want the raw boxes without COCO's nested structure.

This is the final hand-off point of the pipeline: everything upstream
(pdf_extractor -> tiler -> legend_extractor -> annotator) exists to produce
good input for this step.
"""

import json
import os
from datetime import datetime, timezone
from typing import Dict, List


def _build_categories(detections: List[Dict]) -> List[Dict]:
    class_names = sorted(set(d["class_name"] for d in detections))
    return [{"id": i + 1, "name": name, "supercategory": "component"}
            for i, name in enumerate(class_names)]


def to_coco(detections: List[Dict], pages: List[Dict], out_path: str) -> Dict:
    """Build and write a COCO-format annotation file.

    `pages` must be the page metadata list from pdf_extractor.extract_pdf
    (needs page_number/path/width/height) so COCO's required "images"
    section can be populated correctly.
    """
    categories = _build_categories(detections)
    category_id_by_name = {c["name"]: c["id"] for c in categories}

    images = []
    page_number_to_image_id = {}
    for i, page in enumerate(pages, start=1):
        page_number_to_image_id[page["page_number"]] = i
        images.append({
            "id": i,
            "file_name": os.path.basename(page["path"]),
            "width": page["width"],
            "height": page["height"],
        })

    annotations = []
    for ann_id, d in enumerate(detections, start=1):
        image_id = page_number_to_image_id.get(d["page_number"], d["page_number"])
        annotations.append({
            "id": ann_id,
            "image_id": image_id,
            "category_id": category_id_by_name[d["class_name"]],
            "bbox": [d["x"], d["y"], d["width"], d["height"]],  # COCO: [x,y,w,h]
            "area": d["width"] * d["height"],
            "iscrowd": 0,
            "score": d.get("score"),
        })

    coco = {
        "info": {
            "description": "Auto-generated SLD component annotations",
            "date_created": datetime.now(timezone.utc).isoformat(),
        },
        "images": images,
        "annotations": annotations,
        "categories": categories,
    }

    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(coco, f, indent=2)

    print(f"[coco_export] Wrote COCO annotations: {len(images)} image(s), "
          f"{len(annotations)} annotation(s), {len(categories)} categor(y/ies) -> {out_path}")
    return coco


def to_flat_json(detections: List[Dict], out_path: str) -> List[Dict]:
    """Write a simple flat JSON list, one entry per detection. Easier to
    skim/diff than COCO for quick QA before importing elsewhere.
    """
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(detections, f, indent=2)
    print(f"[coco_export] Wrote flat JSON: {len(detections)} detection(s) -> {out_path}")
    return detections


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Export detections to COCO/JSON")
    parser.add_argument("detections_json", help="Path to detections.json (from annotator.py)")
    parser.add_argument("pages_json", help="Path to pages.json (page metadata from pdf_extractor)")
    parser.add_argument("--format", choices=["coco", "flat", "both"], default="both")
    parser.add_argument("--out-dir", default="output")
    args = parser.parse_args()

    with open(args.detections_json) as f:
        detections = json.load(f)
    with open(args.pages_json) as f:
        pages = json.load(f)

    if args.format in ("coco", "both"):
        to_coco(detections, pages, os.path.join(args.out_dir, "annotations_coco.json"))
    if args.format in ("flat", "both"):
        to_flat_json(detections, os.path.join(args.out_dir, "annotations_flat.json"))
