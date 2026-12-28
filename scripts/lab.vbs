' tft-coach lab: keeps the tft-lab image on the last lab commit, and starts the heavy runs that are waiting.
' Started hidden by refresh.vbs, which waits for it (daily.vbs comes next and its container would block the build).
' Never while a game is open.
'
' 1. The image. It carries the commit it was built from as a label. When lab\ or tftcoach\ has a newer commit, it is built
'    again from that commit, so work that is not committed yet never gets in. Log: data\lab\image-last.log.
'    Not while a lab container runs: a run of many containers in a row must not change its image halfway.
' 2. Heavy runs. scripts\idle.ps1 is the only door for them: it decides when they may run and stops them. It is started
'    here when a job in data\lab\idle\jobs has no done.txt and no failed.txt, and it ends by itself when none is left.
Option Explicit
Dim sh, fso, repo, docker, git, note, record, commit, f, dir

Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
repo = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
If Not fso.FolderExists(repo & "\data\lab") Then WScript.Quit 0
docker = sh.ExpandEnvironmentStrings("%ProgramFiles%\Docker\Docker\resources\bin\docker.exe")
If Not fso.FileExists(docker) Then docker = "docker"
git = sh.ExpandEnvironmentStrings("%ProgramFiles%\Git\cmd\git.exe")
If Not fso.FileExists(git) Then git = "git"
git = """" & git & """ --no-optional-locks -C """ & repo & """ "
docker = """" & docker & """ "

note = repo & "\data\lab\image-note.txt"
record = repo & "\data\lab\image-last.log"
commit = Answer(git & "log -1 --format=%H -- lab tftcoach")
If Len(commit) = 40 Then
    If Answer(docker & "image ls -q --filter label=tft.commit=" & commit & " tft-lab:latest") = "" And Not Recent(record) _
            And Answer(docker & "ps -q --filter ancestor=tft-lab") = "" Then
        sh.Run "cmd.exe /s /c ""(" & git & "archive " & commit & " lab tftcoach | " & docker & _
            "build -q -f lab/Dockerfile -t tft-lab --label tft.commit=" & commit & " -) > """ & record & """ 2>&1""", 0, True
    End If
End If

dir = repo & "\data\lab\idle\"
If fso.FolderExists(dir & "jobs") Then
    For Each f In fso.GetFolder(dir & "jobs").Files
        If LCase(fso.GetExtensionName(f.name)) = "json" Then
            If Waiting(dir & fso.GetBaseName(f.name)) Then
                sh.Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & repo & "\scripts\idle.ps1""", 0, False
                Exit For                         ' a second one ends at once: idle.ps1 allows only one
            End If
        End If
    Next
End If

' The first line a command prints, or "" when it fails.
Function Answer(cmd)
    Dim t
    Answer = ""
    If sh.Run("cmd.exe /s /c """ & cmd & " > """ & note & """ 2>nul""", 0, True) <> 0 Then Exit Function
    Set t = fso.OpenTextFile(note, 1)
    If Not t.AtEndOfStream Then Answer = Trim(t.ReadLine)
    t.Close
End Function

' A build that failed, or still runs, is not tried again for 20 minutes.
Function Recent(path)
    Recent = False
    If fso.FileExists(path) Then Recent = DateDiff("n", fso.GetFile(path).DateLastModified, Now) < 20
End Function

Function Waiting(folder)
    Waiting = Not fso.FileExists(folder & "\done.txt") And Not fso.FileExists(folder & "\failed.txt")
End Function
