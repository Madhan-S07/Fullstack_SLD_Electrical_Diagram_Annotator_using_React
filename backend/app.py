"""
app.py
------
FastAPI backend for the SLD Auto-Annotator web app.

Replaces the Tkinter desktop tool (symbol_studio.py) with a REST API that a
React frontend talks to. Same underlying pipeline logic (pipeline_lib/),
just exposed over HTTP instead of a local GUI.

Run with:
    cd backend
    pip install -r requirements.txt
    uvicorn app:app --reload --port 8000
"""

import json
import os
import shutil
import sys
import threading
import traceback
import uuid
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import FastAPI, UploadFile, File, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "pipeline_lib"))

from pdf_extractor import extract_pdf          # noqa: E402
from legend_extractor import from_manual_crops  # noqa: E402
from pipeline import run_pipeline               # noqa: E402

from PIL import Image

BASE_JOBS_DIR = os.path.join(os.path.dirname(__file__), "jobs")
os.makedirs(BASE_JOBS_DIR, exist_ok=True)

app = FastAPI(title="SLD Auto-Annotator API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # dev only -- lock this down to your frontend origin in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------- state --
# In-memory job registry. For production, swap this for a real DB / redis
# and a real task queue (Celery/RQ) instead of raw threads.
JOBS: Dict[str, dict] = {}
JOBS_LOCK = threading.Lock()


def job_dir(job_id: str) -> str:
    return os.path.join(BASE_JOBS_DIR, job_id)


def get_job_or_404(job_id: str) -> dict:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, f"Job '{job_id}' not found")
    return job


# --------------------------------------------------------------- models --
class CropCreate(BaseModel):
    page_number: int
    class_name: str
    x: int
    y: int
    width: int
    height: int


class RunRequest(BaseModel):
    threshold: float = 0.55
    dpi: int = 300
    tile_size: int = 1000
    overlap: int = 100


