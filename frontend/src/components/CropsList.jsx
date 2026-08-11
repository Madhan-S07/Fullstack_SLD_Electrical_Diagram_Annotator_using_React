import React from "react";
import { cropImageUrl } from "../api.js";

export default function CropsList({ jobId, crops, onDelete }) {
  if (!crops.length) {
    return <p className="muted">No symbol crops yet. Drag a box on the drawing to start.</p>;
  }
  return (
    <div className="crops-list">
      {crops.map((c) => (
        <div key={c.id} className="crop-item">
          <img src={cropImageUrl(jobId, c.id)} alt={c.class_name} />
          <div className="crop-item-info">
            <div className="crop-item-name">{c.class_name}</div>
            <div className="crop-item-file">{c.filename}</div>
          </div>
          <button className="crop-item-remove" onClick={() => onDelete(c.id)} title="Remove">
            &times;
          </button>
        </div>
      ))}
    </div>
  );
}
