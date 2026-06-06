# Save & Load Logic

## Trigger Map

| Trigger | Timing | Action |
|---|---|---|
| Drop a node on canvas | Immediate | POST `/flows/{flow_id}` |
| Drag a node | Debounced 500ms | POST after debounce |
| Connect two nodes | Immediate | POST |
| Delete an edge | Immediate | POST |
| Type in sidebar label | Debounced 500ms | POST after debounce |
| Edit in Monaco code editor | Debounced 500ms | POST after debounce |
| Close the code modal | Immediate | POST |
| Click "Save" button | Immediate | POST |

## Frontend

**File:** `react-ui/src/services/api.js` — HTTP functions
**File:** `react-ui/src/services/serializer.js` — ReactFlow state ↔ FlowDocument

The frontend serializes ReactFlow nodes/edges into the canonical FlowDocument JSON format and POSTs it to the Python server. Debounced saves wait 500ms of inactivity before sending.

## Backend

**File:** `python-server/ai_companion/flow_store.py`

### SQLite Schema

```sql
CREATE TABLE flows (
  id      TEXT PRIMARY KEY,
  name    TEXT NOT NULL,
  version TEXT NOT NULL,
  data    TEXT NOT NULL    -- JSON string of { nodes: [...], edges: [...] }
);
```

### Save

`save_flow(flow)` — upserts the flow document. `id`, `name`, `version` are separate columns; `nodes` + `edges` go into the `data` JSON column.

### Load

`load_flow(flow_id)` — reads from SQLite, reconstructs the FlowDocument by merging column fields with the parsed JSON `data`.

### List

`list_flows()` — returns all flow IDs and names.
