from flask import Blueprint, request, jsonify, Response, stream_with_context
from flask_sock import Sock
import json
import sqlite3
import os
from .node_executor import execute_node, execute_node_stream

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
    """Execute a node with streaming stdout via SSE.
    Delegates to the executor's execute_stream() method,
    so no type-checking switch is needed here.
    """
    body = request.get_json()
    if not body:
        return jsonify({"error": "No data provided"}), 400

    def generate():
        for event in execute_node_stream(body):
            yield f"data: {json.dumps(event)}\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
