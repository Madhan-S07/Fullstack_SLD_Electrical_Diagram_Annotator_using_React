const BASE = "/api";

async function handle(res) {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch (_) {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json();
}

export async function uploadPdf(file) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch(`${BASE}/pdf/upload`, { method: "POST", body: formData });
  return handle(res);
}

export function pageImageUrl(jobId, pageNumber) {
  return `${BASE}/pdf/${jobId}/page/${pageNumber}/image`;
}

export async function addCrop(jobId, crop) {
  const res = await fetch(`${BASE}/pdf/${jobId}/crops`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(crop),
  });
  return handle(res);
}

export async function listCrops(jobId) {
  const res = await fetch(`${BASE}/pdf/${jobId}/crops`);
  return handle(res);
}

export async function deleteCrop(jobId, cropId) {
  const res = await fetch(`${BASE}/pdf/${jobId}/crops/${cropId}`, { method: "DELETE" });
  return handle(res);
}

export function cropImageUrl(jobId, cropId) {
  return `${BASE}/pdf/${jobId}/crops/${cropId}/image`;
}

export async function runPipeline(jobId, options) {
  const res = await fetch(`${BASE}/pdf/${jobId}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(options),
  });
  return handle(res);
}

export async function getStatus(jobId) {
  const res = await fetch(`${BASE}/pdf/${jobId}/status`);
  return handle(res);
}

export function previewUrl(jobId, filename) {
  return `${BASE}/pdf/${jobId}/preview/${filename}`;
}

export function zipDownloadUrl(jobId) {
  return `${BASE}/pdf/${jobId}/download/zip`;
}

export function annotatedPdfUrl(jobId) {
  return `${BASE}/pdf/${jobId}/download/annotated-pdf`;
}