# ------------------------------------------------------------- endpoints --
@app.post("/api/pdf/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """Upload a PDF, render every page to PNG, return a job_id + page list."""
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a .pdf file")

    job_id = uuid.uuid4().hex[:12]
    jdir = job_dir(job_id)
    os.makedirs(jdir, exist_ok=True)
    pdf_path = os.path.join(jdir, file.filename)
    with open(pdf_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    try:
        pages = extract_pdf(pdf_path, out_dir=os.path.join(jdir, "pages"),
                             dpi=300, also_try_embedded=False)
    except Exception as exc:
        raise HTTPException(500, f"Failed to render PDF pages: {exc}")

    page_infos = []
    for p in pages:
        with Image.open(p["path"]) as im:
            w, h = im.size
        page_infos.append({
            "page_number": p["page_number"],
            "width": w,
            "height": h,
            "image_url": f"/api/pdf/{job_id}/page/{p['page_number']}/image",
        })

    with JOBS_LOCK:
        JOBS[job_id] = {
            "job_id": job_id,
            "pdf_filename": file.filename,
            "pdf_path": pdf_path,
            "pages": {p["page_number"]: p["path"] for p in pages},
            "page_infos": page_infos,
            "crops": [],           # list of crop dicts
            "status": "idle",      # idle | running | done | error
            "log": [],
            "result": None,
            "error": None,
        }

    return {"job_id": job_id, "pages": page_infos}


@app.get("/api/pdf/{job_id}/page/{page_number}/image")
def get_page_image(job_id: str, page_number: int):
    job = get_job_or_404(job_id)
    path = job["pages"].get(page_number)
    if not path or not os.path.exists(path):
        raise HTTPException(404, "Page image not found")
    return FileResponse(path, media_type="image/png")


@app.post("/api/pdf/{job_id}/crops")
def add_crop(job_id: str, crop: CropCreate):
    """Crop a symbol region out of the full-res page image (coords are in
    the ORIGINAL page's pixel space, not any scaled/display space -- the
    frontend is responsible for converting screen coords to natural image
    coords before calling this)."""
    job = get_job_or_404(job_id)
    page_path = job["pages"].get(crop.page_number)
    if not page_path:
        raise HTTPException(404, f"Page {crop.page_number} not found in this job")

    class_name = crop.class_name.strip().lower().replace(" ", "_")
    if not class_name:
        raise HTTPException(400, "class_name is required")
    if crop.width < 4 or crop.height < 4:
        raise HTTPException(400, "Crop box too small")

    crops_dir = os.path.join(job_dir(job_id), "my_crops")
    os.makedirs(crops_dir, exist_ok=True)

    existing_count = len([c for c in job["crops"] if c["class_name"] == class_name])
    crop_id = uuid.uuid4().hex[:8]
    crop_filename = f"{class_name}__{existing_count + 1}.png"
    crop_path = os.path.join(crops_dir, crop_filename)

    with Image.open(page_path) as im:
        box = (crop.x, crop.y, crop.x + crop.width, crop.y + crop.height)
        im.crop(box).save(crop_path)

    crop_record = {
        "id": crop_id,
        "class_name": class_name,
        "page_number": crop.page_number,
        "x": crop.x, "y": crop.y, "width": crop.width, "height": crop.height,
        "filename": crop_filename,
        "image_url": f"/api/pdf/{job_id}/crops/{crop_id}/image",
        "path": crop_path,
    }
    job["crops"].append(crop_record)

    return {k: v for k, v in crop_record.items() if k != "path"}


@app.get("/api/pdf/{job_id}/crops")
def list_crops(job_id: str):
    job = get_job_or_404(job_id)
    return [{k: v for k, v in c.items() if k != "path"} for c in job["crops"]]


@app.get("/api/pdf/{job_id}/crops/{crop_id}/image")
def get_crop_image(job_id: str, crop_id: str):
    job = get_job_or_404(job_id)
    for c in job["crops"]:
        if c["id"] == crop_id:
            return FileResponse(c["path"], media_type="image/png")
    raise HTTPException(404, "Crop not found")


@app.delete("/api/pdf/{job_id}/crops/{crop_id}")
def delete_crop(job_id: str, crop_id: str):
    job = get_job_or_404(job_id)
    for i, c in enumerate(job["crops"]):
        if c["id"] == crop_id:
            try:
                os.remove(c["path"])
            except OSError:
                pass
            job["crops"].pop(i)
            return {"deleted": True}
    raise HTTPException(404, "Crop not found")


@app.post("/api/pdf/{job_id}/run")
def run(job_id: str, req: RunRequest):
    job = get_job_or_404(job_id)
    if job["status"] == "running":
        raise HTTPException(409, "This job is already running")

    job["status"] = "running"
    job["log"] = []
    job["error"] = None
    job["result"] = None

    thread = threading.Thread(target=_run_pipeline_thread, args=(job_id, req), daemon=True)
    thread.start()
    return {"status": "running"}


def _run_pipeline_thread(job_id: str, req: RunRequest):
    job = get_job_or_404(job_id)
    jdir = job_dir(job_id)
    library_dir = os.path.join(jdir, "legends")
    crops_dir = os.path.join(jdir, "my_crops")

    def log(msg: str):
        job["log"].append(msg)

    try:
        if job["crops"]:
            log(f"Building template library from {len(job['crops'])} crop(s)...")
            from_manual_crops(crops_dir, library_dir)
        elif not os.path.isdir(library_dir):
            raise RuntimeError("No crops made and no existing template library -- "
                                "crop at least one symbol before running.")

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir = os.path.join(jdir, "output", timestamp)

        result = run_pipeline(
            job["pdf_path"], library_dir, out_dir=out_dir,
            dpi=req.dpi, tile_size=req.tile_size, overlap=req.overlap,
            match_threshold=req.threshold,
        )

        zip_base = os.path.join(out_dir, "SLD_ANNOTATOR_RESULT")
        zip_path = shutil.make_archive(zip_base, "zip", out_dir)

        job["result"] = {
            "num_detections": len(result["detections"]),
            "num_pages": len(result["pages"]),
            "detections": result["detections"],
            "zip_path": zip_path,
            "annotated_pdf_path": result.get("annotated_pdf_path"),
            "preview_urls": [
                f"/api/pdf/{job_id}/preview/{os.path.basename(p)}"
                for p in result.get("preview_paths", [])
            ],
            "out_dir": out_dir,
        }
        job["status"] = "done"
        log(f"Done. {len(result['detections'])} component(s) detected.")
    except Exception as exc:
        job["status"] = "error"
        job["error"] = f"{exc}\n{traceback.format_exc()}"
        log(f"ERROR: {exc}")


@app.get("/api/pdf/{job_id}/status")
def get_status(job_id: str):
    job = get_job_or_404(job_id)
    return {
        "status": job["status"],
        "log": job["log"],
        "error": job["error"],
        "result": {k: v for k, v in (job["result"] or {}).items()
                   if k not in ("zip_path", "annotated_pdf_path", "out_dir")}
        if job["result"] else None,
    }


@app.get("/api/pdf/{job_id}/preview/{filename}")
def get_preview(job_id: str, filename: str):
    job = get_job_or_404(job_id)
    if not job["result"]:
        raise HTTPException(404, "No result yet")
    path = os.path.join(job["result"]["out_dir"], "previews", filename)
    if not os.path.exists(path):
        raise HTTPException(404, "Preview not found")
    return FileResponse(path, media_type="image/png")


@app.get("/api/pdf/{job_id}/download/zip")
def download_zip(job_id: str):
    job = get_job_or_404(job_id)
    if not job["result"]:
        raise HTTPException(404, "No result yet")
    return FileResponse(job["result"]["zip_path"], media_type="application/zip",
                         filename=f"SLD_ANNOTATOR_RESULT_{job_id}.zip")


@app.get("/api/pdf/{job_id}/download/annotated-pdf")
def download_annotated_pdf(job_id: str):
    job = get_job_or_404(job_id)
    if not job["result"] or not job["result"].get("annotated_pdf_path"):
        raise HTTPException(404, "No annotated PDF available")
    path = job["result"]["annotated_pdf_path"]
    return FileResponse(path, media_type="application/pdf",
                         filename=os.path.basename(path))


@app.get("/api/health")
def health():
    return {"ok": True}
