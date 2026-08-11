"""
tiler.py
--------
Step 2 of the pipeline: slice a large SLD page image into fixed-size
(default 1000x1000) patches so downstream detection can run at full
resolution on huge drawings without memory issues, and without losing the
small symbols/labels that get lost if you just downscale a 10,000px-wide
drawing to fit in memory.

Key design points:

- Overlap between adjacent tiles (default 100px) so a component/symbol
  sitting on a tile boundary isn't cut cleanly in half and missed by the
  detector on both sides.
- Each tile records its (x_offset, y_offset) in the ORIGINAL image, so any
  detections found on a tile can be translated back into full-image
  coordinates later (see annotator.py / coco_export.py).
- Tiles that are entirely blank (pure background, common in the margins of
  engineering drawings) are skipped to save downstream compute.
"""

import os
from typing import List, Dict

import cv2
import numpy as np


def _is_blank_tile(tile: np.ndarray, std_threshold: float = 2.0) -> bool:
    """A tile with almost no pixel variance is just white/blank background."""
    gray = cv2.cvtColor(tile, cv2.COLOR_BGR2GRAY) if tile.ndim == 3 else tile
    return float(gray.std()) < std_threshold


def slice_image(image_path: str, out_dir: str, tile_size: int = 1000,
                 overlap: int = 100, skip_blank: bool = True) -> List[Dict]:
    """Slice a single image into tile_size x tile_size patches with overlap.

    Returns a list of tile metadata dicts:
        {"path", "x_offset", "y_offset", "width", "height", "source_image"}
    """
    os.makedirs(out_dir, exist_ok=True)

    img = cv2.imread(image_path)
    if img is None:
        raise FileNotFoundError(f"Could not read image: {image_path}")

    h, w = img.shape[:2]
    stride = tile_size - overlap
    if stride <= 0:
        raise ValueError("overlap must be smaller than tile_size")

    base_name = os.path.splitext(os.path.basename(image_path))[0]
    tiles = []
    tile_index = 0

    y = 0
    while y < h:
        x = 0
        y_end = min(y + tile_size, h)
        while x < w:
            x_end = min(x + tile_size, w)
            tile = img[y:y_end, x:x_end]

            if skip_blank and _is_blank_tile(tile):
                x += stride
                continue

            tile_index += 1
            tile_name = f"{base_name}_tile_{tile_index:04d}.png"
            tile_path = os.path.join(out_dir, tile_name)
            cv2.imwrite(tile_path, tile)

            tiles.append({
                "path": tile_path,
                "x_offset": x,
                "y_offset": y,
                "width": x_end - x,
                "height": y_end - y,
                "source_image": image_path,
            })

            x += stride
        y += stride

    print(f"[tiler] {base_name}: {w}x{h} -> {len(tiles)} non-blank tile(s) "
          f"({tile_size}x{tile_size}, overlap={overlap})")
    return tiles


def slice_pages(pages: List[Dict], out_dir: str = "output/tiles", tile_size: int = 1000,
                 overlap: int = 100) -> List[Dict]:
    """Slice a list of page dicts (as returned by pdf_extractor.extract_pdf)."""
    all_tiles = []
    for page in pages:
        page_out_dir = os.path.join(out_dir, f"page_{page['page_number']}")
        tiles = slice_image(page["path"], page_out_dir, tile_size, overlap)
        for t in tiles:
            t["page_number"] = page["page_number"]
        all_tiles.extend(tiles)
    return all_tiles


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Slice an image into fixed-size tiles")
    parser.add_argument("image_path", help="Path to input image (a rendered PDF page)")
    parser.add_argument("--out", default="output/tiles", help="Output directory")
    parser.add_argument("--tile-size", type=int, default=1000)
    parser.add_argument("--overlap", type=int, default=100)
    args = parser.parse_args()

    tiles = slice_image(args.image_path, args.out, args.tile_size, args.overlap)
    for t in tiles:
        print(t)
