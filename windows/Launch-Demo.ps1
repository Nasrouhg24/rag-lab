param([ValidateSet('live','replay')][string]$Mode = 'replay')
$ErrorActionPreference = 'Stop'
$project = '/home/nasrou/rag-lab'
$distribution = 'Ubuntu-24.04'
$command = "cd '$project' && bash scripts/start_demo.sh $Mode"
$output = & wsl.exe -d $distribution -e bash -lc $command
$wslExit = $LASTEXITCODE
if ($wslExit -ne 0) {
  Write-Host "Dashboard failed to start. Check $project/logs/dashboard_8765.log in WSL."
  Read-Host 'Press Enter to close'
  exit 1
}
$url = [string]($output | Select-Object -Last 1)
$url = $url.Trim()
if ($url -notmatch '^http://127\.0\.0\.1:8765/') { $url = 'http://127.0.0.1:8765/#lab' }
Start-Process $url
