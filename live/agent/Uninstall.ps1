#Requires -Version 5.1
<#
.SYNOPSIS
  Remove GlowOps Agent tasks and files from this PC.
#>
[CmdletBinding()]
param(
  [string]$InstallDir = "C:\ProgramData\GlowOps",
  [switch]$KeepData
)

$ErrorActionPreference = "Continue"

foreach ($name in @("GlowOpsHeartbeat", "GlowOpsInventory", "GlowOpsAgent")) {
  try { Stop-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue } catch {}
  Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
}

# Stop the agent and any in-flight apply-update.cmd before deleting ProgramData.
Get-Process -Name "GlowOpsAgent" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Get-CimInstance Win32_Process -Filter "Name = 'cmd.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -match 'apply-update\.cmd|GlowOpsAgent\.new\.exe|ProgramData\\GlowOps' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

foreach ($staged in @(
    (Join-Path $InstallDir "apply-update.cmd"),
    (Join-Path $InstallDir "GlowOpsAgent.new.exe"),
    (Join-Path $InstallDir "update.attempt.json")
  )) {
  if (Test-Path -LiteralPath $staged) {
    Remove-Item -LiteralPath $staged -Force -ErrorAction SilentlyContinue
  }
}

$local = Join-Path $env:LOCALAPPDATA "GlowOps"
if (Test-Path -LiteralPath $local) {
  Remove-Item -LiteralPath $local -Recurse -Force -ErrorAction SilentlyContinue
  Write-Host "Removed $local"
}

if (-not $KeepData -and (Test-Path -LiteralPath $InstallDir)) {
  Remove-Item -LiteralPath $InstallDir -Recurse -Force -ErrorAction SilentlyContinue
  if (Test-Path -LiteralPath $InstallDir) {
    Write-Warning "Could not fully remove $InstallDir (try elevated). Tasks are already gone."
  } else {
    Write-Host "Removed $InstallDir"
  }
} else {
  Write-Host "Tasks removed. Install dir kept: $InstallDir"
}

Write-Host "GlowOps agent uninstall complete."
exit 0
