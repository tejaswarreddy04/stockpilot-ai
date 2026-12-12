# Stop StockPilot servers listening on 8000 / 5173
foreach ($port in 8000,5173) {
  $conns = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  foreach ($c in $conns) { Write-Host "Stopping PID $($c.OwningProcess) on port $port"; Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue }
}
Write-Host "StockPilot stopped. (Ctrl+C in a terminal running a server also shuts it down cleanly.)"
