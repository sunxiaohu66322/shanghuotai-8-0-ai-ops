' github-project-push · daily_sync.vbs（无窗启动壳）
' ---------------------------------------------------------------
' 计划任务的「操作」指向本文件，不要直接指向 pwsh.exe / .ps1 ——
' 计划任务宿主(无控制台)直接拉控制台程序会给它新建一个可见 conhost 窗口（铁律 19）。
' 这里用 SW_HIDE(0) 启动，pwsh 之后 spawn 的 git / gh 继承同一个隐藏控制台，不再弹窗。
Option Explicit

Dim fso, sh, here, ps1, pwsh, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

here = fso.GetParentFolderName(WScript.ScriptFullName)
ps1 = fso.BuildPath(here, "daily_sync.ps1")

If Not fso.FileExists(ps1) Then
  WScript.Quit 3
End If

pwsh = "C:\Program Files\PowerShell\7\pwsh.exe"
If Not fso.FileExists(pwsh) Then pwsh = "powershell.exe"

cmd = """" & pwsh & """ -NoProfile -NonInteractive -ExecutionPolicy Bypass -File """ & ps1 & """"

' 0 = 窗口隐藏；False = 不等待（立即返回，任务状态不因长任务卡住）
sh.Run cmd, 0, False
