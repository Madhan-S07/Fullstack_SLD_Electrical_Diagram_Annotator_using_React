"""
pdf_extractor.py
----------------
Step 1 of the pipeline: take a user-uploaded PDF (e.g. a single-line diagram /
SLD drawing) and produce high-resolution raster images of every page, ready
for slicing and annotation.

Two extraction strategies are supported:

1. render_pages_as_images()  -> renders each PDF page to a full-resolution
   PNG using pdf2image/poppler. This is the recommended path for SLD/vector
   drawings because it preserves the full page composition (bus bars,
   symbols, labels) exactly as laid out, at a controllable DPI.

2. extract_embedded_images() -> pulls out raster images that are embedded
   inside the PDF (e.g. if the SLD was inserted as a picture rather than
   drawn with vector primitives). Useful as a fallback when a PDF is just a
   wrapper around a scanned/exported image.

Usage:
    from pdf_extractor import extract_pdf

    pages = extract_pdf("scoped_KRT_SLD_with_ICT-5.pdf", out_dir="output/pages")
    # pages -> list of dicts: {"page_number": 1, "path": "output/pages/page_1.png", "width":.., "height":..}
"""

import os
from typing import List, Dict

from pdf2image import convert_from_path
from pypdf import PdfReader


def render_pages_as_images(pdf_path: str, out_dir: str, dpi: int = 300) -> List[Dict]:
    """Render every page of a PDF to a PNG at the given DPI.

    High DPI (300+) matters a lot here: SLD drawings pack a lot of small
    text (breaker IDs, kV labels) into a page, and downstream OpenCV
    template matching / OCR needs that detail preserved.
    """
    os.makedirs(out_dir, exist_ok=True)
    images = convert_from_path(pdf_path, dpi=dpi)

    results = []
    for i, img in enumerate(images, start=1):
        page_path = os.path.join(out_dir, f"page_{i}.png")
        img.save(page_path, "PNG")
        results.append({
            "page_number": i,
            "path": page_path,
            "width": img.width,
            "height": img.height,
            "dpi": dpi,
        })
    return results


def extract_embedded_images(pdf_path: str, out_dir: str) -> List[Dict]:
    """Pull raster images embedded directly inside PDF page objects.

    Falls back gracefully to an empty list if a page has no embedded images
    (this is normal/expected for vector-drawn SLDs).
    """
    os.makedirs(out_dir, exist_ok=True)
    reader = PdfReader(pdf_path)

    results = []
    for page_number, page in enumerate(reader.pages, start=1):
        try:
            images = page.images
        except Exception:
            images = []

        for img_index, img in enumerate(images, start=1):
            out_name = f"page_{page_number}_embedded_{img_index}{os.path.splitext(img.name)[-1] or '.png'}"
            out_path = os.path.join(out_dir, out_name)
            with open(out_path, "wb") as f:
                f.write(img.data)
            results.append({
                "page_number": page_number,
                "path": out_path,
                "source": "embedded",
            })
    return results


def extract_pdf(pdf_path: str, out_dir: str = "output/pages", dpi: int = 300,
                 also_try_embedded: bool = True) -> List[Dict]:
    """Convenience wrapper: render full pages, and optionally also try to
    pull any embedded raster images (useful when you're not sure whether
    the PDF is vector-drawn or a wrapped scan/export).
    """
    pages = render_pages_as_images(pdf_path, out_dir, dpi=dpi)

    if also_try_embedded:
        embedded_dir = os.path.join(out_dir, "embedded")
        embedded = extract_embedded_images(pdf_path, embedded_dir)
        if embedded:
            print(f"[pdf_extractor] Found {len(embedded)} embedded raster image(s) "
                  f"in addition to {len(pages)} rendered page(s).")

    return pages


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Extract page images from a PDF")
    parser.add_argument("pdf_path", help="Path to input PDF")
    parser.add_argument("--out", default="output/pages", help="Output directory")
    parser.add_argument("--dpi", type=int, default=300, help="Render DPI")
    args = parser.parse_args()

    pages = extract_pdf(args.pdf_path, args.out, args.dpi)
    for p in pages:
        print(p)
