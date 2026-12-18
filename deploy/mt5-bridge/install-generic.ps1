# A broker's own MetaTrader 5 (its installer carries the broker's server list, which MT5 needs: it cannot find an
# unknown server by name on its own) installed as a ready template with the Aurivex bridge EA compiled inside.
# Used by aurivex/mt5fleet.py the first time a linked account needs this broker. Never touches terminals that are
# already running for other accounts.
param([string]$Dest = "C:\MT5T\generic", [string]$Url = "https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe")
$ErrorActionPreference = "Continue"
if (-not $Url.StartsWith("https://")) { "installer link must be https"; exit 1 }
$setup = Join-Path $env:TEMP ("mt5setup-" + [guid]::NewGuid().ToString("N").Substring(0, 8) + ".exe")
foreach ($i in 1..5) { try { Invoke-WebRequest $Url -OutFile $setup -UserAgent "Mozilla/5.0"; break } catch { "download retry $i"; Start-Sleep -Seconds 15 } }
if (-not (Test-Path $setup)) { "installer download failed"; exit 1 }
$t0 = Get-Date
Start-Process $setup -ArgumentList "/auto" -Wait
$t = $null
foreach ($i in 1..60) {   # the newest terminal64.exe under Program Files is the one this installer just wrote
  $t = Get-ChildItem "C:\Program Files", "C:\Program Files (x86)" -Recurse -Filter terminal64.exe -ErrorAction SilentlyContinue |
       Where-Object { $_.LastWriteTime -ge $t0.AddMinutes(-1) -or $_.CreationTime -ge $t0.AddMinutes(-1) } |
       Sort-Object CreationTime -Descending | Select-Object -First 1
  if ($t) { break }; Start-Sleep 10
}
if (-not $t) { "MT5 was not installed by this installer"; exit 1 }
$installDir = $t.DirectoryName
Start-Sleep 20
function Stop-Under($dir) {
  Get-Process terminal64, metaeditor64 -ErrorAction SilentlyContinue | Where-Object { $_.Path -and $_.Path.StartsWith($dir, [StringComparison]::OrdinalIgnoreCase) } | Stop-Process -Force
}
Stop-Under $installDir
Start-Sleep 5
New-Item -ItemType Directory -Force (Split-Path $Dest) | Out-Null
Copy-Item $installDir $Dest -Recurse -Force
Start-Process "$Dest\terminal64.exe" -ArgumentList '/portable' -WorkingDirectory $Dest   # first run unpacks MQL5\
Start-Sleep 45
Stop-Under $Dest
Start-Sleep 5
New-Item -ItemType Directory -Force "$Dest\MQL5\Experts" | Out-Null
Copy-Item (Join-Path $PSScriptRoot "AurivexBridge.mq5") "$Dest\MQL5\Experts\AurivexBridge.mq5"
& "$Dest\metaeditor64.exe" /portable "/compile:$Dest\MQL5\Experts\AurivexBridge.mq5" "/log:$Dest\compile.log" | Out-Null
Start-Sleep 5
if (-not (Test-Path "$Dest\MQL5\Experts\AurivexBridge.ex5")) { "bridge EA did not compile"; exit 1 }
"MT5 template ready"
exit 0
