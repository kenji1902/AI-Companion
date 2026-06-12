param(
  [int[]]$Ports = @(3000, 4000, 5000, 5010),
  [switch]$All = $false
)

if ($All) {
  $Ports = @(3000, 4000, 5000, 5010)
}

$found = $false

Write-Host "=== AI Companion - Kill Servers ==="
Write-Host "Targeting ports: $($Ports -join ', ')"
Write-Host ""

# Kill by port (LISTENING)
foreach ($port in $Ports) {
  $conn = netstat -ano | Select-String "LISTENING" | Select-String ":$port "

  if ($conn) {
    foreach ($line in $conn) {
      $parts = $line -split '\s+'
      $processId = $parts[-1]

      $proc = Get-Process -Id $processId -ErrorAction SilentlyContinue
      if ($proc) {
        Write-Host "Killing PID $processId ($($proc.ProcessName)) on port $port"
        Stop-Process -Id $processId -Force
        Start-Sleep -Milliseconds 500
        $stillAlive = Get-Process -Id $processId -ErrorAction SilentlyContinue
        if ($stillAlive) {
          Write-Host "  Retrying PID $processId..."
          Stop-Process -Id $processId -Force
          Start-Sleep -Milliseconds 500
        }
        $found = $true
      }
    }
  } else {
    Write-Host "Port $port : No process found"
  }
}

# Final aggressive sweep (all connection states)
Write-Host ""
Write-Host "Final sweep on all ports..."
foreach ($port in $Ports) {
  $conn = netstat -ano | Select-String ":$port " | Where-Object {
    $_ -match "\s+\d+\s*$"
  }
  if ($conn) {
    foreach ($line in $conn) {
      $parts = $line -split '\s+'
      $processId = $parts[-1]
      if ($processId -and $processId -ne "0" -and $processId -ne $PID) {
        $proc = Get-Process -Id $processId -ErrorAction SilentlyContinue
        if ($proc -and $proc.ProcessName -match "python|node") {
          Write-Host "Force killing PID $processId ($($proc.ProcessName)) on port $port"
          Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
          Start-Sleep -Milliseconds 300
          $stillAlive = Get-Process -Id $processId -ErrorAction SilentlyContinue
          if ($stillAlive) {
            Stop-Process -Id $processId -Force -ErrorAction SilentlyContinue
          }
          $found = $true
        }
      }
    }
  }
}
Get-Process -Name "python" -ErrorAction SilentlyContinue | Stop-Process -Force
# Summary
Write-Host ""
if (-not $found) {
  Write-Host "No servers to kill."
} else {
  Write-Host "Done. All servers stopped."
  Start-Sleep -Seconds 1
}

