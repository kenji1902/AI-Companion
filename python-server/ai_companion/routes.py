from flask import Blueprint, request, jsonify, Response, stream_with_context
from flask_sock import Sock
import json
import sqlite3
import os
import sys
import io
import subprocess
import tempfile
import threading
import time
from .node_executor import execute_node

ai_bp = Blueprint("ai", __name__)

# ─── Database ───
DB_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(DB_DIR, "companion.db")


def _get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE IF NOT EXISTS flows ("
        "  id TEXT PRIMARY KEY,"
        "  name TEXT NOT NULL DEFAULT 'Main Flow',"
        "  version TEXT NOT NULL DEFAULT '1.0',"
        "  data TEXT NOT NULL"
        ")"
    )
    conn.commit()
    return conn


def _load_flow(flow_id="flow-main"):
    conn = _get_db()
    row = conn.execute("SELECT * FROM flows WHERE id = ?", (flow_id,)).fetchone()
    conn.close()
    if row is None:
        return None
    flow = json.loads(row["data"])
    flow["id"] = row["id"]
    flow["name"] = row["name"]
    flow["version"] = row["version"]
    return flow


def _save_flow(flow):
    flow_id = flow.get("id", "flow-main")
    name = flow.get("name", "Main Flow")
    version = flow.get("version", "1.0")
    # Strip top-level fields so data contains only nodes + edges
    data = {k: v for k, v in flow.items() if k not in ("id", "name", "version")}
    conn = _get_db()
    conn.execute(
        "INSERT INTO flows (id, name, version, data) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET name=excluded.name, version=excluded.version, data=excluded.data",
        (flow_id, name, version, json.dumps(data)),
    )
    conn.commit()
    conn.close()


# ─── WebSocket clients ───
connected_clients = set()


def _broadcast_flow(flow):
    payload = json.dumps(flow)
    stale = set()
    for client in connected_clients:
        try:
            client.send(payload)
        except Exception:
            stale.add(client)
    connected_clients.difference_update(stale)


def register_ws(sock: Sock):
    @sock.route("/ws")
    def flow_ws(ws):
        connected_clients.add(ws)
        try:
            while True:
                data = ws.receive()
                if data is None:
                    break
        except Exception:
            pass
        finally:
            connected_clients.discard(ws)


@ai_bp.route("/flow/save", methods=["POST"])
def save_flow():
    flow = request.get_json()
    if not flow:
        return jsonify({"error": "No flow data provided"}), 400
    _save_flow(flow)
    _broadcast_flow(flow)
    return jsonify({"status": "ok"})


@ai_bp.route("/flow/load", methods=["GET"])
def load_flow():
    flow = _load_flow()
    if flow is None:
        return jsonify({"error": "No flow found"}), 404
    return jsonify(flow)


@ai_bp.route("/chat", methods=["POST"])
def chat():
    data = request.get_json()
    message = data.get("message", "")
    conversation_id = data.get("conversation_id")
    response = f"Echo from AI companion: {message}"
    return jsonify({"reply": response, "conversation_id": conversation_id})


@ai_bp.route("/node/process", methods=["POST"])
def process_node():
    data = request.get_json()
    node_type = data.get("node_type")
    inputs = data.get("inputs", {})
    return jsonify({
        "node_type": node_type,
        "output": {"result": f"Processed {node_type} with inputs {inputs}"},
    })


@ai_bp.route("/node/execute", methods=["POST"])
def handle_execute_node():
    """Execute a single node with its resolved inputs."""
    body = request.get_json()
    if not body:
        return jsonify({"error": "No data provided"}), 400
    result = execute_node(body)
    return jsonify(result)


@ai_bp.route("/node/execute-stream", methods=["POST"])
def handle_execute_node_stream():
    """Execute a transform node and stream stdout line by line via SSE."""
    body = request.get_json()
    if not body:
        return jsonify({"error": "No data provided"}), 400

    node_id = body.get("node_id", "unknown")
    node_type = body.get("node_type", "")
    node_label = body.get("node_label", node_type)
    inputs = body.get("inputs", {})
    config = body.get("config", {})

    def generate():
        if node_type != "transformNode":
            result = execute_node(body)
            yield f"data: {json.dumps({'type': 'result', 'data': result})}\n\n"
            return

        code = config.get("code", "")
        var_defs = config.get("inputs", {})
        output_defs = config.get("outputs", {})

        # Build local scope
        local_scope = dict(inputs)
        for varname, vardef in (var_defs or {}).items():
            if varname not in local_scope:
                local_scope[varname] = vardef.get("default", "")

        # ─── Stream stdout: capture lines progressively ───
        line_queue = []
        event = threading.Event()

        class StreamOut:
            _buffer = ""

            def write(self, s):
                self._buffer += s
                while "\n" in self._buffer:
                    idx = self._buffer.index("\n")
                    line = self._buffer[:idx]
                    self._buffer = self._buffer[idx + 1:]
                    line_queue.append(line)
                    event.set()

            def flush(self):
                if self._buffer:
                    line_queue.append(self._buffer)
                    self._buffer = ""
                    event.set()

        old_stdout = sys.stdout
        sys.stdout = StreamOut()

        exec_globals = {"__builtins__": __builtins__}
        exec_locals = local_scope.copy()
        error = None
        outputs = {}

        try:
            exec_done = threading.Event()
            exec_result = {}

            def run_exec():
                try:
                    exec(code, exec_globals, exec_locals)
                    exec_result["ok"] = True
                except Exception as e:
                    exec_result["ok"] = False
                    exec_result["error"] = str(e)
                finally:
                    exec_done.set()

            t = threading.Thread(target=run_exec, daemon=True)
            t.start()

            # Yield stdout lines as they arrive
            while not exec_done.is_set() or line_queue:
                if line_queue:
                    lines_to_send = list(line_queue)
                    line_queue.clear()
                    for l in lines_to_send:
                        yield f"data: {json.dumps({'type': 'stdout', 'line': l})}\n\n"
                else:
                    event.wait(timeout=0.05)
                    event.clear()

            if not exec_result.get("ok"):
                error = exec_result.get("error", "Unknown error")
            else:
                for out_name in (output_defs or {}):
                    val = exec_locals.get(out_name, exec_locals.get("result", None))
                    outputs[f"out-{out_name}"] = val
                if not output_defs:
                    outputs["result"] = exec_locals.get("result", None)

        except Exception as e:
            error = str(e)
        finally:
            sys.stdout = old_stdout

        result = {
            "node_id": node_id,
            "node_label": node_label,
            "node_type": node_type,
            "outputs": outputs,
            "execution_log": {"code": code, "stdout": "", "result": outputs},
            "error": error,
        }
        yield f"data: {json.dumps({'type': 'result', 'data': result})}\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
