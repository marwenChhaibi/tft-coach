' tft-coach game look: writes to data\game-look every 10 seconds whether a game's program is running: yes, no or unknown.
' Started hidden by refresh.vbs without waiting; a second one ends at once. The web app reads the file
' (GET /api/card/game-open, backend/app/game_open.py) and says "unknown" once it is older than 30 seconds.
' Only the list of running programs is asked, with the question of the download gate (daily.vbs). It opens no window.
' It ends after 12 hours (the next tick starts a new one), when the file is deleted, or when this script changes.
Option Explicit
Dim fso, repo, sign, version, n

Set fso = CreateObject("Scripting.FileSystemObject")
repo = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
sign = repo & "\data\game-look"
version = fso.GetFile(WScript.ScriptFullName).DateLastModified
If Not fso.FolderExists(repo & "\data") Then WScript.Quit 0
If fso.FileExists(sign) Then
    If Abs(DateDiff("s", fso.GetFile(sign).DateLastModified, Now)) < 30 Then WScript.Quit 0     ' one is running
End If
fso.CreateTextFile(sign, True).Write Look()

On Error Resume Next                             ' a write can fail for a moment: the file then gets old, which reads as unknown
For n = 1 To 4320
    WScript.Sleep 10000
    If Not fso.FileExists(sign) Then Exit For
    If fso.GetFile(WScript.ScriptFullName).DateLastModified <> version Then Exit For
    fso.OpenTextFile(sign, 2, False).Write Look()
Next

' "unknown" when Windows gives no answer: a failed look is never a "no".
Function Look()
    Dim count
    Look = "unknown"
    count = -1
    On Error Resume Next
    count = GetObject("winmgmts:\\.\root\cimv2").ExecQuery( _
        "select ProcessId from Win32_Process where Name = 'League of Legends.exe' or Name like 'TFTClient%' or Name = 'Wow.exe' or Name = 'WowT.exe' or Name = 'WowB.exe' or Name = 'WowClassic.exe' or Name = 'hoi4.exe'").Count
    If Err.Number <> 0 Then Exit Function
    If count > 0 Then Look = "yes"
    If count = 0 Then Look = "no"
End Function
