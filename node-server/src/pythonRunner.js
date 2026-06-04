/**
 * Python subprocess runner.
 * Spawns a Python script and streams stdout lines in real-time.
 * Any executor or route can use this for running Python code.
 */
const { spawn } = require("child_process");
const { createInterface } = require("readline");
const path = require("path");

/**
 * Run a Python script with streaming stdout.
 *
 * @param {string} scriptName - Name of script in python_runner/ (e.g. "run_code.py")
 * @param {object} payload    - JSON-serializable data to send via stdin
 * @param {object} callbacks
 * @param {function} callbacks.onLine   - Called with each raw line from stdout (no parsing)
 * @param {function} callbacks.onStdout - Called with each __STDOUT__: line content (parsed)
 * @param {function} callbacks.onOutput - Called with each __OUTPUT__: JSON data (intermediate outputs)
 * @param {function} callbacks.onResult - Called with parsed __RESULT__: JSON data
 * @param {function} callbacks.onError  - Called on process error or missing result
 * @param {number}  [timeoutMs=30000]   - Kill process after this many ms
 * @returns {{ kill: function }} - Control object to kill the process
 */
function runPython(scriptName, payload, callbacks, timeoutMs = 30000) {
  const { onLine, onStdout, onOutput, onResult, onError } = callbacks;
  const scriptPath = path.join(__dirname, "..", "python_runner", scriptName);
  const python = process.platform === "win32" ? "python" : "python3";
  const child = spawn(python, [scriptPath], { stdio: ["pipe", "pipe", "pipe"] });

  let stderr = "";
  let hasResult = false;
  let timedOut = false;

  // Parse stdout line-by-line
  const rl = createInterface({ input: child.stdout });
  rl.on("line", (line) => {
    onLine?.(line);

    if (line.startsWith("__OUTPUT__:")) {
      try {
        onOutput?.(JSON.parse(line.slice(11)));
      } catch (e) {
        // Skip unparseable output markers
      }
    } else if (line.startsWith("__STDOUT__:")) {
      onStdout?.(line.slice(11));
    } else if (line.startsWith("__RESULT__:")) {
      hasResult = true;
      try {
        onResult?.(JSON.parse(line.slice(11)));
      } catch (e) {
        onError?.(new Error(`Failed to parse __RESULT__: ${e.message}`));
      }
    }
  });

  child.stderr.on("data", (data) => {
    stderr += data.toString();
  });

  child.on("close", (exitCode) => {
    if (timedOut) return;

    if (!hasResult) {
      if (exitCode !== 0) {
        onResult?.({
          outputs: { output: `[Error: Python exited with code ${exitCode}]` },
          error: stderr || `Exit code ${exitCode}`,
        });
      } else {
        onError?.(new Error("Process ended without emitting a result"));
      }
    }
  });

  child.on("error", (err) => {
    if (!hasResult) onError?.(err);
  });

  // Send payload via stdin
  child.stdin.write(JSON.stringify(payload) + "\n");
  child.stdin.end();

  // Timeout
  const timer = setTimeout(() => {
    timedOut = true;
    child.kill();
    if (!hasResult) {
      onResult?.({
        outputs: { output: "[Error: Python execution timed out]" },
        error: "Execution timed out",
      });
    }
  }, timeoutMs);

  return {
    kill: () => {
      clearTimeout(timer);
      timedOut = true;
      child.kill();
    },
  };
}

module.exports = { runPython };

