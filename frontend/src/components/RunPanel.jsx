import React, { useEffect, useRef, useState } from "react";
import { runPipeline, getStatus, zipDownloadUrl, annotatedPdfUrl, previewUrl } from "../api.js";

export default function RunPanel({ jobId, hasCrops }) {
  const [threshold, setThreshold] = useState(0.55);
  const [status, setStatus] = useState("idle");
  const [log, setLog] = useState([]);
  const [error, setError] = useState(null);
  const [result, setResult] = useState(null);
  const pollRef = useRef(null);

  useEffect(() => () => clearInterval(pollRef.current), []);

  async function handleRun() {
    if (!hasCrops && !window.confirm(
      "You haven't cropped any symbols yet, so nothing will be detected. Run anyway?"
    )) {
      return;
    }
    setStatus("running");
    setLog([]);
    setError(null);
    setResult(null);
    try {
      await runPipeline(jobId, { threshold });
    } catch (e) {
      setStatus("error");
      setError(e.message);
      return;
    }
    pollRef.current = setInterval(async () => {
      try {
        const s = await getStatus(jobId);
        setStatus(s.status);
        setLog(s.log || []);
        if (s.status === "done") {
          setResult(s.result);
          clearInterval(pollRef.current);
        } else if (s.status === "error") {
          setError(s.error);
          clearInterval(pollRef.current);
        }
      } catch (e) {
        setError(e.message);
        clearInterval(pollRef.current);
      }
    }, 2000);
  }

  return (
    <div className="run-panel">
      <div className="run-controls">
        <label>
          Match threshold: <strong>{threshold.toFixed(2)}</strong>
          <input
            type="range" min="0.3" max="0.95" step="0.05"
            value={threshold}
            onChange={(e) => setThreshold(parseFloat(e.target.value))}
          />
        </label>
        <button
          className="primary run-btn"
          onClick={handleRun}
          disabled={status === "running"}
        >
          {status === "running" ? "Running..." : "Build Library & Run Pipeline"}
        </button>
      </div>

      {log.length > 0 && (
        <pre className="log-box">{log.join("\n")}</pre>
      )}

      {error && <div className="error-box">{error}</div>}

      {result && (
        <div className="result-box">
          <p>
            <strong>{result.num_detections}</strong> component(s) detected across{" "}
            <strong>{result.num_pages}</strong> page(s).
          </p>
          <div className="result-actions">
            <a className="primary-link" href={zipDownloadUrl(jobId)}>Download full result (.zip)</a>
            <a className="primary-link" href={annotatedPdfUrl(jobId)}>Download annotated PDF</a>
          </div>
          {result.preview_urls && result.preview_urls.length > 0 && (
            <div className="preview-grid">
              {result.preview_urls.map((url) => (
                <img key={url} src={url} alt="Detection preview" />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
