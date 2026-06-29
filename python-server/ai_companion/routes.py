"""
FastAPI routes for AI Companion.
Handles flow CRUD, flow compilation/execution,
terminal WebSocket, and streaming results via SSE.
"""
import json
import asyncio
import threading
import queue
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import StreamingResponse
from .utils.terminal_handler import handle_terminal_ws
from .compiler import PipelineCompiler
from .utils.flow_store import load_flow, save_flow, list_flows, delete_flow
from .utils.devices import get_all_devices

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok", "service": "ai-companion-python"}


@router.get("/devices")
def api_list_devices():
    """List available audio, camera, and monitor devices on this machine."""
    return get_all_devices()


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


@router.delete("/flows/{flow_id}")
def api_delete_flow(flow_id: str):
    delete_flow(flow_id)
    return {"status": "ok", "deleted": flow_id}


@router.post("/flow/compile")
async def api_compile_flow(request: Request):
    """
    Compile a flow graph into an executable Python script.
    Returns the generated source code without executing it.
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

    try:
        compiler = PipelineCompiler()
        script = compiler.compile(start_node_id, nodes, edges, options)
        return {
            "status": "ok",
            "script": script,
            "node_count": len(nodes),
            "edge_count": len(edges),
        }
    except Exception as e:
        return {"error": str(e)}, 500


@router.post("/flow/run")
async def api_run_flow(request: Request):
    """
    Run a full flow end-to-end with SSE streaming results.
    Uses the PipelineCompiler to generate an executable script,
    then runs it in a background thread with callback instruments.
    Events (node_start, node_result) are pushed to a thread-safe queue,
    then the SSE generator reads from it.
    """
    body = await request.json()
    start_node_id = body.get("start_node_id")
    nodes = body.get("nodes", [])
    edges = body.get("edges", [])
    options = body.get("options", {})
    if "run_all" not in options:
        options["run_all"] = True

    if not start_node_id:
        return {"error": "start_node_id is required"}, 400
    if not nodes:
        return {"error": "nodes is required"}, 400

    async def event_stream():
        # First, send the execution order
        from .utils.graph_utils import get_execution_order, build_node_map, wire_edges
        node_map = build_node_map(nodes)
        wire_edges(node_map, edges)
        order = get_execution_order(start_node_id, node_map)

        yield f"data: {json.dumps({'type': 'order', 'data': order}, default=str)}\n\n"
        await asyncio.sleep(0)

        # Compile the flow
        compiler = PipelineCompiler()
        try:
            script = compiler.compile(start_node_id, nodes, edges, options)
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'data': {'error': f'Compilation failed: {e}'}}, default=str)}\n\n"
            return

        event_queue = queue.Queue()  # thread-safe Queue (callbacks fire from background thread)
        flow_ns = {}  # Will hold the compiled script's namespace

        def on_node_start(node_id):
            event_queue.put({"type": "node_start", "data": {"node_id": node_id}})

        def on_node_result(result):
            # Debug: log collector bundle
            if result.get("node_type") == "collectorNode":
                import sys
                print(f"[BACKEND] collector result outputs: {result.get('outputs', {})}", file=sys.stderr)
            # Resolve any Future objects in the result for SSE serialization
            # without mutating the original results dict (which compiled code still uses).
            if "outputs" in result:
                from .compiler_helpers.transform_helper import _resolve_async_output
                resolved_outputs = _resolve_async_output(result["outputs"])
                # Clone the result dict so we don't mutate the original
                safe_result = dict(result)
                safe_result["outputs"] = resolved_outputs
                event_queue.put({"type": "node_result", "data": safe_result})
            else:
                event_queue.put({"type": "node_result", "data": result})

        def on_node_stdout(node_id, line):
            event_queue.put({"type": "stdout", "data": {"node_id": node_id, "line": line}})

        def on_node_tts(node_id, token, tts_model="", tts_voice=""):
            event_queue.put({
                "type": "tts",
                "data": {
                    "node_id": node_id,
                    "token": token,
                    "model": tts_model,
                    "voice": tts_voice,
                }
            })

        def run_compiled_thread():
            """Execute the compiled script in a background thread."""
            nonlocal flow_ns
            # Create a stop_event for cancellation
            _stop_event = threading.Event()
            flow_ns["_stop_event"] = _stop_event
            try:
                exec(script, flow_ns)
                flow_ns["compiled_flow"](
                    results=None,
                    _callbacks={
                        "on_node_start": on_node_start,
                        "on_node_result": on_node_result,
                        "on_node_stdout": on_node_stdout,
                        "on_node_tts": on_node_tts,
                    },
                    stop_event=_stop_event,
                )
            except Exception as e:
                event_queue.put({"type": "error", "data": {"error": str(e)}})
            finally:
                # Cleanup mic streams to release audio hardware
                cleanup_mic = flow_ns.get("_cleanup_mic_streams")
                if cleanup_mic:
                    try:
                        cleanup_mic()
                    except Exception:
                        pass
                # Cleanup scope persistent state
                cleanup_scope = flow_ns.get("_scope_clear_persist")
                if cleanup_scope:
                    try:
                        cleanup_scope()
                    except Exception:
                        pass
                event_queue.put({"type": "complete", "data": {}})

        thread = threading.Thread(target=run_compiled_thread, daemon=True)
        thread.start()

        try:
            done = False
            while not done:
                # Poll thread-safe Queue from async context
                while not event_queue.empty():
                    event = event_queue.get_nowait()
                    yield f"data: {json.dumps(event, default=str)}\n\n"
                    if event["type"] in ("complete", "error"):
                        done = True
                        break
                await asyncio.sleep(0.01)  # small sleep to yield to event loop
        except asyncio.CancelledError:
            # Client disconnected — stop the persistent flow
            # Set the module-level _flow_stop_event to signal all running threads
            if "_flow_stop_event" in flow_ns:
                flow_ns["_flow_stop_event"].set()
            # Also set the stop_event passed to compiled_flow() if it exists
            if "_stop_event" in flow_ns:
                flow_ns["_stop_event"].set()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


def register_websocket_routes(app):
    from fastapi import APIRouter
    ws_router = APIRouter()

    @ws_router.websocket("/ws/terminal")
    async def terminal_ws(websocket: WebSocket):
        await websocket.accept()
        await handle_terminal_ws(websocket)

    app.include_router(ws_router)

