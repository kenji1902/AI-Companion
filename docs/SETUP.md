# Setup

## Prerequisites

- Node.js >= 18
- Python >= 3.10 (only needed for transform node code execution — optional otherwise)
- pip

## Quick Install

```bash
npm run install:all
```

This installs Node.js server and React UI dependencies in one go.

## Step-by-Step Install

```bash
# 1. Install Node.js server dependencies
npm run install:node

# 2. Install React UI dependencies
npm run install:react

# (Optional) Install Python dependencies if using transform nodes
cd python-server
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

## Environment Variables

No `.env` file is required by default. The server runs on port 4000.

| Variable | Default | Description |
|---|---|---|
| `NODE_PORT` | `4000` | Node.js server port |

## Development

```bash
npm run dev
```

This starts both the Node.js server and React dev server concurrently:

- **Node.js server** on `http://localhost:4000` — all API endpoints + WebSocket
- **React UI** on `http://localhost:3000` — the flow editor

Or run them individually:

```bash
npm run dev:node     # Node server on :4000
npm run dev:react    # React UI on :3000
npm run dev:python   # Python server on :5000 (optional, terminal only)
```

## Production Build

```bash
npm run build:react   # Build the React UI into react-ui/build/
npm start             # Start Node server (serves the built React app)
```

## Architecture

```
React UI (:3000) ──HTTP/WS──> Node.js Server (:4000)
                                   │
                                   ├── Flow CRUD (JSON file storage)
                                   ├── Node execution (input, llm, output)
                                   ├── Transform execution ──subprocess──> Python
                                   ├── WebSocket flow sync
                                   └── WebSocket terminal ──subprocess──> Shell
```

The Python server (:5000) is now optional — it only provides a terminal WebSocket. The Node.js server has its own built-in terminal handler, so Python is only required for transform node code execution.

## Troubleshooting

### "Cannot find module" errors

Make sure you've run `npm run install:node` from the root or `npm install` inside `node-server/`.

### Transform node fails

Make sure Python is installed and available as `python` in your PATH. Test it:

```bash
python --version
```

### WebSocket connection fails

- Make sure the Node.js server is running on port 4000
- The frontend auto-retries every 3 seconds
- Check `netstat -ano | findstr :4000` to see if the port is in use
