# Setup

## Prerequisites

- Node.js >= 18
- Python >= 3.10
- pip

## Quick Install

One command installs everything (creates Python venv, installs all deps):

```bash
npm run install:all
```

## Step-by-Step Install

```bash
# 1. Create the Python virtual environment
npm run install:venv

# 2. Install Python dependencies (inside .venv)
npm run install:python

# 3. Install Node.js server dependencies
npm run install:node

# 4. Install React UI dependencies
npm run install:react
```

## Manual venv Activation

```powershell
python-server\.venv\Scripts\Activate.ps1
```

## Environment Variables

```bash
cp python-server/.env.example python-server/.env
cp node-server/.env.example node-server/.env
```

| Variable | Default | Description |
|---|---|---|
| `FLASK_HOST` | `0.0.0.0` | Flask server bind address |
| `FLASK_PORT` | `5000` | Flask server port |
| `FLASK_DEBUG` | `true` | Enable Flask debug mode |
| `NODE_PORT` | `4000` | Node.js server port |
| `FLASK_URL` | `http://localhost:5000` | Flask server URL (Node proxies here) |

## Development

Run all three services concurrently:

```bash
npm run dev
```

Or run them individually:

```bash
npm run dev:python   # Flask server on :5000 (uses .venv automatically)
npm run dev:node     # Node server on :4000
npm run dev:react    # React UI on :3000
```

## Production Build

```bash
npm run build:react   # Build the React UI
npm start             # Start Python + Node servers (serves the React build)
```

## Troubleshooting

### "flask-sock" module not found

```bash
cd python-server
.venv\Scripts\python -m pip install flask-sock
```

### WebSocket connection fails

1. Make sure the Flask server is running (`npm run dev:python`)
2. Check port 5000 isn't in use: `netstat -ano | findstr :5000`
3. The frontend auto-retries every 3 seconds

### CORS errors

The Flask server has `CORS(app, origins="*")` configured. If you see CORS errors, check the server logs for a 500 error — the CORS headers won't be returned if the request handler itself throws an exception.

### File lock errors (Windows, old JSON file approach)

The old `flow.json` file-based save could fail on Windows with `PermissionError`. The current code uses SQLite which handles concurrent writes properly. If you still have a `flow.json.tmp` artifact, delete it:

```bash
Remove-Item python-server/flow.json.tmp
```
