' tft-coach auto-refresh: rebuild the round reports when a recorder saved a new game.
' Started by the "tft-coach refresh" scheduled task every 5 minutes with wscript.exe //B, so no
' window ever opens. All the work runs in the tft-coach Docker image (--rm, --network none,
' recorder folders mounted read-only). It does nothing while a game is running, and the container
' exits at once when no recorder file changed (see tftcoach/refresh.py).
' Before that, a separate container (the only one with network) downloads the tactics.tools stats
' when its cache is over 12 hours old; it mounts nothing but the data folder.
' After it, with a Riot key in .env, the L1 containers (network) download top players' games every 12 h
' and write the comp & items report on new games; the AI debrief container (network) explains new
' games once each; then the pages are rebuilt.
Option Explicit
Dim sh, fso, repo, docker, academy, meta, cmd, procs, keyfile, envfile

Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

Set procs = GetObject("winmgmts:\\.\root\cimv2").ExecQuery( _
    "select ProcessId from Win32_Process where Name = 'League of Legends.exe' or Name like 'TFTClient%' or Name = 'Wow.exe' or Name = 'WowT.exe' or Name = 'WowB.exe' or Name = 'WowClassic.exe' or Name = 'hoi4.exe'")   ' as in idle.ps1
If WScript.Arguments.Named.Exists("look") Then WScript.Quit Abs(procs.Count > 0)   ' only looks: exit code 1 in a game, else 0
repo = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
sh.Run "wscript.exe //B //Nologo """ & repo & "\scripts\game-look.vbs""", 0, False   ' tells the web app every 10 seconds if a game is open; one at a time
Dim utc                                          ' 5 January: one line per tick, local time with its offset and "game" or "free";
If Now >= DateSerial(2027, 1, 5) And Now < DateSerial(2027, 1, 7) Then   ' ranks.py reads on the 6th whether the PC was off, in a game or free
    On Error Resume Next
    Set utc = CreateObject("WbemScripting.SWbemDateTime")
    utc.SetVarDate Now, True
    With fso.OpenTextFile(repo & "\data\ranks\ticks-5-january.txt", 8, True)
        If procs.Count > 0 Then .WriteLine utc.Value & " game" Else .WriteLine utc.Value & " free"
        .Close
    End With
    On Error GoTo 0
End If
If procs.Count > 0 Then                          ' the web app asks nothing while this sign is fresh (backend/app/after_game.py)
    On Error Resume Next
    fso.CreateTextFile(repo & "\data\in-game", True).Close
    On Error GoTo 0
End If
If procs.Count > 0 Then WScript.Quit 0          ' in a game: never compete with it for the CPU

On Error Resume Next                             ' the page to read before a game and the rules for the review after it; they stay out of this repository
fso.CopyFile repo & "\..\reports\TFT pre-game page.md", repo & "\data\pregame.md", True
fso.CopyFile repo & "\..\reports\TFT rules table.md", repo & "\data\rules.md", True
On Error GoTo 0

Dim daily, sign                                  ' the daily download (scripts\daily.vbs) or L6 is running: MetaTFT gets one job at a time
daily = False
sign = repo & "\data\lab\daily-alive"
On Error Resume Next                             ' the file may go away while we look
If fso.FileExists(sign) Then daily = DateDiff("s", fso.GetFile(sign).DateLastModified, Now) < 60
On Error GoTo 0
docker = sh.ExpandEnvironmentStrings("%ProgramFiles%\Docker\Docker\resources\bin\docker.exe")
If Not fso.FileExists(docker) Then docker = "docker"
academy = sh.ExpandEnvironmentStrings("%APPDATA%\TFTAcademy")
meta = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%\Overwolf\CefBrowserCache\Default\IndexedDB\" & _
    "overwolf-extension_aheglebeeekjdnkljmpngplhpedgejncjhojnndh_0.indexeddb.blob")
keyfile = sh.ExpandEnvironmentStrings("%USERPROFILE%\Desktop\claude api key.txt")
envfile = repo & "\.env"

' window style 0 = hidden; True = wait, so runs never overlap
cmd = """" & docker & """ run --rm --cpus 1 -v """ & repo & "\data:/data"" tft-coach stats"
sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\stats-last.log"" 2>&1""", 0, True

