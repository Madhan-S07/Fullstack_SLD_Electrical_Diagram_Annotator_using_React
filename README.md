# SLD Auto-Annotator

Automatically detect and label electrical component symbols (circuit breakers, transformers, isolators, current transformers, etc.) in single-line diagram (SLD) PDFs using computer vision template matching — no manual labeling, no ML training data required.

Crop **one clean example** of a symbol from your drawing, and the tool finds every other instance of that same symbol across the entire page.

![status](https://img.shields.io/badge/status-active-brightgreen) ![python](https://img.shields.io/badge/python-3.10%2B-blue) ![react](https://img.shields.io/badge/react-18-61dafb)

---

## Features

- **Multi-scale template matching** (OpenCV) — searches for symbol patterns at multiple sizes to handle minor scale variation
- **Tiled processing** — slices large, high-resolution engineering drawings into overlapping tiles so nothing near a tile edge gets missed
- **Cross-tile de-duplication** — merges duplicate detections found in overlapping tile regions
- **COCO + flat JSON export** — annotations in industry-standard COCO format (importable into Roboflow, Detectron2, YOLO training pipelines) plus a simple flat JSON for quick inspection
- **Annotated PDF output** — your original drawing, with detection boxes and confidence scores burned in, for visual QA
- **Three ways to use it**: command line, desktop GUI (Tkinter), or full web app (FastAPI + React)

---

## Project structure

```
.
├── src/                        # Core CLI pipeline + desktop apps
│   ├── pdf_extractor.py        # Renders PDF pages to images (via Poppler)
│   ├── tiler.py                # Slices large pages into overlapping tiles
│   ├── legend_extractor.py     # Builds a template library from cropped symbol examples
│   ├── annotator.py            # Multi-scale template matching + NMS
│   ├── coco_export.py          # COCO / flat JSON export
│   ├── visualize.py            # Draws detection boxes, exports annotated PDF
│   ├── pipeline.py             # End-to-end orchestrator (CLI entry point)
│   ├── gui_app.py              # Simple Tkinter GUI: pick a PDF, run, get a zip
│   └── symbol_studio.py        # Full Tkinter GUI: crop symbols on-canvas + run pipeline
│
├── fullstack/                  # Web app version (same pipeline, browser UI)
│   ├── backend/                # FastAPI REST API wrapping the pipeline
│   │   ├── app.py
│   │   ├── pipeline_lib/       # Copy of the core pipeline modules
│   │   └── requirements.txt
│   └── frontend/               # React (Vite) single-page app
│       └── src/
│           ├── App.jsx
│           ├── api.js
│           └── components/     # PdfCropper, CropsList, RunPanel
│
├── legends/                     # Template library (built from your crops)
├── my_crops/                    # Your cropped symbol examples live here
├── requirements.txt
└── README.md
```

---

## How it works

1. **Render** — the PDF is rendered to a high-resolution PNG per page (via Poppler)
2. **Crop templates** — you crop one clean example of each symbol type you want detected; each crop is saved as `<class_name>__<n>.png`
3. **Build library** — crops are organized into a template library, one entry per component class
4. **Tile** — each page is sliced into overlapping tiles (default 1000×1000 px, 100 px overlap) so detection isn't limited by memory or missed at boundaries
5. **Match** — every tile is searched against every template at multiple scales using OpenCV's normalized cross-correlation template matching
6. **De-duplicate** — overlapping detections (from tile overlap or near-duplicate matches) are merged via non-max suppression
7. **Export** — results are written as COCO JSON, flat JSON, preview images with boxes drawn, and an annotated PDF

> **Note on accuracy:** this uses classic template matching, not a trained neural network. It has no semantic understanding of what a symbol *is* — it matches pixel patterns. Accuracy depends heavily on how clean and representative your crops are, and it will do best with several template variants per class (different rotations/sizes as they appear on the drawing). For production-grade accuracy at scale, the COCO export from this tool is a natural starting point for training a proper object detector (YOLO, Detectron2, etc.).

---

## Getting started

### Prerequisites

- **Python 3.10+**
- **Poppler** (required by `pdf2image` to render PDF pages)
  - Windows: download from [oschwartz10612/poppler-windows releases](https://github.com/oschwartz10612/poppler-windows/releases/), extract, and add the `Library\bin` folder to your PATH
  - macOS: `brew install poppler`
  - Linux: `sudo apt-get install poppler-utils`
- **Node.js 18+** (only needed for the web app frontend)

### Option 1 — Desktop GUI (recommended for most users)

```bash
cd src
pip install -r ../requirements.txt
python symbol_studio.py
```

1. Click **Select PDF**, choose your drawing
2. Drag a box around a clean example of each symbol type, name it when prompted
3. Click **Build Library & Run Full Pipeline**
4. Grab your results — zipped output bundle and annotated PDF — from the buttons that appear

### Option 2 — Command line

```bash
cd src
pip install -r ../requirements.txt

# 1. Build a template library from crops in my_crops/
python legend_extractor.py manual --crops-dir ../my_crops --library-dir ../legends

# 2. Run the pipeline
python pipeline.py path/to/your_drawing.pdf --library-dir ../legends --out-dir ../output
```

Useful flags: `--dpi 300`, `--tile-size 1000 --overlap 100`, `--threshold 0.75`

### Option 3 — Full web app (FastAPI + React)

```bash
# Terminal 1 — backend
cd fullstack/backend
pip install -r requirements.txt
uvicorn app:app --reload --port 8000

# Terminal 2 — frontend
cd fullstack/frontend
npm install
npm run dev
```

Open **http://localhost:5173** — upload a PDF, crop symbols in the browser, and run the pipeline from a web UI. See [`fullstack/README.md`](fullstack/README.md) for architecture details and production notes.

---

## Output

Every run produces:

| File | Description |
|---|---|
| `pages/` | Rendered PDF pages as PNGs |
| `tiles/` | Sliced tile images used for matching |
| `detections.json` | Raw detection list |
| `annotations_coco.json` | COCO-format annotations (importable into Roboflow, Detectron2, etc.) |
| `annotations_flat.json` | Flat JSON for quick inspection |
| `previews/` | Page images with detection boxes drawn, for visual QA |
| `<name>_annotated.pdf` | Original PDF with detection boxes + confidence scores burned in |

---

## Tuning detection accuracy

| Problem | Fix |
|---|---|
| Missing detections | Lower `--threshold` (e.g. `0.75` → `0.55`), crop more template variants (rotations/sizes) per class |
| False positives | Raise `--threshold`, use tighter/cleaner crops with no adjacent text or wires |
| Very slow runs | Lower `--dpi`, increase `--tile-size`, reduce number of templates, trim the scale search range in `annotator.py` |
| Zero detections at all | Make sure crop DPI matches the pipeline's render DPI — a size mismatch between template and search image is the most common cause |

---

## Tech stack

- **Detection pipeline:** Python, OpenCV, NumPy, Pillow, pdf2image, Poppler, pypdf
- **Desktop app:** Tkinter
- **Backend API:** FastAPI, Uvicorn, Pydantic
- **Frontend:** React 18, Vite

---

## Demo Video

<video src="https://drive.google.com/file/d/1ae1h-UBlHh_e5KHQ-pyYXQXmJRqtcBuD/view?usp=drivesdk" controls width="800"></video>

