import React from "react";
import { SkipForward, RotateCcw } from "lucide-react";
import PlayButton from "../../../components/PlayButton";

/**
 * Reusable node header with icon, clickable label, skip toggle, and play button.
 * Each node passes its own icon component via the `icon` prop.
 *
 * The play button auto-detects if the node has reactive (λ) outputs.
 * If it does, clicking play uses the reactive cascade endpoint.
 * If not, it uses the regular topological execution.
 *
 * @param {React.ComponentType} icon - Lucide icon component
 * @param {string} label - Node label text
 * @param {object} data - Node data (for onPlay, nodeId, running, skip, onToggleSkip)
 * @param {function} openLabelModal - Callback to open label editor
 */
export function HeaderSection({ icon: Icon, label, data, openLabelModal }) {
  const isSkipped = data?.skip;
  const hasReactiveOutputs = (data?.outputs || []).some((o) => o.reactive);
  const hasReactiveUpstream = data?.hasReactiveUpstream || false;
  const isReactiveMode = hasReactiveOutputs || hasReactiveUpstream;
  const playTitle = isReactiveMode
    ? "Reactive mode — runs node with cached upstream inputs, cascades on changes"
    : "Run from this node";

  return (
    <div className="node-header">
        <div className="node-header-icon">
        {Icon && <Icon size={18} strokeWidth={3} />}
        </div>
        <span className="node-header-title" onClick={openLabelModal} title="Click to edit label">
          {label}
        </span>

      <div className="node-header-actions">
      {/* Skip toggle */}
      {data?.onToggleSkip && (
        <button
          className={`skip-toggle-btn ${isSkipped ? "skip-toggle-btn-active" : ""}`}
          onClick={() => data.onToggleSkip(data.nodeId)}
          title={isSkipped ? "Unskip node (will re-execute)" : "Skip node (use cached output)"}
        >
            {isSkipped ? <RotateCcw size={14} /> : <SkipForward size={14} />}
        </button>
      )}

      {data?.onPlay && (
          <PlayButton
            onPlay={() => data.onPlay(data.nodeId)}
            running={data?.running}
            reactive={isReactiveMode}
            title={playTitle}
          />
        )}
    </div>
    </div>
  );
}

