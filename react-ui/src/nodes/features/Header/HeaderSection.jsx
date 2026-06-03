import React from "react";
import PlayButton from "../../../components/PlayButton";

/**
 * Reusable node header with icon, clickable label, and play button.
 * Each node passes its own icon component via the `icon` prop.
 *
 * @param {React.ComponentType} icon - Lucide icon component
 * @param {string} label - Node label text
 * @param {object} data - Node data (for onPlay, nodeId, running)
 * @param {function} openLabelModal - Callback to open label editor
 */
export function HeaderSection({ icon: Icon, label, data, openLabelModal }) {
  return (
    <div className="node-header">
        <div className="node-header-icon">
        {Icon && <Icon size={18} strokeWidth={3} />}
        </div>
        <span className="node-header-title" onClick={openLabelModal} title="Click to edit label">
          {label}
        </span>
      {data?.onPlay && (
          <PlayButton
            onPlay={() => data.onPlay(data.nodeId)}
          running={data?.running}
          />
        )}
    </div>
  );
}

