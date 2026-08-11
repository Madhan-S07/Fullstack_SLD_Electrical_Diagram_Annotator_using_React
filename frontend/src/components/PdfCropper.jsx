import React, { useRef, useState, useEffect, useCallback } from "react";

const SUGGESTED_CLASSES = [
  "circuit_breaker", "current_transformer", "disconnector",
  "centre_break_isolator", "double_break_isolator", "pantograph_isolator",
  "lightning_arrester", "earth_switch", "wave_trap",
  "capacitor_voltage_transformer", "potential_transformer",
  "power_transformer", "interconnecting_transformer",
];

/**
 * Displays a page image at a natural resolution inside a scrollable/zoomable
 * viewport, lets the user drag a box on it, and reports the crop back in
 * FULL-RESOLUTION image coordinates (not the on-screen scaled coordinates).
 */
export default function PdfCropper({ imageUrl, naturalWidth, naturalHeight, crops, onCropComplete }) {
  const containerRef = useRef(null);
  const imgRef = useRef(null);
  const [zoom, setZoom] = useState(1);
  const [drag, setDrag] = useState(null); // {startX, startY, curX, curY} in NATURAL coords
  const [pendingBox, setPendingBox] = useState(null); // finished drag, awaiting class name
  const [className, setClassName] = useState("");

  useEffect(() => {
    // fit-to-width on load
    if (containerRef.current && naturalWidth) {
      const availableWidth = containerRef.current.clientWidth || 1000;
      setZoom(Math.min(1, availableWidth / naturalWidth));
    }
  }, [naturalWidth, imageUrl]);

  const toNatural = useCallback((clientX, clientY) => {
    const rect = imgRef.current.getBoundingClientRect();
    const x = (clientX - rect.left) / zoom;
    const y = (clientY - rect.top) / zoom;
    return { x: Math.max(0, Math.min(naturalWidth, x)), y: Math.max(0, Math.min(naturalHeight, y)) };
  }, [zoom, naturalWidth, naturalHeight]);

  function handleMouseDown(e) {
    const { x, y } = toNatural(e.clientX, e.clientY);
    setDrag({ startX: x, startY: y, curX: x, curY: y });
  }

  function handleMouseMove(e) {
    if (!drag) return;
    const { x, y } = toNatural(e.clientX, e.clientY);
    setDrag((d) => ({ ...d, curX: x, curY: y }));
  }

  function handleMouseUp() {
    if (!drag) return;
    const x0 = Math.min(drag.startX, drag.curX);
    const y0 = Math.min(drag.startY, drag.curY);
    const w = Math.abs(drag.curX - drag.startX);
    const h = Math.abs(drag.curY - drag.startY);
    setDrag(null);
    if (w < 6 || h < 6) return; // ignore accidental clicks
    setPendingBox({ x: Math.round(x0), y: Math.round(y0), width: Math.round(w), height: Math.round(h) });
    setClassName("");
  }

  function confirmCrop() {
    const name = className.trim().toLowerCase().replace(/\s+/g, "_");
    if (!name) return;
    onCropComplete({ ...pendingBox, class_name: name });
    setPendingBox(null);
  }

  const dispRect = (box) => ({
    left: box.x * zoom, top: box.y * zoom, width: box.width * zoom, height: box.height * zoom,
  });

  const liveDragRect = drag && {
    x: Math.min(drag.startX, drag.curX), y: Math.min(drag.startY, drag.curY),
    width: Math.abs(drag.curX - drag.startX), height: Math.abs(drag.curY - drag.startY),
  };

  return (
    <div className="cropper-wrap">
      <div className="cropper-toolbar">
        <button onClick={() => setZoom((z) => Math.min(6, z * 1.4))}>Zoom In</button>
        <button onClick={() => setZoom((z) => Math.max(0.05, z / 1.4))}>Zoom Out</button>
        <button onClick={() => {
          const availableWidth = containerRef.current.clientWidth || 1000;
          setZoom(Math.min(1, availableWidth / naturalWidth));
        }}>Fit Page</button>
        <span className="zoom-readout">{Math.round(zoom * 100)}%</span>
      </div>
      <div className="cropper-viewport" ref={containerRef}>
        <div
          className="cropper-canvas"
          style={{ width: naturalWidth * zoom, height: naturalHeight * zoom, cursor: "crosshair" }}
          onMouseDown={handleMouseDown}
          onMouseMove={handleMouseMove}
          onMouseUp={handleMouseUp}
          onMouseLeave={() => drag && handleMouseUp()}
        >
          <img
            ref={imgRef}
            src={imageUrl}
            alt="SLD page"
            draggable={false}
            style={{ width: naturalWidth * zoom, height: naturalHeight * zoom, userSelect: "none" }}
          />
          {crops.map((c) => (
            <div key={c.id} className="crop-box saved" style={dispRect(c)}>
              <span className="crop-label">{c.class_name}</span>
            </div>
          ))}
          {liveDragRect && <div className="crop-box live" style={dispRect(liveDragRect)} />}
          {pendingBox && <div className="crop-box pending" style={dispRect(pendingBox)} />}
        </div>
      </div>

      {pendingBox && (
        <div className="name-popover">
          <label>Component class name:</label>
          <input
            list="class-suggestions"
            autoFocus
            value={className}
            onChange={(e) => setClassName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && confirmCrop()}
            placeholder="e.g. circuit_breaker"
          />
          <datalist id="class-suggestions">
            {SUGGESTED_CLASSES.map((c) => <option key={c} value={c} />)}
          </datalist>
          <div className="name-popover-actions">
            <button onClick={confirmCrop} className="primary">Save crop</button>
            <button onClick={() => setPendingBox(null)}>Cancel</button>
          </div>
        </div>
      )}
    </div>
  );
}
