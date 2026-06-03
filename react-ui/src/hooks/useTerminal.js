import { useEffect, useRef, useCallback } from "react";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import { WebLinksAddon } from "@xterm/addon-web-links";

/**
 * Hook to create and manage an xterm.js terminal connected to a WebSocket backend shell.
 *
 * @param {React.RefObject} containerRef - ref to the DOM element to mount the terminal in
 * @param {string} wsUrl - WebSocket URL, e.g. "ws://localhost:8000/ws/terminal"
 * @param {function} onConnectionChange - callback with (connected: boolean)
 * @param {boolean} active - whether the terminal should be connected
 * @returns {{ terminalRef, fitAddonRef, reconnect }}
 */
export function useTerminal(containerRef, wsUrl, onConnectionChange, active) {
  const terminalRef = useRef(null);
  const fitAddonRef = useRef(null);
  const wsRef = useRef(null);
  const connectedRef = useRef(false);
  const onDataDisposeRef = useRef(null);

  const disconnect = useCallback(() => {
    if (onDataDisposeRef.current) {
      onDataDisposeRef.current.dispose();
      onDataDisposeRef.current = null;
    }
    if (wsRef.current) {
      try { wsRef.current.close(); } catch (_) {}
      wsRef.current = null;
    }
    if (terminalRef.current) {
      try { terminalRef.current.dispose(); } catch (_) {}
      terminalRef.current = null;
    }
    fitAddonRef.current = null;
    if (connectedRef.current) {
      connectedRef.current = false;
      onConnectionChange?.(false);
    }
  }, [onConnectionChange]);

  const connect = useCallback(() => {
    disconnect();

    if (!containerRef.current) return;

    const term = new Terminal({
      cursorBlink: true,
      cursorStyle: "block",
      fontSize: 13,
      fontFamily: "'JetBrains Mono', 'Fira Code', 'Consolas', monospace",
      letterSpacing: 0,
      lineHeight: 1.35,
      allowTransparency: true,
      convertEol: true,
      windowsMode: true,
      theme: {
        background: "#0a0a0a",
        foreground: "#e0e0e0",
        cursor: "#00ff9d",
        cursorAccent: "#000000",
        selectionBackground: "rgba(0, 255, 157, 0.25)",
        selectionForeground: "#ffffff",
        black: "#1a1a1a",
        red: "#ff453a",
        green: "#32d74b",
        yellow: "#ffd60a",
        blue: "#0a84ff",
        magenta: "#bf5af2",
        cyan: "#5ac8fa",
        white: "#e0e0e0",
        brightBlack: "#636366",
        brightRed: "#ff453a",
        brightGreen: "#32d74b",
        brightYellow: "#ffd60a",
        brightBlue: "#0a84ff",
        brightMagenta: "#bf5af2",
        brightCyan: "#5ac8fa",
        brightWhite: "#ffffff",
      },
    });

    const fitAddon = new FitAddon();
    const linksAddon = new WebLinksAddon();
    term.loadAddon(fitAddon);
    term.loadAddon(linksAddon);
    term.open(containerRef.current);

    setTimeout(() => {
      try { fitAddon.fit(); } catch (_) {}
    }, 50);

    terminalRef.current = term;
    fitAddonRef.current = fitAddon;

    // Focus the hidden textarea so keystrokes are captured
    setTimeout(() => {
      try {
        const textarea = containerRef.current?.querySelector('.xterm-helper-textarea');
        if (textarea) textarea.focus();
      } catch (_) {}
    }, 100);

    // Connect WebSocket
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = wsUrl || `${protocol}//${window.location.host}/ws/terminal`;
    console.log('Connecting to WS:', url);
    const ws = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      connectedRef.current = true;
      onConnectionChange?.(true);

      term.write("\r\n\x1b[32mConnected to terminal\x1b[0m\r\n");

      try {
        fitAddon.fit();
        const dims = fitAddon.proposeDimensions();
        if (dims) {
          ws.send(`__RESIZE__:${dims.cols}:${dims.rows}`);
        }
      } catch (_) {}

      if (onDataDisposeRef.current) {
        onDataDisposeRef.current.dispose();
      }

      // Pipe keystrokes to WebSocket with local echo
      onDataDisposeRef.current = term.onData((data) => {
        if (ws.readyState !== WebSocket.OPEN) return;

        // Local echo: show typed characters on screen immediately
        if (data === '\x7f') {
          // Backspace: erase last character
          term.write('\b \b');
        } else if (data === '\r') {
          // Enter: show newline
          term.write('\r\n');
        } else if (data.length === 1 && data.charCodeAt(0) >= 32) {
          // Printable characters
          term.write(data);
        }
        // Non-printable control chars: no echo

        ws.send(data);
      });
    };

    ws.onmessage = (event) => {
      console.log('WS received, term exists:', !!terminalRef.current, 'readyState:', ws.readyState);
      const writeToTerm = (text) => {
        if (terminalRef.current) {
          terminalRef.current.write(text);
          console.log('Written to terminal:', text.substring(0, 80));
        } else {
          console.warn('Terminal ref is null, cannot write');
        }
      };

      if (event.data instanceof Blob) {
        const reader = new FileReader();
        reader.onload = () => {
          const text = reader.result;
          writeToTerm(text);
        };
        reader.readAsText(event.data);
      } else {
        writeToTerm(event.data);
      }
    };

    ws.onclose = () => {
      connectedRef.current = false;
      onConnectionChange?.(false);
      try { term.write("\r\n\x1b[31mConnection closed\x1b[0m\r\n"); } catch (_) {}
    };

    ws.onerror = () => {
      connectedRef.current = false;
      onConnectionChange?.(false);
      try { term.write("\r\n\x1b[31mConnection error — check backend\x1b[0m\r\n"); } catch (_) {}
    };

    // Resize observer
    const resizeObserver = new ResizeObserver(() => {
      try {
        fitAddon.fit();
        const dims = fitAddon.proposeDimensions();
        if (dims && ws.readyState === WebSocket.OPEN) {
          ws.send(`__RESIZE__:${dims.cols}:${dims.rows}`);
        }
      } catch (_) {}
    });

    requestAnimationFrame(() => {
      if (containerRef.current) {
        resizeObserver.observe(containerRef.current);
      }
    });

    term._resizeObserver = resizeObserver;
  }, [containerRef, wsUrl, disconnect, onConnectionChange]);

  // Connect/disconnect based on active flag
  // Delay connection slightly to allow the panel to render
  useEffect(() => {
    if (active) {
      const timer = setTimeout(() => connect(), 300);
      return () => {
        clearTimeout(timer);
        disconnect();
      };
    } else {
      disconnect();
    }
    return () => {
      disconnect();
    };
  }, [active, connect, disconnect]);

  const reconnect = useCallback(() => {
    connect();
  }, [connect]);

  return { terminalRef, fitAddonRef, reconnect };
}