' L6 (network, mounts only the data folder): the list of top-ladder players' MetaTFT app recordings,
' one list per UTC day, before every other MetaTFT job (tftcoach\day.py); the rounds run below compares your games with them on challengers.html.
If Not daily Then
    cmd = """" & docker & """ run --rm --cpus 1 -v """ & repo & "\data:/data"" tft-coach challengers"
    sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\challengers-last.log"" 2>&1""", 0, True
    ' That job takes up to half an hour, but the scheduled task ends this script after 15 minutes and the job goes
    ' on without it. So it may still be running from an earlier tick: then the MetaTFT steps below wait for a later one.
    cmd = """" & docker & """ run --rm --network none --cpus 1 -v """ & repo & "\data:/data"" tft-coach challengers --running"
    daily = (sh.Run("cmd.exe /s /c """ & cmd & """", 0, True) = 3)
End If

' L6 only lists the games; the daily download below (scripts\daily.vbs) fetches each game file once. This step
' (no network) reads those files: L6's numbers, and the units on every round for the web app's meta page.
cmd = """" & docker & """ run --rm --network none --cpus 1 -v """ & repo & "\data:/data"" tft-coach-api python -m jobs.challenger_boards"
sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\boards-last.log"" 2>&1""", 0, True

cmd = """" & docker & """ run --rm --network none --cpus 1" & _
      " -v """ & academy & ":/academy:ro""" & _
      " -v """ & meta & ":/metatft:ro""" & _
      " -v """ & repo & "\data:/data""" & _
      " tft-coach rounds --if-changed"
sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\refresh-last.log"" 2>&1""", 0, True

' L1 (network, Riot key from .env): top players' games at most every 12 h, then the comp & items
' report on your latest games. The sync starts without waiting (a first download takes hours with a
' development key) and skips itself while another one runs; its progress is in l1-sync-last.log,
' each tick's skip message in l1-sync-tick.log. A Riot developer key lasts 24 h: once it expires
' both steps stop with "key rejected or expired" in their log and nothing else changes.
If fso.FileExists(envfile) Then
    cmd = """" & docker & """ run --rm --cpus 1 --env-file """ & envfile & """" & _
          " -v """ & repo & "\data:/data"" tft-coach sync --tiers challenger,grandmaster --max-age-hours 12 --log /data/l1-sync-last.log"
    sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\l1-sync-tick.log"" 2>&1""", 0, False
    cmd = """" & docker & """ run --rm --cpus 1 --env-file """ & envfile & """" & _
          " -v """ & repo & "\data:/data"" tft-coach coach --last 5"
    sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\l1-coach-last.log"" 2>&1""", 0, True
End If

' Web app (image tft-coach-api, built by docker compose; network, mounts only the data folder):
' unit / item / trait / augment icons from CommunityDragon, then Data Dragon, into data\assets. It
' checks the sources' versions every 12 h and downloads only the icons it does not have yet.
cmd = """" & docker & """ run --rm --cpus 1 -v """ & repo & "\data:/data"" tft-coach-api python -m jobs.assets"
sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\assets-last.log"" 2>&1""", 0, True

' Everybody's games for the web app's Stats tab (network, mounts only the data folder): MetaTFT's comp
' statistics into data\global\stats.json, once per UTC day, after the list and the recordings, so usually
' in a later tick than theirs (tftcoach\day.py); gate.py sets the speed. A failed run keeps the last copy.
If Not daily Then
    cmd = """" & docker & """ run --rm --cpus 1 -v """ & repo & "\data:/data"" tft-coach-api python -m jobs.global_stats"
    sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\global-last.log"" 2>&1""", 0, True
End If

' One database for analysis, data\collect\collect.db (network, mounts only the data folder): MetaTFT's
' statistics by rank (once per UTC day, after the recordings), tactics.tools' five rank files and TFT
' Academy's comp list (at most every 12 h), plus the files and games the steps above already downloaded. Waits, so MetaTFT never gets two
' jobs at once. With a Riot key, a small sample of raw games from other ranks and regions follows
' without waiting (at most every 12 h; it skips itself while another one runs).
If Not daily Then
    cmd = """" & docker & """ run --rm --cpus 1 -v """ & repo & "\data:/data"" tft-coach collect"
    sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\collect-last.log"" 2>&1""", 0, True
