# FlowDocument Schema

This is the **canonical data format** shared between the React frontend and Python backend. It describes a complete flow graph (nodes + edges).

## Top-Level Fields

```json
{
  "id": "flow-main",
  "name": "Main Flow",
  "version": "1.0",
  "nodes": [ ... ],
  "edges": [ ... ]
}
```

| Field | Type | Description |
|---|---|---|
| `id` | string | Primary key in SQLite. Default: `"flow-main"` |
| `name` | string | User-visible flow name, editable in sidebar |
| `version` | string | Schema version for future migrations |
| `nodes` | array | Array of FlowNode objects |
| `edges` | array | Array of FlowEdge objects |

## Node Object

```json
{
  "id": "transformNode-1710000001",
  "type": "transformNode",
  "label": "Transform",
  "description": "Does some math",
  "position": { "x": 400, "y": 200 },
  "config": {
    "inputs": {
      "var1": { "type": "any", "default": "" },
      "var2": { "type": "any", "default": "42" }
    },
    "outputs": {
      "result": { "type": "any" }
    },
    "code": "result = int(var1) + int(var2)"
  }
}
```

| Field | Type | Description |
|---|---|---|
| `id` | string | Unique ID, generated as `{type}-{timestamp}` |
| `type` | string | One of: `inputNode`, `llmNode`, `transformNode`, `outputNode` |
| `label` | string | Display label on the node |
| `description` | string | Optional description |
| `position` | object | `{ x: number, y: number }` — canvas position |
| `config` | object | Type-specific configuration |

### Config by Node Type

**inputNode / llmNode / outputNode** — `config` is typically empty or reserved for future use.

**transformNode** — `config` contains:

| Sub-field | Type | Description |
|---|---|---|
| `inputs` | object | Variable definitions keyed by name: `{ name: { type, default } }` |
| `outputs` | object | Output definitions keyed by name: `{ name: { type } }` |
| `code` | string | Python code to execute (future) |

## Edge Object

```json
{
  "id": "reactflow__edge-abc123",
  "source": "inputNode-123",
  "sourceHandle": "output",
  "target": "transformNode-456",
  "targetHandle": "var-var1"
}
```

| Field | Type | Description |
|---|---|---|
| `id` | string | ReactFlow edge ID |
| `source` | string | Source node ID |
| `sourceHandle` | string | Handle on the source node |
| `target` | string | Target node ID |
| `targetHandle` | string | Handle on the target node |

## Storage in SQLite

The server stores flows in `python-server/companion.db`:

```sql
CREATE TABLE flows (
  id      TEXT PRIMARY KEY,   -- "flow-main"
  name    TEXT NOT NULL,       -- "Main Flow"
  version TEXT NOT NULL,       -- "1.0"
  data    TEXT NOT NULL        -- JSON string of { nodes: [...], edges: [...] }
);
```

`id`, `name`, `version` are separate columns so they can be indexed/queried.
`nodes` + `edges` are packed into the `data` JSON string for simplicity.

## Migration Path

To switch from SQLite to PostgreSQL:
1. Create a `flows` table with the same schema
2. Replace `_get_db()` in `routes.py` with a `psycopg2` connection
3. The FlowDocument schema and all frontend code stays identical — zero changes needed.
