"""
FastAPI routes for AI Companion.
Handles flow CRUD, node execution, flow execution (orchestration),
terminal WebSocket, and streaming results via SSE.
"""
import json
import asyncio
import threading
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import StreamingResponse
from .terminal_handler import handle_terminal_ws
from .node_executor import execute_node, execute_node_stream
from .graph_resolver import run_flow as run_flow_orchestrator
from .flow_store import load_flow, save_flow, list_flows

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok", "service": "ai-companion-python"}


@router.get("/flows")
def api_list_flows():
    return list_flows()


@router.get("/flows/{flow_id}")
def api_get_flow(flow_id: str):
    flow = load_flow(flow_id)
    if flow is None:
        return {"error": f"Flow '{flow_id}' not found"}, 404
    return flow


@router.post("/flows/{flow_id}")
async def api_save_flow(flow_id: str, request: Request):
    body = await request.json()
    body["id"] = flow_id
    save_flow(body)
    return {"status": "ok"}


@router.post("/node/execute")
async def api_execute_node(request: Request):
    body = await request.json()
    result = execute_node(body)
    return result


@router.post("/node/execute-stream")
async def api_execute_node_stream(request: Request):
    body = await request.json()

    async def event_stream():
        for event in execute_node_stream(body):
            yield f"data: {json.dumps(event)}\n\n"
            if event.get("type") == "result":
                break

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.post("/flow/run")
async def api_run_flow(request: Request):
    """
    Run a full flow end-to-end with SSE streaming results.
    The flow runs in a background thread. Events (node_start, node_result, stdout)
    are pushed to a thread-safe queue, then the SSE generator reads from it.
    """
    body = await request.json()
    start_node_id = body.get("start_node_id")
    nodes = body.get("nodes", [])
    edges = body.get("edges", [])
    options = body.get("options", {})

    if not start_node_id:
        return {"error": "start_node_id is required"}, 400
    if not nodes:
        return {"error": "nodes is required"}, 400

    async def event_stream():
        from .graph_resolver import build_node_map, wire_edges
        from .graph_utils import get_execution_order
        node_map = build_node_map(nodes)
        wire_edges(node_map, edges)
        order = get_execution_order(start_node_id, node_map)

        yield f"data: {json.dumps({'type': 'order', 'data': order})}\n\n"
        await asyncio.sleep(0)

        event_queue = asyncio.Queue()

        def on_node_start(node_id):
            event_queue.put_nowait({"type": "node_start", "data": {"node_id": node_id}})

        def on_node_result(result):
            event_queue.put_nowait({"type": "node_result", "data": result})

        def on_node_stdout(node_id, line):
            event_queue.put_nowait({"type": "stdout", "data": {"node_id": node_id, "line": line}})

        def run_flow_thread():
            """Run the flow synchronously in a background thread."""
            try:
                from .graph_resolver import build_branch_tree
                branch_tree, node_to_branch, splitter_nodes, join_nodes = build_branch_tree(node_map)
                plan = _build_plan_from_order(order, branch_tree, node_to_branch, splitter_nodes, join_nodes)
                options_with_plan = {**options, "plan": plan}
                run_flow_orchestrator(
                    start_node_id, nodes, edges, options_with_plan,
                    {"on_node_start": on_node_start, "on_node_result": on_node_result, "on_node_stdout": on_node_stdout},
                )
            except Exception as e:
                event_queue.put_nowait({"type": "error", "data": {"error": str(e)}})
            finally:
                event_queue.put_nowait({"type": "complete", "data": {}})

        thread = threading.Thread(target=run_flow_thread, daemon=True)
        thread.start()

        while True:
            event = await event_queue.get()
            yield f"data: {json.dumps(event)}\n\n"
            await asyncio.sleep(0)
            if event["type"] in ("complete", "error"):
                break

                thread.join(timeout=5)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


def _build_plan_from_order(order, branch_tree, node_to_branch, splitter_nodes, join_nodes):
    """Build an execution plan (list of steps) from a pre-computed full order."""
    # Collect all nodes that belong to any branch (including orphaned join downstream nodes)
    all_branch_nodes = set()
    for tree in branch_tree.values():
        for branch_entry in tree["branches"]:
            all_branch_nodes.update(branch_entry["nodes"])

    plan = []
    for nid in order:
        if nid in splitter_nodes:
            plan.append({"type": "node", "node_id": nid})
            tree = branch_tree.get(nid)
            if tree:
                branches_plan = []
                for branch_entry in tree["branches"]:
                    branches_plan.append({
                        "handle": branch_entry["handle"],
                        "nodes": list(branch_entry["nodes"]),
                        "join_node_id": branch_entry["join_node_id"],
                    })
                plan.append({
                    "type": "parallel_branches",
                    "splitter_id": nid,
                    "branches": branches_plan,
                })
        elif nid not in all_branch_nodes:
            plan.append({"type": "node", "node_id": nid})
    return plan


def register_websocket_routes(app):
    from fastapi import APIRouter
    ws_router = APIRouter()

    @ws_router.websocket("/ws/terminal")
    async def terminal_ws(websocket: WebSocket):
        await websocket.accept()
        await handle_terminal_ws(websocket)

    app.include_router(ws_router)

