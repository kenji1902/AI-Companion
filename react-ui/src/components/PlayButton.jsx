import React from "react";

/**
 * Small play button rendered inside each node header.
 * Calls onPlay(nodeId, nodeType) when clicked.
 */
export default function PlayButton({ onPlay, running }) {
  return (
    <button
      className="play-button"
      onClick={(e) => {
        e.stopPropagation();
        onPlay?.();
      }}
      disabled={running}
      title={running ? "Running..." : "Run from this node"}
    >
      {running ? (
        <span className="play-spinner">⟳</span>
      ) : (
        "▶"
      )}
    </button>
  );
}
