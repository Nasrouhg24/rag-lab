param([ValidateSet('live','replay')][string]$Mode = 'replay')
$ErrorActionPreference = 'Stop'
$project = '/home/nasrou/rag-lab'
$command = "cd '$project' && bash scripts/start_demo.sh $Mode"
& wsl.exe -e bash -lc $command
if ($LASTEXITCODE -ne 0) {
  Write-Host "Demo failed to start. Check $project/logs/demo_$Mode.log in WSL."
  Read-Host 'Press Enter to close'
  exit 1
}
Start-Process 'http://127.0.0.1:8765/'
