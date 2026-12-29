# Prüft das Setup unter Windows. Aufruf: windows/pruefen.ps1 <Pfad zum Setup>
param([Parameter(Mandatory)][string]$Setup)
$ErrorActionPreference = 'Stop'
$ordner = "$env:LOCALAPPDATA\Programs\OpMan"
$zugang = "$ordner\app\instance\zugangsdaten.json"

function Fuehre-Aus($datei, $argumente, $was) {
  $p = Start-Process $datei -ArgumentList $argumente -PassThru -Wait
  if ($p.ExitCode -ne 0) { throw "$was endet mit Code $($p.ExitCode)" }
  Write-Host "OK  $was"
}

function Pruefe-Start {
  $p = Start-Process "$ordner\python\python.exe" -ArgumentList "`"$ordner\starten.py`"" -PassThru -RedirectStandardOutput aus.log -RedirectStandardError fehler.log
  try {
    $da = $false
    foreach ($i in 1..60) {
      try { Invoke-WebRequest https://localhost:5000/ -SkipCertificateCheck -TimeoutSec 3 | Out-Null; $da = $true; break } catch { Start-Sleep 1 }
    }
    if (-not $da) { Get-Content fehler.log; throw 'OpMan antwortet nicht' }
    $z = Get-Content $zugang -Raw | ConvertFrom-Json
    $o = @{ SkipCertificateCheck = $true; ContentType = 'application/json' }
    Invoke-WebRequest https://localhost:5000/api/site-login -Method Post -Body (@{user = $z.site_user; pass = $z.site_pass} | ConvertTo-Json) -SessionVariable s @o | Out-Null
    Invoke-WebRequest https://localhost:5000/api/auth/verify-pin -Method Post -Body (@{pin = $z.admin_pin} | ConvertTo-Json) -WebSession $s @o | Out-Null
    foreach ($seite in '/', '/generator', '/einstellungen', '/patientenkarten', '/unterlagen/teilnehmer', '/api/update/check') {
      Invoke-WebRequest "https://localhost:5000$seite" -WebSession $s -SkipCertificateCheck | Out-Null
      Write-Host "OK  $seite"
    }
  } finally { Stop-Process $p -Force; $p.WaitForExit() }
}

Fuehre-Aus $Setup '/S' 'Installation'
if (-not (Test-Path "$([Environment]::GetFolderPath('Desktop'))\OpMan.lnk")) { throw 'Desktop-Symbol fehlt' }
Pruefe-Start
$vorher = (Get-FileHash $zugang).Hash
Fuehre-Aus $Setup '/S' 'Update über die Installation'
if ((Get-FileHash $zugang).Hash -ne $vorher) { throw 'Zugangsdaten wurden beim Update verändert' }
Pruefe-Start
# _?= hält den Deinstaller im selben Prozess, sonst kehrt er sofort zurück
Fuehre-Aus "$ordner\Deinstallieren.exe" "/S _?=$ordner" 'Deinstallation'
if (Test-Path "$ordner\python") { throw 'Python-Ordner ist noch da' }
if (-not (Test-Path $zugang)) { throw 'Übungsdaten wurden ohne Nachfrage gelöscht' }
Write-Host 'Alles in Ordnung'
