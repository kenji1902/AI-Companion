/**
 * Flow persistence — stores flows in SQLite.
 * Uses Node.js built-in node:sqlite (available since Node 22).
 * Zero external dependencies.
 */
const { DatabaseSync } = require("node:sqlite");
const path = require("path");

const DB_PATH = path.join(__dirname, "..", "data", "companion.db");
const fs = require("fs");
const dir = path.dirname(DB_PATH);
if (!fs.existsSync(dir)) {
  fs.mkdirSync(dir, { recursive: true });
}

const db = new DatabaseSync(DB_PATH);

// Enable WAL mode for better concurrent access
db.exec("PRAGMA journal_mode=WAL");

db.exec(
  `CREATE TABLE IF NOT EXISTS flows (
    id      TEXT PRIMARY KEY,
    name    TEXT NOT NULL DEFAULT 'Main Flow',
    version TEXT NOT NULL DEFAULT '1.0',
    data    TEXT NOT NULL
  )`
);

const insertStmt = db.prepare(
  `INSERT INTO flows (id, name, version, data) VALUES (?, ?, ?, ?)
   ON CONFLICT(id) DO UPDATE SET name=excluded.name, version=excluded.version, data=excluded.data`
);

const selectStmt = db.prepare("SELECT * FROM flows WHERE id = ?");

function loadFlow(flowId = "flow-main") {
  const row = selectStmt.get(flowId);
  if (!row) return null;
  const flow = JSON.parse(row.data);
  flow.id = row.id;
  flow.name = row.name;
  flow.version = row.version;
  return flow;
}

function saveFlow(flow) {
  const flowId = flow.id || "flow-main";
  const name = flow.name || "Main Flow";
  const version = flow.version || "1.0";
  const data = {};
  for (const [k, v] of Object.entries(flow)) {
    if (!["id", "name", "version"].includes(k)) {
      data[k] = v;
    }
  }
  insertStmt.run(flowId, name, version, JSON.stringify(data));
}

module.exports = { loadFlow, saveFlow };
