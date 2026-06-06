# Server Commands

## Starting Servers

### Python Server (backend - port 5000)
```powershell
cd python-server
.venv\Scripts\python.exe run.py
```

### React UI (frontend - port 3000)
```powershell
cd react-ui
npm start
```

### Node.js Server (collaboration - port 4000)
```powershell
cd node-server
node server.js
```

---

## Killing Servers

### Kill all Python processes
```powershell
Get-Process -Name "python" -ErrorAction SilentlyContinue | Stop-Process -Force
```

### Kill all Node.js processes
```powershell
Get-Process -Name "node" -ErrorAction SilentlyContinue | Stop-Process -Force
```

### Check which ports are in use
```powershell
netstat -ano | findstr ":5000 :4000 :3000"
```

### Kill a specific process by port
```powershell
# Find PID using a port
netstat -ano | findstr ":5000"
# Then kill it
Stop-Process -Id <PID> -Force
```
