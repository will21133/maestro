# Installs the finished installer for the current user, tests the installed programs and removes them again.
param([string]$Sdk = '')
$ErrorActionPreference = 'Stop'
$env:MAESTRO_NO_BROWSER = '1'
$env:MAESTRO_LANG = 'en'
$root = Split-Path $PSScriptRoot
$dir = Join-Path $env:LOCALAPPDATA 'Programs\Maestro'
$state = Join-Path $env:LOCALAPPDATA 'Maestro\app.json'

$setup = Get-ChildItem "$root\dist\*-setup.exe" | Select-Object -First 1
$p = Start-Process $setup.FullName -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
if ($p.ExitCode) { throw "The installer failed with code $($p.ExitCode)" }
$cli = Join-Path $dir 'maestro-cli.exe'
$gui = Join-Path $dir 'Maestro.exe'
if (-not (Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Maestro.lnk")) { throw 'No start menu entry' }

& $cli --version
& $cli selftest
if ($LASTEXITCODE) { throw 'The self-test of maestro-cli.exe failed' }
$log = Join-Path $env:TEMP 'maestro-selftest.log'
$p = Start-Process $gui -ArgumentList 'selftest', '--log', $log -Wait -PassThru
Get-Content $log
if ($p.ExitCode) { throw 'The self-test of Maestro.exe failed' }

$p = Start-Process $gui -PassThru          # what a double-click runs
if (-not $p.WaitForExit(90000)) { throw 'Maestro.exe did not finish starting the app' }
if ($p.ExitCode) { Get-Content "$env:LOCALAPPDATA\Maestro\app.log"; throw 'The app did not start' }
$port = (Get-Content $state | ConvertFrom-Json).port
Invoke-RestMethod "http://127.0.0.1:$port/api/ping"
& $cli quit
if (Test-Path $state) { throw 'The app did not stop' }

if ($Sdk) {
  node "$root\tests\mcp_client.mjs" $Sdk $cli mcp
  if ($LASTEXITCODE) { throw 'The MCP test failed' }
}

$p = Start-Process (Join-Path $dir 'unins000.exe') -ArgumentList '/VERYSILENT', '/NORESTART' -Wait -PassThru
Start-Sleep 5
if (Test-Path $gui) { throw 'The uninstaller left the program behind' }
Write-Host 'The Windows installer works.'
