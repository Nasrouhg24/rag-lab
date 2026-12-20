param([ValidateSet('live','replay')][string]$Mode = 'replay')
$ErrorActionPreference = 'Stop'
$project = '/home/nasrou/rag-lab'
$distribution = 'Ubuntu-24.04'
$command = "cd '$project' && bash scripts/start_postgres_demo.sh $Mode"
& wsl.exe -d $distribution -e bash -lc $command
if ($LASTEXITCODE -ne 0) {
  Write-Host "PostgreSQL demo failed. Check $project/logs/postgres_demo_$Mode.log in WSL."
  Read-Host 'Press Enter to close'
  exit 1
}
Start-Process 'http://127.0.0.1:8766/'
