' GlowOps — launch a process with no visible window (Task Scheduler / RMM).
' Usage: wscript.exe //B //Nologo Run-Hidden.vbs "C:\path\GlowOpsAgent.exe" arg1 arg2 ...
Option Explicit
Dim sh, args, i, cmd, a, wait
Set args = WScript.Arguments
If args.Count < 1 Then WScript.Quit 2
Set sh = CreateObject("WScript.Shell")
cmd = ""
For i = 0 To args.Count - 1
  a = args(i)
  If InStr(a, " ") > 0 Or a = "" Then a = """" & a & """"
  If cmd = "" Then cmd = a Else cmd = cmd & " " & a
Next
' 0 = hidden window, True = wait so Task Scheduler gets the real exit code
wait = True
WScript.Quit sh.Run(cmd, 0, wait)
