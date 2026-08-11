"""
pipeline.py
-----------
End-to-end orchestrator: PDF in -> COCO/JSON annotations out.

    python pipeline.py path/to/drawing.pdf --library-dir legends --out-dir output

Requires a template library already built via legend_extractor.py (run that
once per symbol set / drawing style; it doesn't need to be redone for every
new PDF that uses the same symbol conventions).
"""

import argparse
import json
import os

from pdf_extractor import extract_pdf
from tiler import slice_pages
from legend_extractor import TemplateLibrary
from annotator import annotate_tiles
from coco_export import to_coco, to_flat_json
from visualize import draw_detections, previews_to_pdf


def run_pipeline(pdf_path: str, library_dir: str, out_dir: str = "output",
                  dpi: int = 300, tile_size: int = 1000, overlap: int = 100,
                  match_threshold: float = 0.75):
    print(f"=== Step 1/5: Extracting pages from {pdf_path} ===")
    pages = extract_pdf(pdf_path, out_dir=os.path.join(out_dir, "pages"), dpi=dpi)
    with open(os.path.join(out_dir, "pages.json"), "w") as f:
        json.dump(pages, f, indent=2)

    print(f"\n=== Step 2/5: Slicing {len(pages)} page(s) into {tile_size}x{tile_size} tiles ===")
    tiles = slice_pages(pages, out_dir=os.path.join(out_dir, "tiles"),
                         tile_size=tile_size, overlap=overlap)
    with open(os.path.join(out_dir, "tiles.json"), "w") as f:
        json.dump(tiles, f, indent=2)

    print(f"\n=== Step 3/5: Loading symbol template library from {library_dir} ===")
    library = TemplateLibrary(library_dir)
    if not library.templates:
        raise RuntimeError(
            f"No templates found in '{library_dir}'. Build a template library first, e.g.:\n"
            f"  python legend_extractor.py manual --crops-dir my_crops --library-dir {library_dir}"
        )
    print(f"Loaded {len(library.templates)} template(s) across classes: {library.list_classes()}")

    print(f"\n=== Step 4/5: Auto-annotating {len(tiles)} tile(s) ===")
    detections = annotate_tiles(tiles, library, threshold=match_threshold)
    with open(os.path.join(out_dir, "detections.json"), "w") as f:
        json.dump(detections, f, indent=2)

    print(f"\n=== Step 5/5: Exporting annotations ===")
    to_coco(detections, pages, os.path.join(out_dir, "annotations_coco.json"))
    to_flat_json(detections, os.path.join(out_dir, "annotations_flat.json"))

    print(f"\n=== Generating visual QA preview(s) ===")
    preview_paths = draw_detections(detections, pages, os.path.join(out_dir, "previews"))
    for p in preview_paths:
        print(f"  preview: {p}")

    annotated_pdf_path = None
    if preview_paths:
        pdf_name = os.path.splitext(os.path.basename(pdf_path))[0]
        annotated_pdf_path = os.path.join(out_dir, f"{pdf_name}_annotated.pdf")
        previews_to_pdf(preview_paths, annotated_pdf_path)
        print(f"  annotated PDF: {annotated_pdf_path}")

    print(f"\nDone. {len(detections)} component(s) detected across {len(pages)} page(s).")
    return {
        "pages": pages,
        "tiles": tiles,
        "detections": detections,
        "preview_paths": preview_paths,
        "annotated_pdf_path": annotated_pdf_path,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the full SLD auto-annotation pipeline")
    parser.add_argument("pdf_path", help="Path to input PDF")
    parser.add_argument("--library-dir", default="legends", help="Symbol template library dir")
    parser.add_argument("--out-dir", default="output", help="Output directory")
    parser.add_argument("--dpi", type=int, default=300)
    parser.add_argument("--tile-size", type=int, default=1000)
    parser.add_argument("--overlap", type=int, default=100)
    parser.add_argument("--threshold", type=float, default=0.75, help="Template match confidence threshold")
    args = parser.parse_args()

    run_pipeline(args.pdf_path, args.library_dir, args.out_dir,
                 args.dpi, args.tile_size, args.overlap, args.threshold)
