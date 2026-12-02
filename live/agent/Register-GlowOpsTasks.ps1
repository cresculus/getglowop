#Requires -Version 5.1
<#
.SYNOPSIS
  Register GlowOps heartbeat + inventory as hidden scheduled tasks.

.DESCRIPTION
  Default for every Windows install path. Tasks run through Run-Hidden.vbs so
  GlowOpsAgent.exe never flashes a console or GUI during check-in.
#>
[CmdletBinding()]
param(
  [string]$InstallDir = "C:\ProgramData\GlowOps",
  [int]$HeartbeatMinutes = 15,
  [int]$IntervalHours = 6,
  [string]$ExePath = ""
)

$ErrorActionPreference = "Stop"

function Get-StaggerMinute([int]$Modulo) {
  if ($Modulo -le 1) { return 0 }
  $name = [string]$env:COMPUTERNAME
  $h = 0
  foreach ($ch in $name.ToCharArray()) { $h = (($h * 33) + [int][char]$ch) -band 0x7fffffff }
  return ($h % $Modulo)
}

if (-not $ExePath) { $ExePath = Join-Path $InstallDir "GlowOpsAgent.exe" }
if (-not (Test-Path -LiteralPath $ExePath)) {
  throw "GlowOpsAgent.exe not found at $ExePath"
}

New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not $here) { $here = $PSScriptRoot }

$vbsSrc = Join-Path $here "Run-Hidden.vbs"
$vbsDst = Join-Path $InstallDir "Run-Hidden.vbs"
if ((Test-Path -LiteralPath $vbsSrc) -and ($vbsSrc -ne $vbsDst)) {
  Copy-Item -LiteralPath $vbsSrc -Destination $vbsDst -Force
} elseif (-not (Test-Path -LiteralPath $vbsDst)) {
  @'
Option Explicit
Dim sh, args, i, cmd, a
Set args = WScript.Arguments
If args.Count < 1 Then WScript.Quit 2
Set sh = CreateObject("WScript.Shell")
cmd = ""
For i = 0 To args.Count - 1
  a = args(i)
  If InStr(a, " ") > 0 Or a = "" Then a = """" & a & """"
  If cmd = "" Then cmd = a Else cmd = cmd & " " & a
Next
WScript.Quit sh.Run(cmd, 0, True)
'@ | Set-Content -LiteralPath $vbsDst -Encoding ASCII
}

foreach ($name in @("GlowOpsHeartbeat", "GlowOpsInventory", "GlowOpsAgent")) {
  Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
}

$wscript = Join-Path $env:SystemRoot "System32\wscript.exe"
if (-not (Test-Path -LiteralPath $wscript)) { $wscript = "wscript.exe" }

# IgnoreNew + Hidden + short time limits: a stuck check-in must never stack.
$hbSettings = New-ScheduledTaskSettingsSet `
  -AllowStartIfOnBatteries `
  -DontStopIfGoingOnBatteries `
  -StartWhenAvailable `
  -ExecutionTimeLimit (New-TimeSpan -Minutes 5) `
  -MultipleInstances IgnoreNew `
  -Hidden
$invSettings = New-ScheduledTaskSettingsSet `
  -AllowStartIfOnBatteries `
  -DontStopIfGoingOnBatteries `
  -StartWhenAvailable `
  -ExecutionTimeLimit (New-TimeSpan -Minutes 20) `
  -MultipleInstances IgnoreNew `
  -Hidden

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
  [Security.Principal.WindowsBuiltInRole]::Administrator)
if ($isAdmin) {
  $principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
} else {
  $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
}

$hbOffset = Get-StaggerMinute -Modulo ([Math]::Max(1, $HeartbeatMinutes))
$hbStart = (Get-Date).Date.AddMinutes($hbOffset)
if ($hbStart -lt (Get-Date)) { $hbStart = $hbStart.AddDays(1) }
$hbAction = New-ScheduledTaskAction `
  -Execute $wscript `
  -Argument "//B //Nologo `"$vbsDst`" `"$ExePath`" heartbeat --quiet" `
  -WorkingDirectory $InstallDir
$hbTrigger = New-ScheduledTaskTrigger `
  -Once -At $hbStart `
  -RepetitionInterval (New-TimeSpan -Minutes $HeartbeatMinutes) `
  -RepetitionDuration (New-TimeSpan -Days 3650)
Register-ScheduledTask -TaskName "GlowOpsHeartbeat" -Action $hbAction -Trigger $hbTrigger `
  -Settings $hbSettings -Principal $principal -Description "GlowOps silent heartbeat (hidden, single-instance)" -Force | Out-Null

$invOffset = Get-StaggerMinute -Modulo ([Math]::Max(1, $IntervalHours * 60))
$invStart = (Get-Date).Date.AddMinutes($invOffset)
if ($invStart -lt (Get-Date)) { $invStart = $invStart.AddHours([Math]::Max(1, $IntervalHours)) }
$invAction = New-ScheduledTaskAction `
  -Execute $wscript `
  -Argument "//B //Nologo `"$vbsDst`" `"$ExePath`" inventory --quiet" `
  -WorkingDirectory $InstallDir
$invTrigger = New-ScheduledTaskTrigger `
  -Once -At $invStart `
  -RepetitionInterval (New-TimeSpan -Hours $IntervalHours) `
  -RepetitionDuration (New-TimeSpan -Days 3650)
Register-ScheduledTask -TaskName "GlowOpsInventory" -Action $invAction -Trigger $invTrigger `
  -Settings $invSettings -Principal $principal -Description "GlowOps silent inventory (hidden, single-instance)" -Force | Out-Null

Write-Host "Registered hidden tasks: GlowOpsHeartbeat every $HeartbeatMinutes min; GlowOpsInventory every $IntervalHours h."
exit 0
