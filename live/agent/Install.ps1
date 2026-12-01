#Requires -Version 5.1
#Requires -RunAsAdministrator
<#
.SYNOPSIS
  Silent GlowOps Agent install for Intune Win32, SCCM, RMM (SYSTEM).

.DESCRIPTION
  Copies GlowOpsAgent.exe to ProgramData, joins with a partner Enroll key+password,
  and registers scheduled task GlowOpsInventory for refresh while the join key is valid.

  Prefer minting a 7-day or 30-day join key for the push window, then revoke when done.
#>
[CmdletBinding()]
param(
  [string]$DashboardUrl = "https://getglowop.com",
  [string]$JoinKey = "",
  [string]$JoinPassword = "",
  [string]$EnrollmentFile = "",
  [int]$IntervalHours = 6,
  [int]$HeartbeatMinutes = 15,
  [string]$InstallDir = "C:\ProgramData\GlowOps"
)

$ErrorActionPreference = "Stop"

function Read-EnrollmentFile([string]$Path) {
  $raw = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
  return $raw | ConvertFrom-Json
}

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $here) { $here = $PSScriptRoot }

# Sidecar next to Install.ps1 (Intune package) or explicit -EnrollmentFile
if (-not $EnrollmentFile) {
  foreach ($c in @(
      (Join-Path $here "glowops.join.json"),
      (Join-Path $here "glowops.enrollment.json")
    )) {
    if (Test-Path -LiteralPath $c) { $EnrollmentFile = $c; break }
  }
}

if ($EnrollmentFile -and (Test-Path -LiteralPath $EnrollmentFile)) {
  $enroll = Read-EnrollmentFile $EnrollmentFile
  if (-not $JoinKey -and $enroll.joinKey) { $JoinKey = [string]$enroll.joinKey }
  if (-not $JoinKey -and $enroll.enrollmentKey) { $JoinKey = [string]$enroll.enrollmentKey }
  if (-not $JoinPassword -and $enroll.joinPassword) { $JoinPassword = [string]$enroll.joinPassword }
  if (-not $JoinPassword -and $enroll.password) { $JoinPassword = [string]$enroll.password }
  if ($enroll.url) { $DashboardUrl = [string]$enroll.url }
  elseif ($enroll.dashboardUrl) { $DashboardUrl = [string]$enroll.dashboardUrl }
  elseif ($enroll.ingestUrl) {
    # strip path if a full ingest URL was pasted
    try {
      $u = [Uri]$enroll.ingestUrl
      $DashboardUrl = "{0}://{1}" -f $u.Scheme, $u.Host
      if (-not $u.IsDefaultPort) { $DashboardUrl += ":{0}" -f $u.Port }
    } catch { $DashboardUrl = [string]$enroll.ingestUrl }
  }
}

# Environment overrides (RMM secret store / Intune Win32 app context)
if (-not $JoinKey -and $env:GLOWOPS_JOIN_KEY) { $JoinKey = $env:GLOWOPS_JOIN_KEY }
if (-not $JoinPassword -and $env:GLOWOPS_JOIN_PASSWORD) { $JoinPassword = $env:GLOWOPS_JOIN_PASSWORD }
if ($env:GLOWOPS_URL) { $DashboardUrl = $env:GLOWOPS_URL }

$JoinKey = ($JoinKey -as [string]).Trim()
$JoinPassword = ($JoinPassword -as [string])
$DashboardUrl = ($DashboardUrl -as [string]).Trim().TrimEnd('/')

if (-not $JoinKey) { throw "JoinKey is required (param, glowops.join.json, or GLOWOPS_JOIN_KEY)." }
if (-not $JoinPassword) { throw "JoinPassword is required (param, glowops.join.json, or GLOWOPS_JOIN_PASSWORD)." }
if (-not $DashboardUrl) { throw "DashboardUrl is required." }

$exeSrc = Join-Path $here "GlowOpsAgent.exe"
if (-not (Test-Path -LiteralPath $exeSrc)) {
  throw "GlowOpsAgent.exe missing next to Install.ps1. Rebuild the Win32 package."
}

New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
$exeDst = Join-Path $InstallDir "GlowOpsAgent.exe"
Copy-Item -LiteralPath $exeSrc -Destination $exeDst -Force
Unblock-File -LiteralPath $exeDst -ErrorAction SilentlyContinue

$joinSidecar = [ordered]@{
  url          = $DashboardUrl
  joinKey      = $JoinKey
  joinPassword = $JoinPassword
  installedAt  = (Get-Date).ToUniversalTime().ToString("o")
  source       = "intune-rmm-install"
}
$joinPath = Join-Path $InstallDir "glowops.join.json"
[IO.File]::WriteAllText($joinPath, ($joinSidecar | ConvertTo-Json), [Text.UTF8Encoding]::new($false))
try {
  icacls $joinPath /inheritance:r | Out-Null
  icacls $joinPath /grant:r "SYSTEM:(F)" "Administrators:(F)" | Out-Null
} catch {
  Write-Warning "Could not tighten ACL on glowops.join.json: $($_.Exception.Message)"
}

Write-Host "Joining device to GlowOps ($DashboardUrl)…"
$joinArgs = @(
  "join",
  "--url", $DashboardUrl,
  "--join-key", $JoinKey,
  "--password", $JoinPassword,
  "--quiet"
)
$p = Start-Process -FilePath $exeDst -ArgumentList $joinArgs -Wait -PassThru -NoNewWindow
if ($p.ExitCode -ne 0) {
  throw "GlowOpsAgent join failed with exit code $($p.ExitCode)."
}

$principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

function Register-GlowOpsTask([string]$Name, [string]$Argument, [TimeSpan]$Every, [int]$StartDelayMinutes) {
  Unregister-ScheduledTask -TaskName $Name -Confirm:$false -ErrorAction SilentlyContinue
  $action = New-ScheduledTaskAction -Execute $exeDst -Argument $Argument
  $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes($StartDelayMinutes) `
    -RepetitionInterval $Every `
    -RepetitionDuration ([TimeSpan]::MaxValue)
  Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
}

# Full inventory refresh + lightweight heartbeat (credentials from ProgramData sidecar).
Register-GlowOpsTask -Name "GlowOpsInventory" -Argument "inventory --quiet" `
  -Every (New-TimeSpan -Hours $IntervalHours) -StartDelayMinutes 5
Register-GlowOpsTask -Name "GlowOpsHeartbeat" -Argument "heartbeat --quiet" `
  -Every (New-TimeSpan -Minutes $HeartbeatMinutes) -StartDelayMinutes 2

# Detection marker for Intune / SCCM
$marker = [ordered]@{
  url               = $DashboardUrl
  joinKeyPrefix     = $JoinKey.Substring(0, [Math]::Min(8, $JoinKey.Length))
  installedAt       = (Get-Date).ToUniversalTime().ToString("o")
  inventoryHours    = $IntervalHours
  heartbeatMinutes  = $HeartbeatMinutes
}
[IO.File]::WriteAllText(
  (Join-Path $InstallDir "config.json"),
  ($marker | ConvertTo-Json),
  [Text.UTF8Encoding]::new($false)
)

Write-Host "Installed GlowOps Agent at $InstallDir"
Write-Host "Scheduled: GlowOpsInventory every $IntervalHours hour(s); GlowOpsHeartbeat every $HeartbeatMinutes minute(s)"
exit 0
