# Official MetaQuotes MetaTrader 5 (finds ANY broker's server by its name: FTMO, FundedNext, Exness, IC Markets...)
# installed as a ready template with the Aurivex bridge EA compiled inside. Used by aurivex/mt5fleet.py the first time a
# linked account is NOT on a Headway server. Never touches terminals that are already running for other accounts.
param([string]$Dest = "C:\MT5G")
$ErrorActionPreference = "Continue"
$url = "https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe"
$setup = Join-Path $env:TEMP "mt5generic-setup.exe"
foreach ($i in 1..5) { try { Invoke-WebRequest $url -OutFile $setup -UserAgent "Mozilla/5.0"; break } catch { "download retry $i"; Start-Sleep -Seconds 15 } }
$installDir = "C:\Program Files\MetaTrader 5"
Start-Process $setup -ArgumentList "/auto" -Wait
foreach ($i in 1..60) { if (Test-Path "$installDir\terminal64.exe") { break }; Start-Sleep 10 }
if (-not (Test-Path "$installDir\terminal64.exe")) { "generic MT5 not installed"; exit 1 }
Start-Sleep 20
function Stop-Under($dir) {
  Get-Process terminal64, metaeditor64 -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($dir, [StringComparison]::OrdinalIgnoreCase) } | Stop-Process -Force
}
Stop-Under $installDir
Start-Sleep 5
Copy-Item $installDir $Dest -Recurse -Force
Start-Process "$Dest\terminal64.exe" -ArgumentList '/portable' -WorkingDirectory $Dest   # first run unpacks MQL5\
Start-Sleep 45
Stop-Under $Dest
Start-Sleep 5
New-Item -ItemType Directory -Force "$Dest\MQL5\Experts" | Out-Null
Copy-Item (Join-Path $PSScriptRoot "AurivexBridge.mq5") "$Dest\MQL5\Experts\AurivexBridge.mq5"
& "$Dest\metaeditor64.exe" /portable "/compile:$Dest\MQL5\Experts\AurivexBridge.mq5" "/log:$Dest\compile.log" | Out-Null
Start-Sleep 5
if (-not (Test-Path "$Dest\MQL5\Experts\AurivexBridge.ex5")) { "bridge EA did not compile (generic)"; exit 1 }
"generic MT5 template ready"
exit 0
