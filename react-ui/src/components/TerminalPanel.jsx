import React, { useRef, useState, useCallback, useEffect } from "react";
import { useTerminal } from "../hooks/useTerminal";
import "../styles/terminal.css";

/**
 * Full xterm.js terminal panel at the bottom of the flow area.
 * - Resizable (drag top edge)
 * - Collapsible via toggle button
 * - Connects to backend WebSocket shell
 */
export default function TerminalPanel({ show, height, setHeight }) {
  const terminalContainerRef = useRef(null);
  const [isResizing, setIsResizing] = useState(false);
  const startYRef = useRef(0);
  const startHeightRef = useRef(0);
  const [wsConnected, setWsConnected] = useState(false);

  const { reconnect } = useTerminal(
    terminalContainerRef,
    "ws://localhost:4000/ws/terminal",
    setWsConnected,
    show
  );

  // Focus the terminal when it opens
  useEffect(() => {
    if (show && terminalContainerRef.current) {
      // Click the helper textarea to focus
      const textarea = terminalContainerRef.current.querySelector(".xterm-helper-textarea");
      if (textarea) {
        setTimeout(() => textarea.focus(), 100);
      }
    }
  }, [show]);

  // Resize handlers
  const handleMouseDown = useCallback((e) => {
    e.preventDefault();
    setIsResizing(true);
    startYRef.current = e.clientY;
    startHeightRef.current = height;
    document.body.style.cursor = "row-resize";
    document.body.style.userSelect = "none";
  }, [height]);

  useEffect(() => {
    if (!isResizing) return;

    const handleMouseMove = (e) => {
      const delta = startYRef.current - e.clientY;
      const newHeight = Math.min(
        Math.max(startHeightRef.current + delta, 100),
        window.innerHeight * 0.6
      );
      setHeight(newHeight);
    };

    const handleMouseUp = () => {
      setIsResizing(false);
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
    };

    window.addEventListener("mousemove", handleMouseMove);
    window.addEventListener("mouseup", handleMouseUp);
    return () => {
      window.removeEventListener("mousemove", handleMouseMove);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, [isResizing, setHeight]);

  // Click on terminal container to focus it
  const handleContainerClick = useCallback(() => {
    const textarea = terminalContainerRef.current?.querySelector(".xterm-helper-textarea");
    if (textarea) {
      textarea.focus();
    }
  }, []);

  return (
    <div
      className={`terminal-panel ${show ? "terminal-panel-visible" : ""}`}
      style={{ height: show ? height : 0 }}
    >
      {/* Resize handle */}
      <div
        className="terminal-resize-handle"
        onMouseDown={handleMouseDown}
        title="Drag to resize terminal"
      />

      {/* Terminal container — click to focus */}
      <div
        ref={terminalContainerRef}
        className="terminal-container"
        onClick={handleContainerClick}
      />

      {/* Reconnect button */}
      {show && wsConnected && (
        <button
          className="terminal-reconnect-btn"
          onClick={reconnect}
          title="Reconnect terminal"
        >
          ↻
        </button>
      )}

      {/* Connection status */}
      {show && !wsConnected && (
        <div className="terminal-connecting">
          Connecting to terminal...
        </div>
      )}
    </div>
  );
}
