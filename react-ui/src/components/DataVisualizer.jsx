import React, { useState, useRef, useCallback, useEffect } from "react";
import {
  ChevronRight,
  ChevronLeft,
  ChevronDown,
  X,
  Check,
  AlertCircle,
  Hourglass,
  Loader2,
  SkipForward,
} from "lucide-react";
import "../styles/dataVisualizer.css";

/**
 * Slide-out data visualizer panel on the right side.
 * Features:
 *  - Resizable panel (drag left edge)
 *  - Collapsible result cards (click header to toggle)
 */
export default function DataVisualizer({ results, show, onClose, onOpen, isExecuting, onViewOutput }) {
  const hasResults = results && results.length > 0;
  const [panelWidth, setPanelWidth] = useState(480);
  const panelRef = useRef(null);
  const isDragging = useRef(false);
  const startX = useRef(0);
  const startWidth = useRef(0);

  const handleMouseDown = useCallback((e) => {
    e.preventDefault();
    isDragging.current = true;
    startX.current = e.clientX;
    startWidth.current = panelWidth;
    document.body.style.cursor = "ew-resize";
    document.body.style.userSelect = "none";
  }, [panelWidth]);

  useEffect(() => {
    const handleMouseMove = (e) => {
      if (!isDragging.current) return;
      const delta = startX.current - e.clientX;
      const newWidth = Math.min(Math.max(startWidth.current + delta, 400), window.innerWidth - 40);
      setPanelWidth(newWidth);
    };
    const handleMouseUp = () => {
      if (isDragging.current) {
        isDragging.current = false;
        document.body.style.cursor = "";
        document.body.style.userSelect = "";
      }
    };
    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);
    return () => {
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, []);

  return (
    <>
      {/* Toggle button — tracks panel edge */}
      <button
        className="results-toggle-btn"
        style={{ right: show && hasResults ? panelWidth : 0 }}
        onClick={show ? onClose : onOpen}
        title={show ? "Hide results" : "Show results"}
        disabled={!hasResults}
      >
        {show ? <ChevronRight size={18} /> : <ChevronLeft size={18} />}
      </button>

      {/* Panel wrapper — slides in from right */}
      <div
        className="visualizer-panel-wrapper"
        style={{ width: show && hasResults ? panelWidth : 0 }}
        onClick={onClose}
      >
        <div
          ref={panelRef}
          className="visualizer-panel"
          style={{ width: panelWidth }}
          onClick={(e) => e.stopPropagation()}
        >
          {/* Resize handle — drag to resize panel */}
          {show && <div className="visualizer-resize-handle" onMouseDown={handleMouseDown} />}

          <div className="visualizer-header">
            <h2>Execution Results</h2>
            <button className="visualizer-close-btn" onClick={onClose}>
              <X size={18} />
            </button>
          </div>

          <div className="visualizer-body">
            {results && results.filter(r => r._status !== "skipped" && !r._hide).map((result, idx) => (
              <NodeResultCard key={result.node_id || idx} result={result} index={idx} isExecuting={isExecuting} onViewOutput={onViewOutput} />
            ))}
            {hasResults && isExecuting && (
              <div className="visualizer-streaming-hint">
                Results update in real time as each node completes...
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}

function NodeResultCard({ result, index, isExecuting, onViewOutput }) {
  const [collapsed, setCollapsed] = useState(false);
  const { node_id, node_type, node_label, outputs, execution_log, error, _status } = result;
  //console.log(`[Card] ${node_id} type=${node_type} status=${_status} outputs=`, JSON.stringify(outputs));
  const hasError = !!error;
  const stepNumber = index + 1;
  const status = _status || "done";

  // Determine card state
  let statusClass = "";
  let statusBadge = null;

  if (status === "waiting") {
    statusClass = "result-card-waiting";
    statusBadge = <span className="result-status-badge status-waiting"><Hourglass size={12} /><span style={{marginLeft:4}}>Waiting</span></span>;
  } else if (status === "running") {
    statusClass = "result-card-running";
    statusBadge = <span className="result-status-badge status-running"><Loader2 size={12} className="result-spin-icon" /><span style={{marginLeft:4}}>Running</span></span>;
  } else if (status === "skipped") {
    statusClass = "result-card-skipped";
    statusBadge = <span className="result-status-badge status-skipped"><SkipForward size={12} /><span style={{marginLeft:4}}>Skipped</span></span>;
  } else if (status === "cached") {
    statusBadge = <span className="result-status-badge status-cached"><Check size={12} /><span style={{marginLeft:4}}>Cached</span></span>;
  } else if (status === "done") {
    statusBadge = <span className="result-status-badge status-done"><Check size={12} /><span style={{marginLeft:4}}>Done</span></span>;
  }

  if (hasError) {
    statusClass = "result-card-error";
    statusBadge = <span className="result-status-badge status-error"><AlertCircle size={12} /><span style={{marginLeft:4}}>Error</span></span>;
  }

  const toggleCollapse = () => setCollapsed((c) => !c);

  return (
    <div className={`result-card ${statusClass} ${collapsed ? "result-card-collapsed" : ""}`}>
      {/* Clickable header to toggle collapse */}
      <div className="result-card-header" onClick={toggleCollapse} style={{ cursor: "pointer" }}>
        <span className="result-step-badge">{stepNumber}</span>
        <div className="result-node-label-group">
          <span className="result-node-label">{node_label}</span>
          <span className="result-node-sub-label">{node_id}</span>
        </div>
        <span className="result-node-type">{node_type}</span>
        {statusBadge}
        <ChevronDown
          size={14}
          className={`result-collapse-icon ${collapsed ? "result-collapse-icon-collapsed" : ""}`}
        />
      </div>

      {/* Body — hidden when collapsed */}
      {!collapsed && (
        <>
      {status === "skipped" && (
        <div className="result-section">
          <div className="result-section-title">Status</div>
          <div className="result-value result-skipped-text">Unrelated branch — not executed</div>
        </div>
      )}

      {/* Cached — show cached outputs with indicator */}
      {status === "cached" && (
        <div className="result-section">
          <div className="result-section-title">Status</div>
          <div className="result-value result-cached-text">Result from cached previous run</div>
        </div>
      )}

      {/* Waiting — show nothing else */}
      {status === "waiting" && !isExecuting && (
        <div className="result-section">
          <div className="result-section-title">Status</div>
          <div className="result-value result-waiting-text">Waiting for upstream nodes...</div>
        </div>
      )}

      {/* Running — show spinner */}
      {status === "running" && (
        <div className="result-section">
          <div className="result-section-title">Status</div>
          <div className="result-running-indicator">
            <span className="result-running-dot"></span>
            <span>Executing...</span>
          </div>
        </div>
      )}

      {/* Inputs */}
      {execution_log?.prompt !== undefined && (
        <div className="result-section">
          <div className="result-section-title">Prompt</div>
          <pre className="result-value">{formatValue(execution_log.prompt)}</pre>
        </div>
      )}

      {/* Error */}
      {hasError && (
        <div className="result-section">
          <div className="result-section-title">Error</div>
          <pre className="result-value result-error-text">{error}</pre>
        </div>
      )}

      {/* Outputs — clickable to view full cached value */}
      {outputs && Object.keys(outputs).length > 0 && (
        <div className="result-section">
          <div className="result-section-title">Outputs</div>
          {Object.entries(outputs).map(([key, value]) => (
            <div key={key} className="result-output-row">
              <span className="result-output-key">{key}</span>
              <pre
                className="result-value result-value-clickable"
                onClick={() => onViewOutput?.({ node_id, node_label, key, value })}
                title="Click to view full cached value"
              >{formatValue(value)}</pre>
            </div>
          ))}
        </div>
      )}

      {/* Code (transform nodes) */}
      {execution_log?.code && (
        <div className="result-section">
          <div className="result-section-title">Code</div>
          <pre className="result-code">{execution_log.code}</pre>
        </div>
      )}

      {/* Stdout (transform nodes — print statements) */}
      {execution_log?.stdout && execution_log.stdout.trim() && (
        <div className="result-section">
          <div className="result-section-title">Output (stdout)</div>
          <pre className="result-value result-stdout">{execution_log.stdout}</pre>
        </div>
      )}
        </>
      )}
    </div>
  );
}

function formatValue(value) {
  if (value === null || value === undefined) return "null";
  if (typeof value === "object") return JSON.stringify(value, null, 2);
  return String(value);
}
