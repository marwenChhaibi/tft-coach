' tft-coach auto-refresh: rebuild the round reports when a recorder saved a new game.
' Started by the "tft-coach refresh" scheduled task every 5 minutes with wscript.exe //B, so no
' window ever opens. All the work runs in the tft-coach Docker image (--rm, --network none,
' recorder folders mounted read-only). It does nothing while a game is running, and the container
' exits at once when no recorder file changed (see tftcoach/refresh.py).
Option Explicit
Dim sh, fso, repo, docker, academy, meta, cmd, procs

Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

Set procs = GetObject("winmgmts:\\.\root\cimv2").ExecQuery( _
    "select ProcessId from Win32_Process where Name = 'League of Legends.exe'")
If procs.Count > 0 Then WScript.Quit 0          ' in a game: never compete with it for the CPU

repo = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
docker = sh.ExpandEnvironmentStrings("%ProgramFiles%\Docker\Docker\resources\bin\docker.exe")
If Not fso.FileExists(docker) Then docker = "docker"
academy = sh.ExpandEnvironmentStrings("%APPDATA%\TFTAcademy")
meta = sh.ExpandEnvironmentStrings("%LOCALAPPDATA%\Overwolf\CefBrowserCache\Default\IndexedDB\" & _
    "overwolf-extension_aheglebeeekjdnkljmpngplhpedgejncjhojnndh_0.indexeddb.blob")

cmd = """" & docker & """ run --rm --network none --cpus 1" & _
      " -v """ & academy & ":/academy:ro""" & _
      " -v """ & meta & ":/metatft:ro""" & _
      " -v """ & repo & "\data:/data""" & _
      " tft-coach rounds --if-changed"
' window style 0 = hidden; True = wait, so two runs never overlap
sh.Run "cmd.exe /s /c """ & cmd & " > """ & repo & "\data\refresh-last.log"" 2>&1""", 0, True
