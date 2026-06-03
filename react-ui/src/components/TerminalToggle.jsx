import React from "react";
import { Terminal, ChevronDown, ChevronUp } from "lucide-react";
import "../styles/terminal.css";

/**
 * Floating toggle button at the bottom-right of the flow area.
 * Shows/hides the terminal panel.
 */
export default function TerminalToggle({ show, onToggle }) {
  return (
    <button
      className="terminal-toggle-btn"
      onClick={onToggle}
      title={show ? "Hide terminal" : "Show terminal"}
    >
      <Terminal size={16} />
      {show ? <ChevronDown size={14} /> : <ChevronUp size={14} />}
    </button>
  );
}
