# Run once from Windows PowerShell. Creates two real .lnk files on the desktop.
$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path $PSScriptRoot 'Launch-Demo.ps1'
if (-not (Test-Path $scriptPath)) { throw "Missing $scriptPath" }
$installDir = Join-Path $env:LOCALAPPDATA 'RagLabDemo'
New-Item -ItemType Directory -Path $installDir -Force | Out-Null
$installedLauncher = Join-Path $installDir 'Launch-Demo.ps1'
Copy-Item $scriptPath $installedLauncher -Force
$desktop = [Environment]::GetFolderPath('Desktop')
$shell = New-Object -ComObject WScript.Shell
foreach ($mode in @('replay','live')) {
  $title = if ($mode -eq 'live') { 'RAG Demo Live' } else { 'RAG Demo Replay' }
  $link = $shell.CreateShortcut((Join-Path $desktop "$title.lnk"))
  $link.TargetPath = 'powershell.exe'
  $link.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$installedLauncher`" -Mode $mode"
  $link.WorkingDirectory = $installDir
  $link.Description = "Start the RAG $mode demo and open its web page"
  $link.Save()
  Write-Host "Created $desktop\$title.lnk"
}
