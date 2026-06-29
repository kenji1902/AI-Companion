"""
Flow persistence — stores flows in SQLite.
Uses Python's built-in sqlite3 module.
The DB lives in python-server/data/ — Python owns the data.
"""

import json
import os
import sqlite3
from pathlib import Path

# Python owns the data
DB_DIR = Path(__file__).resolve().parent.parent.parent / "data"
DB_PATH = DB_DIR / "companion.db"


def _get_db():
    """Get a database connection (WAL mode for concurrent access)."""
    DB_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(DB_PATH))
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute(
        """CREATE TABLE IF NOT EXISTS flows (
            id      TEXT PRIMARY KEY,
            name    TEXT NOT NULL DEFAULT 'Main Flow',
            version TEXT NOT NULL DEFAULT '1.0',
            data    TEXT NOT NULL
        )"""
    )
    return db


def load_flow(flow_id="flow-main"):
    """Load a flow from the database. Returns None if not found."""
    db = _get_db()
    try:
        row = db.execute(
            "SELECT id, name, version, data FROM flows WHERE id = ?",
            (flow_id,),
        ).fetchone()
        if not row:
            return None
        flow = json.loads(row["data"])
        flow["id"] = row["id"]
        flow["name"] = row["name"]
        flow["version"] = row["version"]
        return flow
    finally:
        db.close()


def save_flow(flow):
    """Save a flow to the database."""
    flow_id = flow.get("id", "flow-main")
    name = flow.get("name", "Main Flow")
    version = flow.get("version", "1.0")

    # Extract only nodes and edges (not metadata)
    data = {}
    for k, v in flow.items():
        if k not in ("id", "name", "version"):
            data[k] = v

    db = _get_db()
    try:
        db.execute(
            """INSERT INTO flows (id, name, version, data) VALUES (?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET name=excluded.name, version=excluded.version, data=excluded.data""",
            (flow_id, name, version, json.dumps(data)),
        )
        db.commit()
    finally:
        db.close()


def list_flows():
    """List all saved flows (id and name only)."""
    db = _get_db()
    try:
        rows = db.execute(
            "SELECT id, name, version FROM flows ORDER BY rowid DESC"
        ).fetchall()
        return [{"id": r["id"], "name": r["name"], "version": r["version"]} for r in rows]
    finally:
        db.close()


def delete_flow(flow_id="flow-main"):
    """Delete a flow from the database. No-op if not found."""
    db = _get_db()
    try:
        db.execute("DELETE FROM flows WHERE id = ?", (flow_id,))
        db.commit()
    finally:
        db.close()
