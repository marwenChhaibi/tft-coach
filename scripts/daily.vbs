' tft-coach daily download: runs `tftlab.daily run` in the tft-lab image, hidden, and stops it when a game starts.
' Started by refresh.vbs without waiting: it can take over 15 minutes, and the scheduled task is cut off after 15.
' While it runs it writes to data\lab\daily-alive every 5 seconds. When a game starts it deletes that file, and the
' download makes no further request. refresh.vbs leaves its own MetaTFT steps out while the file is fresh.
' Whether a download may start at all (once after each list, the end date, the terms) is decided in lab\tftlab\daily.py.
Option Explicit
Dim sh, fso, repo, docker, alive, cmd, n

If Now >= DateSerial(2027, 1, 11) Then WScript.Quit 0
Set sh = CreateObject("WScript.Shell")
If WScript.Arguments.Named.Exists("look") Then WScript.Quit Abs(Playing())   ' only looks: exit code 1 in a game, else 0
Set fso = CreateObject("Scripting.FileSystemObject")
repo = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
alive = repo & "\data\lab\daily-alive"
If Not fso.FolderExists(repo & "\data\lab") Then WScript.Quit 0
If Playing() Then WScript.Quit 0
If fso.FileExists(alive) Then
    If DateDiff("s", fso.GetFile(alive).DateLastModified, Now) < 60 Then WScript.Quit 0     ' one is running
End If
docker = sh.ExpandEnvironmentStrings("%ProgramFiles%\Docker\Docker\resources\bin\docker.exe")
If Not fso.FileExists(docker) Then docker = "docker"

fso.CreateTextFile(alive, True).Write "0"
cmd = """" & docker & """ run --rm --pull never --cpus 1 --memory 2g -v """ & repo & "\data:/data"" tft-lab" & _
      " python -m tftlab.daily run --alive /data/lab/daily-alive"
sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\lab\daily-last.log"" 2>&1 & del """ & alive & """""", 0, False

On Error Resume Next                             ' the file may go away between two lines: the download ended
For n = 1 To 8640                                ' twelve hours at most: gate.py lets one request a minute through, 400 recordings take seven
    WScript.Sleep 5000
    If Not fso.FileExists(alive) Then Exit For
    If Playing() Then Exit For
    fso.OpenTextFile(alive, 2, False).Write CStr(n)
Next
fso.DeleteFile alive, True

' The games by name as in idle.ps1 ($GAMES). The game runs as TFTClient.exe, with TFTClient-Win64-Shipping.exe beside it.
Function Playing()
    Dim procs
    Set procs = GetObject("winmgmts:\\.\root\cimv2").ExecQuery( _
        "select ProcessId from Win32_Process where Name = 'League of Legends.exe' or Name like 'TFTClient%' or Name = 'Wow.exe' or Name = 'WowT.exe' or Name = 'WowB.exe' or Name = 'WowClassic.exe' or Name = 'hoi4.exe'")
    Playing = procs.Count > 0
End Function
