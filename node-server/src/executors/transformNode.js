/**
 * Transform node executor.
 * Executes user-provided Python code by spawning a Python subprocess.
 * Streams stdout lines in real-time via callback.
 */
const { spawn } = require("child_process");
const path = require("path");
const { createInterface } = require("readline");

const TransformNodeExecutor = {
  /**
   * Execute transform code (batched — waits for completion).
   */
  execute(inputs, config) {
    return new Promise((resolve, reject) => {
      this._executeStream(inputs, config, {
        onResult(result) { resolve(result); },
        onError(err) { reject(err); },
      });
    });
  },

  /**
   * Execute transform code with real-time streaming.
   * Calls onStdout(line) for each stdout line as Python produces it.
   * Calls onResult(result) with the final result.
   * Calls onError(err) on failure.
   */
  _executeStream(inputs, config, callbacks) {
    const { onStdout, onResult, onError } = callbacks;
    const code = config.code || "";
    const varDefs = config.inputs || {};
    const outputDefs = config.outputs || {};

    const payload = JSON.stringify({
      code,
      inputs,
      var_defs: varDefs,
      output_defs: outputDefs,
    });

    const scriptPath = path.join(__dirname, "..", "..", "python_runner", "run_code.py");
    const python = process.platform === "win32" ? "python" : "python3";
    const child = spawn(python, [scriptPath], { stdio: ["pipe", "pipe", "pipe"] });

    let stderr = "";
    let hasResult = false;
    const timedOut = { current: false };

    // Parse stdout line-by-line as it arrives
    const rl = createInterface({ input: child.stdout });
    rl.on("line", (line) => {
      if (line.startsWith("__STDOUT__:")) {
        const text = line.slice(11);
        onStdout?.(text);
      } else if (line.startsWith("__RESULT__:")) {
        hasResult = true;
        try {
          const resultJson = JSON.parse(line.slice(11));
          onResult?.({
            outputs: resultJson.outputs || {},
            log: { code, stdout: "", result: resultJson.outputs },
            error: resultJson.error || null,
          });
        } catch (e) {
          onError?.(new Error(`Failed to parse result: ${e.message}`));
        }
      }
    });

    child.stderr.on("data", (data) => {
      stderr += data.toString();
    });

    child.on("close", (exitCode) => {
      if (timedOut.current) return;

      if (!hasResult) {
        if (exitCode !== 0) {
          onResult?.({
            outputs: { output: `[Error: Python exited with code ${exitCode}]` },
            log: { code, stdout: "", stderr },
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

    child.stdin.write(payload + "\n");
    child.stdin.end();

    // Timeout after 30 seconds
    setTimeout(() => {
      timedOut.current = true;
      child.kill();
      if (!hasResult) {
        onResult?.({
          outputs: { output: "[Error: Transform execution timed out]" },
          log: { code, stdout: "", stderr },
          error: "Execution timed out after 30 seconds",
        });
      }
    }, 30000);
  },
};

module.exports = TransformNodeExecutor;
