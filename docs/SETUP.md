# Setup

## Prerequisites

- Node.js >= 18
- Python >= 3.10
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

This starts the React dev server. The Python server needs to be started separately:

```powershell
cd python-server
.venv\Scripts\python run.py
```

- **Python server** on `http://localhost:5000` — all API endpoints + WebSocket
- **React UI** on `http://localhost:3000` — the flow editor

## Architecture

```
React UI (:3000) ──HTTP/WS──> Python FastAPI Server (:5000)
                                   │
                                   ├── Flow CRUD (SQLite persistence)
                                   ├── Node execution (input, llm, transform, output)
                                   ├── Flow execution (topological sort, parallel branches)
                                   ├── WebSocket flow sync (broadcast on save)
                                   └── WebSocket terminal (shell access)
```

The Node.js server (:4000) is optional — it is NOT required for the core flow editor or executor. Python is the primary backend for all API endpoints.

## Troubleshooting

### "Cannot find module" errors

Make sure you've run `npm install` inside `react-ui/`.

### Transform node fails

Make sure Python is installed and available as `python` in your PATH.

```bash
python --version
```

### WebSocket connection fails

- Make sure the Python server is running on port 5000
- The frontend auto-retries every 3 seconds
- Check `netstat -ano | findstr :5000` to see if the port is in use
