# Run once from Windows PowerShell. The installed bootstrap always executes
# the current repository scripts, so future git pulls need no reinstall.
$ErrorActionPreference = 'Stop'
$scriptPath = Join-Path $PSScriptRoot 'Launch-Demo.ps1'
if (-not (Test-Path $scriptPath)) { throw "Missing $scriptPath" }
$installDir = Join-Path $env:LOCALAPPDATA 'RagLabDemo'
New-Item -ItemType Directory -Path $installDir -Force | Out-Null
$installedLauncher = Join-Path $installDir 'Launch-Demo.ps1'
Copy-Item $scriptPath $installedLauncher -Force
$desktop = [Environment]::GetFolderPath('Desktop')
$powershell = Join-Path $PSHOME 'powershell.exe'
$shell = New-Object -ComObject WScript.Shell
foreach ($mode in @('replay','live')) {
  $title = if ($mode -eq 'live') { 'RAG Demo Live' } else { 'RAG Demo Replay' }
  $linkPath = Join-Path $desktop "$title.lnk"
  $link = $shell.CreateShortcut($linkPath)
  $link.TargetPath = $powershell
  $link.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$installedLauncher`" -Mode $mode"
  $link.WorkingDirectory = $installDir
  $link.Description = "Start the RAG $mode demo and open its web page"
  $link.Save()
  if (-not (Test-Path $linkPath)) { throw "Shortcut was not created: $linkPath" }
  Write-Host "Created $linkPath"
}
