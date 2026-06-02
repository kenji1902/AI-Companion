import React from "react";
import {
  ChevronRight,
  ChevronLeft,
  X,
  Check,
  AlertCircle,
  Hourglass,
  Loader2,
} from "lucide-react";
import "../styles/dataVisualizer.css";

/**
 * Slide-out data visualizer panel on the right side.
 * Slides in/out via CSS transform based on `show` prop.
 * Always rendered when there are results — no conditional mount/unmount.
 */
export default function DataVisualizer({ results, show, onClose, onOpen, isExecuting }) {
  const hasResults = results && results.length > 0;

  return (
    <>
      {/* Floating toggle button */}
      <button
        className={`results-toggle-btn ${show ? "results-toggle-btn-open" : "results-toggle-btn-closed"}`}
        onClick={show ? onClose : onOpen}
        title={show ? "Hide results" : "Show results"}
        disabled={!hasResults}
      >
        {show ? <ChevronRight size={18} /> : <ChevronLeft size={18} />}
      </button>

      {/* Panel */}
      <div className={`visualizer-overlay ${show && hasResults ? "visualizer-overlay-visible" : ""}`} onClick={onClose}>
        <div className="visualizer-panel" onClick={(e) => e.stopPropagation()}>
          <div className="visualizer-header">
            <h2>Execution Results</h2>
            <button className="visualizer-close-btn" onClick={onClose}>
              <X size={18} />
            </button>
          </div>

          <div className="visualizer-body">
            {results && results.map((result, idx) => (
              <NodeResultCard key={result.node_id || idx} result={result} index={idx} isExecuting={isExecuting} />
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

function NodeResultCard({ result, index, isExecuting }) {
  const { node_id, node_type, node_label, outputs, execution_log, error, _status } = result;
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
  } else if (status === "done") {
    statusBadge = <span className="result-status-badge status-done"><Check size={12} /><span style={{marginLeft:4}}>Done</span></span>;
  }

  if (hasError) {
    statusClass = "result-card-error";
    statusBadge = <span className="result-status-badge status-error"><AlertCircle size={12} /><span style={{marginLeft:4}}>Error</span></span>;
  }

  return (
    <div className={`result-card ${statusClass}`}>
      <div className="result-card-header">
        <span className="result-step-badge">{stepNumber}</span>
        <div className="result-node-label-group">
          <span className="result-node-label">{node_label}</span>
          <span className="result-node-sub-label">{node_id}</span>
        </div>
        <span className="result-node-type">{node_type}</span>
        {statusBadge}
      </div>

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
          <pre className="result-value">{String(execution_log.prompt)}</pre>
        </div>
      )}

      {/* Error */}
      {hasError && (
        <div className="result-section">
          <div className="result-section-title">Error</div>
          <pre className="result-value result-error-text">{error}</pre>
        </div>
      )}

      {/* Outputs */}
      {outputs && Object.keys(outputs).length > 0 && (
        <div className="result-section">
          <div className="result-section-title">Outputs</div>
          {Object.entries(outputs).map(([key, value]) => (
            <div key={key} className="result-output-row">
              <span className="result-output-key">{key}</span>
              <pre className="result-value">{formatValue(value)}</pre>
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
    </div>
  );
}

function formatValue(value) {
  if (value === null || value === undefined) return "null";
  if (typeof value === "object") return JSON.stringify(value, null, 2);
  return String(value);
}
