# Bruk: .\flash.ps1 COM5 [test]
param([Parameter(Mandatory=$true)][string]$Port, [string]$Mode = "flash")
Set-Location $PSScriptRoot
$avr = Get-Command avrdude -ErrorAction SilentlyContinue
if (-not $avr -and (Test-Path .\avrdude.exe)) { $avr = ".\avrdude.exe" } elseif ($avr) { $avr = $avr.Source }
if (-not $avr) { Write-Host "Fann ikkje avrdude. Sjå LESMEG.md"; exit 1 }
if ($Mode -ne "test") {
  $want = (Get-Content juletre.hex.sha256).Split(" ")[0]
  $got = (Get-FileHash juletre.hex -Algorithm SHA256).Hash.ToLower()
  if ($want -ne $got) { Write-Host "juletre.hex er endra eller øydelagd"; exit 1 }
}
foreach ($baud in 115200, 57600) {
  Write-Host "== $baud baud =="
  if ($Mode -eq "test") { & $avr -c serialupdi -p t414 -P $Port -b $baud }
  else { & $avr -c serialupdi -p t414 -P $Port -b $baud -U flash:w:juletre.hex:i }
  if ($LASTEXITCODE -eq 0) { exit 0 }
}
Write-Host "Mislukka. Sjå «Når noko ikkje verkar» i LESMEG.md (byt TX/RX først)."
exit 1
