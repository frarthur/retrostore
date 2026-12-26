<#
.SYNOPSIS
  Prépare Windows pour exposer RetroStore lancé dans WSL2 sur le réseau local.

.DESCRIPTION
  À exécuter une seule fois dans un PowerShell « Administrateur » (à relancer si
  l'IP WSL change après un redémarrage) :
    1. ajoute une règle de pare-feu entrante pour le port TCP (profil privé) ;
    2. ajoute une redirection netsh portproxy 0.0.0.0:<port> -> <IP-WSL>:<port>.

  Alternative sans droits admin : lancez RetroStore nativement avec
  scripts\serve_windows.ps1 (Windows écoute directement sur le LAN).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\lan_setup.ps1
  powershell -ExecutionPolicy Bypass -File scripts\lan_setup.ps1 -Port 8080
  powershell -ExecutionPolicy Bypass -File scripts\lan_setup.ps1 -Native
  powershell -ExecutionPolicy Bypass -File scripts\lan_setup.ps1 -Remove
#>
[CmdletBinding()]
param(
  [int]$Port = 8000,
  [switch]$Remove,
  [switch]$Native
)

$ErrorActionPreference = "Stop"
$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Error "Ce script doit être exécuté dans un PowerShell administrateur (clic droit > Exécuter en tant qu'administrateur)."
  exit 1
}

$RuleName = "RetroStore TCP $Port"

if ($Remove) {
  & netsh interface portproxy delete v4tov4 listenaddress=0.0.0.0 listenport=$Port 2>$null | Out-Null
  Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule -ErrorAction SilentlyContinue
  Write-Host "[RetroStore] Redirection portproxy et règle de pare-feu supprimées (port $Port)."
  exit 0
}

if ($Native) {
  # Serveur natif Windows (scripts\serve_windows.ps1) : pas de portproxy, juste le pare-feu.
  $existingRule = Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue
  if ($existingRule) { $existingRule | Remove-NetFirewallRule -ErrorAction SilentlyContinue }
  New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -Profile Private,Public -Description "RetroStore (serveur natif Windows)" | Out-Null
  Write-Host "[RetroStore] Règle de pare-feu ajoutée pour le port TCP $Port (profils Privé et Public)."
  Write-Host "  Lancez le serveur avec : powershell -ExecutionPolicy Bypass -File scripts\serve_windows.ps1 -Port $Port"
  Write-Host "  Puis ouvrez http://<IP-LAN-DU-PC>:$Port sur l'iPad / l'iPod."
  exit 0
}

$wslIp = $null
try {
  $wslOutput = (& wsl.exe hostname -I 2>$null)
  if ($wslOutput) {
    $wslIp = (($wslOutput -join " ").Trim() -split "\s+")[0]
  }
} catch { $wslIp = $null }

if (-not $wslIp -or $wslIp -notmatch '^\d+\.\d+\.\d+\.\d+$' -or $wslIp -like '127.*') {
  Write-Error "Impossible de déterminer l'IP de WSL. Vérifiez que WSL2 est lancé (wsl hostname -I) et que RetroStore tourne dans WSL avec scripts/serve_wsl.sh."
  exit 1
}

Write-Host "[RetroStore] IP WSL détectée : $wslIp"
& netsh interface portproxy delete v4tov4 listenaddress=0.0.0.0 listenport=$Port 2>$null | Out-Null
& netsh interface portproxy add v4tov4 listenaddress=0.0.0.0 listenport=$Port connectaddress=$wslIp connectport=$Port | Out-Null
if ($LASTEXITCODE -ne 0) { throw "netsh portproxy a échoué (code $LASTEXITCODE)." }

$existingRule = Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue
if ($existingRule) { $existingRule | Remove-NetFirewallRule -ErrorAction SilentlyContinue }
New-NetFirewallRule -DisplayName $RuleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -Profile Private -Description "RetroStore (WSL2 portproxy)" | Out-Null

$lanIps = @()
try {
  $lanIps = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction Stop |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" -and $_.IPAddress -notlike "172.1[6-9].*" -and $_.IPAddress -notlike "172.2[0-9].*" -and $_.IPAddress -notlike "172.3[0-1].*" } |
    Select-Object -ExpandProperty IPAddress -Unique
} catch { $lanIps = @() }

Write-Host "[RetroStore] Redirection active : 0.0.0.0:$Port -> ${wslIp}:$Port (pare-feu privé autorisé)."
Write-Host "  Vérifiez que le serveur tourne dans WSL : scripts/serve_wsl.sh (écoute sur 0.0.0.0:$Port)"
if ($lanIps.Count -gt 0) {
  foreach ($ip in $lanIps) {
    Write-Host "  Depuis l'iPad / l'iPod : http://${ip}:$Port"
  }
} else {
  Write-Host "  Depuis l'iPad / l'iPod : http://<IP-LAN-DU-PC>:$Port"
}
Write-Host "  Le Wi-Fi de l'iPad/iPod et le PC doivent être sur le même réseau (profil réseau Privé)."
