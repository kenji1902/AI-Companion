"""
FastAPI routes for AI Companion.
Now only handles the terminal WebSocket.
All other logic (flow CRUD, node execution, WebSocket sync)
has been moved to the Node.js server.
"""
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from .terminal_handler import handle_terminal_ws

router = APIRouter()

# Keep a simple health check
@router.get("/health")
def health():
    return {"status": "ok", "service": "ai-companion-python"}
# ─── WebSocket routes ───
def register_websocket_routes(app):
    from fastapi import APIRouter

    ws_router = APIRouter()

    @ws_router.websocket("/ws/terminal")
    async def terminal_ws(websocket: WebSocket):
        await websocket.accept()
        await handle_terminal_ws(websocket)

    app.include_router(ws_router)

