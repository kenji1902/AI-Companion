import React from "react";

/**
 * Small play button rendered inside each node header.
 * Calls onPlay() when clicked.
 *
 * @param {function} onPlay - Handler
 * @param {boolean} running - Is something executing?
 * @param {boolean} reactive - Does the node have reactive (λ) outputs?
 * @param {string} title - Tooltip text
 */
export default function PlayButton({ onPlay, running, reactive, title }) {
  return (
    <button
      className={`play-button ${reactive ? "play-button-reactive" : ""}`}
      onClick={(e) => {
        e.stopPropagation();
        onPlay?.();
      }}
      disabled={running}
      title={title || (running ? "Running..." : reactive ? "Run reactively" : "Run from this node")}
    >
      {running ? (
        <span className="play-spinner">⟳</span>
      ) : (
        reactive ? "⚡" : "▶"
      )}
    </button>
  );
}

