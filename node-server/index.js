const express = require("express");
const cors = require("cors");
const dotenv = require("dotenv");

dotenv.config();

const app = express();
const PORT = process.env.NODE_PORT || 4000;

app.use(cors());
app.use(express.json());

// Routes
const aiRoutes = require("./src/routes/ai");
app.use("/api/ai", aiRoutes);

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

app.listen(PORT, () => {
  console.log(`Node server running on port ${PORT}`);
});
