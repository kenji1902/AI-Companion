/**
 * WebSocket terminal handler using the `ws` library.
 * Spawns a system shell (cmd.exe on Windows, bash on Unix) and
 * pipes stdin/stdout between WebSocket and shell process.
 * 
 * No threads, no queues, no polling — pure event-driven I/O.
 */
const { spawn } = require("child_process");
const os = require("os");

/**
 * @param {import('ws').WebSocket} ws
 */
function handleTerminal(ws) {
  const isWindows = os.platform() === "win32";
  const shellCmd = isWindows ? ["cmd.exe"] : ["bash", "--norc"];

  const shell = spawn(shellCmd[0], shellCmd.slice(1), {
    stdio: ["pipe", "pipe", "pipe"],
  });

  let closed = false;

  // Shell stdout → WebSocket
  shell.stdout.on("data", (data) => {
    if (!closed) {
      try { ws.send(data.toString("utf-8")); } catch (_) {}
    }
  });

  // Shell stderr → WebSocket
  shell.stderr.on("data", (data) => {
    if (!closed) {
      try { ws.send(data.toString("utf-8")); } catch (_) {}
    }
  });

  // WebSocket → shell stdin
  ws.on("message", (data) => {
    if (closed || !shell.stdin.writable) return;
    const msg = data.toString("utf-8");
    console.log("Terminal received:", JSON.stringify(msg));
    if (msg.startsWith("__RESIZE__")) return;
    // Convert \r to \r\n for cmd.exe
    const normalized = msg.replace(/\r(?!\n)/g, "\r\n");
    shell.stdin.write(normalized);
  });

  // Cleanup on close
  const cleanup = () => {
    if (closed) return;
    closed = true;
    try { shell.stdin.end(); } catch (_) {}
    try { shell.kill(); } catch (_) {}
  };

  ws.on("close", cleanup);
  ws.on("error", cleanup);
  shell.on("exit", cleanup);
}

module.exports = { handleTerminal };
