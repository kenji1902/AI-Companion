# WebSocket Real-Time Sync

## Overview

When one user saves a flow, the Python FastAPI server broadcasts the updated FlowDocument to **all other connected WebSocket clients**. Edits appear live in other browser tabs or other users' browsers.

```
User A                         Python FastAPI                   User B
  │                              │                              │
  │── POST /flows/flow-main ────→│                              │
  │    (writes to SQLite)        │                              │
  │                              │── ws://server:5000/ws ──────→│
  │                              │    (broadcast flow JSON)     │
  │                              │                              │
  │                              │                              │←── deserializeFlow()
  │                              │                              │── setNodes() / setEdges()
  │                              │                              │── canvas updates live
```

## Connection Details

**Endpoint:** `ws://localhost:5000/ws`

**Frontend:** `react-ui/src/services/api.js` → `connectFlowWS(onFlow)`

Auto-reconnects every 3 seconds on disconnect.

## Backend (FastAPI)

**File:** `python-server/ai_companion/routes.py`

The `/ws` WebSocket endpoint tracks connected clients. When a flow is saved via `POST /flows/{flow_id}`, the server broadcasts the updated flow to all connected clients.

## Conflict Prevention

`localEditRef` prevents remote updates from overwriting local edits a user is actively making. When a user is typing (debounce timer active), incoming remote updates are ignored. Once the save completes, `localEditRef` clears and remote updates are applied normally.
