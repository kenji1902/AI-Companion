# Save & Load Logic

## Trigger Map

Every user action that modifies the flow triggers a save. Below is every trigger, how it fires, and the timing.

| Trigger | Timing | Function | Net effect |
|---|---|---|---|
| Drop a node on canvas | Immediate | `saveImmediately()` | POST `/api/flow/save` |
| Drag a node to new position | Debounced 500ms | `triggerSave()` | debounce → POST |
| Connect two nodes | Immediate | `saveImmediately()` | POST |
| Delete an edge | Immediate | `saveImmediately()` | POST |
| Type in sidebar label | Debounced 500ms | `triggerSave()` | debounce → POST |
| Edit in Monaco code editor | Debounced 500ms | `triggerSave()` | debounce → POST |
| Add/remove a variable | Debounced 500ms | `triggerSave()` | debounce → POST |
| Close the code modal | Immediate | `saveImmediately()` | flush debounce + POST |
| Click "Save" button | Immediate | `saveImmediately()` | POST |

## Frontend (React)

### Files
- `react-ui/src/services/api.js` — HTTP functions + WebSocket client
- `react-ui/src/services/serializer.js` — Converts ReactFlow state ↔ FlowDocument
- `react-ui/src/App.js` — Orchestrates saves, handles remote updates

### Debounce vs Immediate

```javascript
// Immediate save — used for drops, connects, deletes, explicit save
const saveImmediately = useCallback(() => {
  cancelSave();          // Cancel any pending debounced save
  doSave();              // Execute save right now
}, [cancelSave, doSave]);

// Debounced save — used for typing, dragging, code edits
const triggerSave = useCallback(() => {
  setSaveStatus("unsaved");
  localEditRef.current = true;
  debounceSave(doSave, 500);   // Wait 500ms of inactivity
  setTimeout(() => { localEditRef.current = false; }, 1000);
}, [debounceSave, doSave]);
```

### doSave — the actual work

```javascript
const doSave = useCallback(() => {
  const flow = serializeFlow(nodesRef.current, edgesRef.current);
  flow.name = flowNameRef.current;
  setSaveStatus("saving");
  localEditRef.current = true;
  saveFlow(flow)
    .then(() => setSaveStatus("saved"))
    .catch(() => setSaveStatus("error"))
    .finally(() => { localEditRef.current = false; });
}, []);
```

Key design: `doSave` reads state from refs (`nodesRef`, `edgesRef`, `flowNameRef`) instead of closures, so it never captures stale data.

### Serializer

`serializeFlow(nodes, edges)` converts ReactFlow's internal state to the canonical FlowDocument JSON.

It strips out runtime-only fields (`onUpdate`, `openModal`) and normalizes transform node variables/inputs.

`deserializeFlow(flow)` reverses the conversion, reconstructing ReactFlow nodes with the correct `data` shape.

### Save Status States

| Status | Meaning | Shown in sidebar |
|---|---|---|
| `"saved"` | Last save succeeded | "Saved" (green) |
| `"saving"` | Save request in-flight | "Saving..." |
| `"unsaved"` | Changes pending, debounce timer running | "Unsaved changes" |
| `"error"` | Save request failed (network, server error) | "Save error" |

## Backend (Python Flask)

### Endpoints

**POST** `/api/flow/save`
- Receives the full FlowDocument JSON
- Writes to SQLite (`INSERT ... ON CONFLICT DO UPDATE`)
- Broadcasts to all WebSocket clients
- Returns `{ "status": "ok" }`

**GET** `/api/flow/load`
- Reads from SQLite
- Returns 404 if no flow exists (first load)
- Returns the full FlowDocument JSON

### SQLite Write

```python
def _save_flow(flow):
    flow_id = flow.get("id", "flow-main")
    name = flow.get("name", "Main Flow")
    version = flow.get("version", "1.0")
    # Strip top-level fields — only nodes + edges go into data
    data = {k: v for k, v in flow.items() if k not in ("id", "name", "version")}
    conn = _get_db()
    conn.execute(
        "INSERT INTO flows (id, name, version, data) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET name=excluded.name, version=excluded.version, data=excluded.data",
        (flow_id, name, version, json.dumps(data)),
    )
    conn.commit()
    conn.close()
```

The `Upsert` pattern (ON CONFLICT DO UPDATE) ensures:
- First save → INSERT a new row
- Subsequent saves → UPDATE the existing row
- No duplicate keys, no race conditions

### SQLite Read

```python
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
```

The top-level fields (`id`, `name`, `version`) are reconstructed from columns, while `nodes`/`edges` come from the JSON `data` column.

## Deep Dive: The Debounce Hook

```javascript
function useDebounce() {
  const timerRef = useRef(null);
  const cancel = useCallback(() => {
    clearTimeout(timerRef.current);
    timerRef.current = null;
  }, []);
  const debounce = useCallback((fn, ms) => {
    cancel();
    timerRef.current = setTimeout(fn, ms);
  }, [cancel]);
  return { debounce, cancel };
}
```

This is simpler and more reliable than the earlier `debounce()` utility function because:
1. No closure trapping — `fn` is whatever is passed at call time
2. `cancel` always works, clearing the current timer
3. No stale `flush()` pattern to worry about
