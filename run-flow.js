/**
 * CLI script to run the current saved flow.
 * Usage: node run-flow.js [startNodeId]
 *
 * Reads the latest saved flow from SQLite and runs it via
 * the Python server's flow execution endpoint.
 */

const path = require("path");
const fs = require("fs");

const PYTHON_URL = process.env.PYTHON_SERVER_URL || "http://localhost:5000";

// Load the database using Node's built-in sqlite
const { DatabaseSync } = require("node:sqlite");
const dbPath = path.join(__dirname, "python-server", "data", "companion.db");

if (!fs.existsSync(dbPath)) {
  console.error("Flow database not found at:", dbPath);
  console.error("Save a flow first via the UI.");
  process.exit(1);
}

async function main() {
  const db = new DatabaseSync(dbPath);
  db.exec("PRAGMA journal_mode=WAL");

  // Get the latest flow
  const row = db.prepare("SELECT id, name, data FROM flows ORDER BY rowid DESC LIMIT 1").get();
  db.close();

  if (!row) {
    console.error("No saved flow found in database.");
    process.exit(1);
  }

  let nodes, edges;
  try {
    const data = JSON.parse(row.data);
    nodes = data.nodes || [];
    edges = data.edges || [];
  } catch (e) {
    console.error("Failed to parse flow data:", e.message);
    process.exit(1);
  }

  const flowName = row.name || "untitled";

  if (nodes.length === 0) {
    console.error(`Flow "${flowName}" has no nodes.`);
    process.exit(1);
  }

  // Find terminal node (output) to run end-to-end
  const startNodeId = process.argv[2] || findTerminalNode(nodes, edges);
  if (!startNodeId) {
    console.error("Could not determine terminal node. Specify one as argument.");
    console.error("Available nodes:", nodes.map(n => `  ${n.id} (${n.type})`).join("\n"));
    process.exit(1);
  }

  const startNode = nodes.find(n => n.id === startNodeId);
  console.log(`\nRunning flow "${flowName}"`);
  console.log(`Start node: ${startNodeId} (${startNode?.type || "unknown"})`);
  console.log(`Total nodes: ${nodes.length}`);
  console.log(`Total edges: ${edges.length}`);
  console.log("─".repeat(50));

  try {
    // Call the Python server
    const res = await fetch(`${PYTHON_URL}/api/flow/run`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        start_node_id: startNodeId,
        nodes,
        edges,
        options: {},
      }),
    });

    if (!res.ok) {
      throw new Error(`Server returned ${res.status}`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";

      for (const line of lines) {
        if (line.startsWith("data: ")) {
          try {
            const msg = JSON.parse(line.slice(6));
            switch (msg.type) {
              case "node_start":
                console.log(`\n▶ Executing: ${msg.data.node_id}`);
                break;
              case "node_result": {
                const result = msg.data;
                const outputs = result.outputs || {};
                const outputSummary = Object.entries(outputs)
                  .map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v).slice(0, 100) : String(v).slice(0, 100)}`)
                  .join(", ");
                console.log(`  ✓ ${result.node_id} (${result.node_type})`);
                if (outputSummary) console.log(`    Outputs: ${outputSummary}`);
                if (result.error) console.log(`    Error: ${result.error}`);
                if (result._skipped) console.log(`    (skipped — used cached result)`);
                break;
              }
              case "stdout":
                process.stdout.write(`  [${msg.data.node_id}] ${msg.data.line}\n`);
                break;
              case "complete":
                console.log("\n" + "─".repeat(50));
                console.log("Flow completed successfully!");
                break;
              case "error":
                console.error("\nFlow execution failed:", msg.data.error);
                break;
            }
          } catch (e) {
            // skip unparseable
          }
        }
      }
    }
  } catch (err) {
    console.error("\nFlow execution failed:", err.message);
    process.exit(1);
  }
}

function findTerminalNode(nodes, edges) {
  const outputNode = nodes.find(n => n.type === "outputNode");
  if (outputNode) return outputNode.id;

  const sourceIds = new Set(edges.map(e => e.source));
  for (const node of nodes) {
    if (!sourceIds.has(node.id)) return node.id;
  }

  return null;
}

main().catch(console.error);
