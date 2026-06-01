const express = require("express");
const router = express.Router();

// Proxy route: forwards AI requests to the Flask Python server
router.post("/:endpoint", async (req, res) => {
  const { endpoint } = req.params;
  const flaskUrl = `${process.env.FLASK_URL || "http://localhost:5000"}/api/${endpoint}`;

  try {
    const flaskRes = await fetch(flaskUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req.body),
    });
    const data = await flaskRes.json();
    res.status(flaskRes.status).json(data);
  } catch (err) {
    res.status(502).json({ error: "Failed to reach AI companion", details: err.message });
  }
});

module.exports = router;
