<#
.SYNOPSIS
  Lance RetroStore nativement sous Windows (recommandé pour un accès LAN simple
  depuis l'iPad / l'iPod, sans portproxy WSL).

.DESCRIPTION
  Utilise un environnement virtuel Windows dédié : .venv-win (le dossier .venv
  du dépôt est un venv Linux créé par WSL et ne peut pas être exécuté par Windows).
  Crée le venv et installe requirements.txt au premier lancement.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\serve_windows.ps1
  powershell -ExecutionPolicy Bypass -File scripts\serve_windows.ps1 -Port 8080
  powershell -ExecutionPolicy Bypass -File scripts\serve_windows.ps1 -DeviceBackend ssh -DeviceHost 192.168.1.50
#>
[CmdletBinding()]
param(
  [string]$BindHost = "0.0.0.0",
  [int]$Port = 8000,
  [ValidateSet("mock", "ssh")]
  [string]$DeviceBackend = "mock",
  [string]$DeviceHost = "",
  [int]$DevicePort = 22,
  [string]$DeviceUser = "root",
  [string]$MockMode = "success",
  [switch]$NoInstall
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot
Set-Location $RootDir

$VenvDir = Join-Path $RootDir ".venv-win"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
  Write-Host "[RetroStore] Création de l'environnement virtuel Windows .venv-win…"
  $pyLauncher = Get-Command py -ErrorAction SilentlyContinue
  $pythonCmd = Get-Command python -ErrorAction SilentlyContinue
  if ($pyLauncher) {
    & $pyLauncher.Source -3 -m venv $VenvDir
  } elseif ($pythonCmd) {
    & $pythonCmd.Source -m venv $VenvDir
  } else {
    throw "Python 3.11+ est introuvable. Installez Python depuis python.org ou utilisez WSL (scripts/serve_wsl.sh)."
  }
  if (-not (Test-Path $VenvPython)) { throw "La création de .venv-win a échoué." }
}

$DepsMarker = Join-Path $VenvDir ".retrostore-deps"
$Requirements = Join-Path $RootDir "requirements.txt"
$needsInstall = -not (Test-Path $DepsMarker)
if (-not $needsInstall) {
  $needsInstall = (Get-Item $Requirements).LastWriteTimeUtc -gt (Get-Item $DepsMarker).LastWriteTimeUtc
}
if ($needsInstall -and -not $NoInstall) {
  Write-Host "[RetroStore] Installation des dépendances (requirements.txt)…"
  & $VenvPython -m pip install --disable-pip-version-check -q -r $Requirements
  if ($LASTEXITCODE -ne 0) { throw "pip install a échoué (code $LASTEXITCODE)." }
  New-Item -ItemType File -Path $DepsMarker -Force | Out-Null
}

# Affiche les adresses LAN utilisables depuis l'iPad.
$lanIps = @()
try {
  $lanIps = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
    Where-Object {
      $_.IPAddress -notlike "127.*" -and
      $_.IPAddress -notlike "169.254.*" -and
      $_.IPAddress -notlike "172.1[6-9].*" -and
      $_.IPAddress -notlike "172.2[0-9].*" -and
      $_.IPAddress -notlike "172.3[0-1].*"
    } |
    Select-Object -ExpandProperty IPAddress -Unique
} catch {
  $lanIps = @()
}

Write-Host "RetroStore — démarrage sur http://${BindHost}:${Port} (appareil par défaut : $DeviceBackend)"
Write-Host "  Local (PC)   : http://127.0.0.1:$Port"
if ($BindHost -eq "0.0.0.0" -and $lanIps.Count -gt 0) {
  foreach ($ip in $lanIps) {
    Write-Host "  iPad / iPod  : http://${ip}:${Port}  (Safari > Partager > Sur l'écran d'accueil)"
  }
  Write-Host "  Si le pare-feu Windows demande l'autorisation pour Python, acceptez les réseaux privés."
} elseif ($BindHost -eq "0.0.0.0") {
  Write-Host "  iPad / iPod  : http://<IP-LAN-DU-PC>:$Port"
}
Write-Host "  Astuce       : ajoutez -ExecutionPolicy Bypass si PowerShell refuse d'exécuter ce script."
Write-Host ""

$serveArgs = @(
  "-m", "retrostore", "serve",
  "--host", $BindHost,
  "--port", "$Port",
  "--device-backend", $DeviceBackend,
  "--mock-mode", $MockMode
)
if ($DeviceHost) {
  $serveArgs += @("--device-host", $DeviceHost, "--device-port", "$DevicePort", "--device-user", $DeviceUser)
}

& $VenvPython @serveArgs
exit $LASTEXITCODE
