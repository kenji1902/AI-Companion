import React from "react";
import { SkipForward, RotateCcw, Zap, Settings } from "lucide-react";
import PlayButton from "../../../components/PlayButton";

/**
 * Reusable node header with icon, clickable label, skip toggle, async toggle, settings, and play button.
 * Each node passes its own icon component via the `icon` prop.
 *
 * @param {React.ComponentType} icon - Lucide icon component
 * @param {string} label - Node label text
 * @param {object} data - Node data (for onPlay, nodeId, running, skip, onToggleSkip)
 * @param {function} openLabelModal - Callback to open label editor
 * @param {boolean} asyncMode - Whether the node is in async mode (optional)
 * @param {function} onToggleAsync - Callback to toggle async mode (optional)
 * @param {function} openSettings - Callback to open node settings modal (optional)
 */
export function HeaderSection({ icon: Icon, label, data, openLabelModal, asyncMode, onToggleAsync, openSettings }) {
  const isSkipped = data?.skip;

  return (
    <div className="node-header">
        <div className="node-header-icon">
        {Icon && <Icon size={18} strokeWidth={3} />}
        </div>
        <span className="node-header-title" onClick={openLabelModal} title="Click to edit label">
          {label}
        </span>

      <div className="node-header-actions">
      {/* Async/Sync toggle (only shown if onToggleAsync is provided) */}
      {onToggleAsync && (
        <button
          className={`async-toggle-btn ${asyncMode ? "async-toggle-active" : ""}`}
          onClick={onToggleAsync}
          title={asyncMode ? "Async mode (returns promise)" : "Sync mode (returns value)"}
        >
          <Zap size={14} />
          <span>{asyncMode ? "Async" : "Sync"}</span>
        </button>
      )}

      {/* Settings button (only shown if openSettings is provided) */}
      {openSettings && (
        <button
          className="settings-btn"
          onClick={openSettings}
          title="Node settings"
        >
          <Settings size={14} />
        </button>
      )}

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
          />
        )}
    </div>
    </div>
  );
}