End If
If fso.FileExists(envfile) Then
    cmd = """" & docker & """ run --rm --cpus 1 --env-file """ & envfile & """" & _
          " -v """ & repo & "\data:/data"" tft-coach collect --riot"
    sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\collect-riot-last.log"" 2>&1""", 0, False
End If

' Your ranked standing for the web app's profile (Riot key from .env, never written anywhere) into
' data\profile\rank.json, at most every 10 minutes. With an expired key the last rank read stays.
If fso.FileExists(envfile) Then
    cmd = """" & docker & """ run --rm --cpus 1 --env-file """ & envfile & """" & _
          " -v """ & repo & "\data:/data"" tft-coach-api python -m jobs.rank"
    sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\rank-last.log"" 2>&1""", 0, True
End If

' AI debrief of the games that have none yet (network; mounts only the data folder and the key file,
' read-only). Skipped when the key file is missing, so Docker never creates a folder in its place.
If fso.FileExists(keyfile) Then
    cmd = """" & docker & """ run --rm --cpus 1 -v """ & repo & "\data:/data""" & _
          " -v """ & keyfile & ":/run/secrets/anthropic:ro"" tft-coach debrief"
    sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\debrief-last.log"" 2>&1""", 0, True
End If

' put new debriefs and L1 links on their pages now (exits at once when nothing changed)
cmd = """" & docker & """ run --rm --network none --cpus 1" & _
      " -v """ & academy & ":/academy:ro""" & _
      " -v """ & meta & ":/metatft:ro""" & _
      " -v """ & repo & "\data:/data""" & _
      " tft-coach rounds --if-changed"
sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\refresh2-last.log"" 2>&1""", 0, True

' The lab's second line of each stored game: own cells, shops and the encounter flag, and before it your new games
' (lab\tftlab\line2.py; no network). After a download or a day, whichever comes first, so usually once a day.
' A run that fails leaves no line2-done.txt and is tried again after an hour.
' Not before 30 December: on the 29th the downloads are being measured.
If Date >= DateSerial(2026, 12, 30) And fso.FolderExists(repo & "\data\lab") And fso.FolderExists(meta) And Not daily Then
    If LinesDue(repo & "\data\lab\line2-done.txt", repo & "\data\lab\line2-last.log", repo & "\data\lab\challengers.jsonl.gz") Then
        On Error Resume Next
        fso.DeleteFile repo & "\data\lab\line2-done.txt", True
        On Error GoTo 0
        cmd = """" & docker & """ run --rm --pull never --network none --cpus 1 --memory 2g" & _
              " -v """ & meta & ":/metatft:ro""" & _
              " -v """ & repo & "\data:/data"" tft-lab python -m tftlab.line2 run"
        If sh.Run("cmd.exe /s /c """ & cmd & " > """ & repo & "\data\lab\line2-last.log"" 2>&1""", 0, True) = 0 Then
            fso.CreateTextFile(repo & "\data\lab\line2-done.txt", True).Close
        End If
    End If
End If

' The lab: its image follows the last lab commit, and waiting heavy runs get their one door, idle.ps1. Waited for (a build
' takes seconds): the daily job below opens a lab container, and no image is built beside one.
sh.Run "wscript.exe //B """ & repo & "\scripts\lab.vbs""", 0, True

' Once after each list until 5 January, then retries until 10 January: the recordings of the challenger games L6
' listed, for the lab. Last, so no MetaTFT step above is still running; not waited for.
If Not daily Then sh.Run "wscript.exe //B """ & repo & "\scripts\daily.vbs""", 0, False

' The rank comparison's download, where a list of players was made and a go for the ranks was given (the go for the
' Challenger download does not count); not waited for. Whether it may run is decided in
' lab\tftlab\ranks.py: one at a time, after the day's list and its games, no game open, not once it is finished. No --name:
' a container that died with the PC would keep the name, and nothing could start again.
If fso.FolderExists(repo & "\data\ranks") And fso.FileExists(repo & "\data\lab\ranks-go.json") And Now < DateSerial(2027, 1, 11) Then
    cmd = """" & docker & """ run --rm --pull never --cpus 1 --memory 3g -e PYTHONUNBUFFERED=1" & _
          " -v """ & repo & "\data:/data"" tft-lab python -m tftlab.ranks run"
    sh.Run "cmd.exe /s /c """ & cmd & " >> """ & repo & "\data\ranks\run-last.log"" 2>&1""", 0, False
End If

' No good run yet, or the last one is a day old or older than the last download. After a failure: once an hour.
Function LinesDue(made, log, store)
    LinesDue = True
    If Not fso.FileExists(made) Then
        If fso.FileExists(log) Then LinesDue = DateDiff("n", fso.GetFile(log).DateLastModified, Now) >= 60
        Exit Function
    End If
    LinesDue = DateDiff("h", fso.GetFile(made).DateLastModified, Now) >= 24
    If fso.FileExists(store) Then
        If DateDiff("s", fso.GetFile(made).DateLastModified, fso.GetFile(store).DateLastModified) > 0 Then LinesDue = True
    End If
End Function
