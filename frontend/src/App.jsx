import React, { useState, useCallback } from "react";
import { uploadPdf, pageImageUrl, addCrop, deleteCrop } from "./api.js";
import PdfCropper from "./components/PdfCropper.jsx";
import CropsList from "./components/CropsList.jsx";
import RunPanel from "./components/RunPanel.jsx";

export default function App() {
  const [jobId, setJobId] = useState(null);
  const [pages, setPages] = useState([]);
  const [pageIndex, setPageIndex] = useState(0);
  const [crops, setCrops] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState(null);

  const handleFileChange = useCallback(async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadError(null);
    try {
      const data = await uploadPdf(file);
      setJobId(data.job_id);
      setPages(data.pages);
      setPageIndex(0);
      setCrops([]);
    } catch (err) {
      setUploadError(err.message);
    } finally {
      setUploading(false);
    }
  }, []);

  const handleCropComplete = useCallback(async (box) => {
    const page = pages[pageIndex];
    try {
      const crop = await addCrop(jobId, { ...box, page_number: page.page_number });
      setCrops((prev) => [...prev, crop]);
    } catch (err) {
      alert(`Couldn't save crop: ${err.message}`);
    }
  }, [jobId, pages, pageIndex]);

  const handleDeleteCrop = useCallback(async (cropId) => {
    try {
      await deleteCrop(jobId, cropId);
      setCrops((prev) => prev.filter((c) => c.id !== cropId));
    } catch (err) {
      alert(`Couldn't delete crop: ${err.message}`);
    }
  }, [jobId]);

  const currentPage = pages[pageIndex];
  const currentPageCrops = crops.filter((c) => c.page_number === currentPage?.page_number);

  return (
    <div className="app">
      <header className="app-header">
        <h1>SLD Auto-Annotator</h1>
        <p className="subtitle">
          Upload a single-line diagram PDF, crop one example of each symbol, and let it
          find every other instance automatically.
        </p>
      </header>

      {!jobId && (
        <div className="upload-panel">
          <label className="upload-dropzone">
            <input type="file" accept="application/pdf" onChange={handleFileChange} hidden />
            {uploading ? "Uploading & rendering pages..." : "Click to select a PDF"}
          </label>
          {uploadError && <div className="error-box">{uploadError}</div>}
        </div>
      )}

      {jobId && currentPage && (
        <div className="workspace">
          <div className="workspace-main">
            <div className="page-nav">
              <button disabled={pageIndex === 0} onClick={() => setPageIndex((i) => i - 1)}>
                &lt; Prev page
              </button>
              <span>Page {pageIndex + 1} / {pages.length}</span>
              <button disabled={pageIndex === pages.length - 1} onClick={() => setPageIndex((i) => i + 1)}>
                Next page &gt;
              </button>
              <button className="link-btn" onClick={() => { setJobId(null); setPages([]); setCrops([]); }}>
                Start over with a new PDF
              </button>
            </div>
            <PdfCropper
              imageUrl={pageImageUrl(jobId, currentPage.page_number)}
              naturalWidth={currentPage.width}
              naturalHeight={currentPage.height}
              crops={currentPageCrops}
              onCropComplete={handleCropComplete}
            />
          </div>

          <aside className="workspace-sidebar">
            <section>
              <h3>Saved symbol crops ({crops.length})</h3>
              <CropsList jobId={jobId} crops={crops} onDelete={handleDeleteCrop} />
            </section>
            <section>
              <h3>Run detection</h3>
              <RunPanel jobId={jobId} hasCrops={crops.length > 0} />
            </section>
          </aside>
        </div>
      )}
    </div>
  );
}
