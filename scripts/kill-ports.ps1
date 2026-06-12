param(
  [int[]]$Ports = @(3000, 4000, 5000, 5010),
  [switch]$All = $false
)

if ($All) {
  $Ports = @(3000, 4000, 5000, 5010)
}

$found = $false

foreach ($port in $Ports) {
  # Find PID listening on this port
  $conn = netstat -ano | Select-String "LISTENING" | Select-String ":$port "
  
  if ($conn) {
    foreach ($line in $conn) {
      $parts = $line -split '\s+'
      $processId = $parts[-1]
      
      # Get process name
      $proc = Get-Process -Id $processId -ErrorAction SilentlyContinue
      if ($proc) {
        Write-Host "Killing PID $processId ($($proc.ProcessName)) on port $port"
        Stop-Process -Id $processId -Force
        $found = $true
      }
    }
  } else {
    Write-Host "No process found on port $port"
  }
}

if (-not $found) {
  Write-Host "No servers to kill."
} else {
  Write-Host "Done."
}

