const express = require("express");
const cors = require("cors");
const dotenv = require("dotenv");
const { WebSocketServer } = require("ws");
const http = require("http");
const { handleTerminal } = require("./src/terminal");
const { addClient, removeClient } = require("./src/wsClients");
const { reactiveEngine } = require("./src/reactiveEngine");

dotenv.config();

const app = express();
const PORT = process.env.NODE_PORT || 4000;

app.use(cors());
app.use(express.json({ limit: "10mb" }));

// ─── HTTP Routes ───

// Flow persistence
const flowRoutes = require("./src/routes/flow");
app.use("/api/flow", flowRoutes);

// Node execution
const nodeRoutes = require("./src/routes/node");
app.use("/api/node", nodeRoutes);

// Chat
app.post("/api/chat", (req, res) => {
  const message = req.body?.message || "";
  const conversationId = req.body?.conversation_id;
  res.json({
    reply: `Echo from AI companion: ${message}`,
    conversation_id: conversationId,
  });
});

app.get("/health", (req, res) => {
  res.json({ status: "ok", service: "node-server" });
});

// Serve the React build in production
if (process.env.NODE_ENV === "production") {
  app.use(express.static("../react-ui/build"));
  app.get("*", (req, res) => {
    res.sendFile("index.html", { root: "../react-ui/build" });
  });
}

// ─── WebSocket ───
const server = http.createServer(app);
const wss = new WebSocketServer({ noServer: true });

server.on("upgrade", (request, socket, head) => {
  const url = new URL(request.url, `http://${request.headers.host}`);

  if (url.pathname === "/ws") {
    wss.handleUpgrade(request, socket, head, (ws) => {
      console.log("Flow sync WebSocket connected");
      ws.on("close", () => removeClient(ws));
      ws.on("error", () => removeClient(ws));
      addClient(ws);
    });
  } else if (url.pathname === "/ws/terminal") {
    wss.handleUpgrade(request, socket, head, (ws) => {
      console.log("Terminal WebSocket connected");
      handleTerminal(ws);
    });
  } else {
    socket.destroy();
  }
});

server.listen(PORT, () => {
  // Initialize reactive engine with saved outputs
  reactiveEngine.initFromFlow("flow-main");

  console.log(`Node server running on port ${PORT}`);
  console.log(`Flow APIs at http://localhost:${PORT}/api/flow`);
  console.log(`Node execution at http://localhost:${PORT}/api/node`);
  console.log(`WebSocket flow sync at ws://localhost:${PORT}/ws`);
  console.log(`WebSocket terminal at ws://localhost:${PORT}/ws/terminal`);
});
