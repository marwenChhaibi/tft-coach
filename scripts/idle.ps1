# Runs heavy lab work in Docker only while the PC is free, and stops it when a game starts or somebody comes back.
#
# The only door for heavy runs. lab.vbs starts it hidden when a job is waiting (refresh.vbs, every 5 minutes).
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\idle.ps1            (start it hidden)
#   ... -Check          tries the rules below on made-up readings, starts nothing
#   ... -Look           says what it sees now, starts nothing
#
# Work starts after 10 quiet minutes: no game, and no keyboard or mouse. With the file data\lab\idle\while-working.txt
# only games count, not the keyboard and mouse, and work gets 6 processors while somebody is there. It looks every 4 seconds; when a game starts it ends its own container.
# While it runs it writes to data\lab\idle\signal\alive; work that no longer sees a change ends itself (tftlab.blocks).
#
# Jobs: data\lab\idle\jobs\NAME.json, done in the order of their names:
#   {"image": "tft-lab", "command": ["python", ...], "mounts": [["C:/folder", "/inside"]], "memory_gb": 4}
# With "gb_each": 0.6 a job gets fewer processes when memory is short, so that each has that many GB.
# With "gb_least": 5 a job waits until it can have 5 GB. Killed twice in a row without one more finished piece, it has failed.
# Every mount is read-only. The job writes in /out = data\lab\idle\NAME. Exit code 0: done, 3: stopped, go on later,
# anything else: failed, not tried again until NAME\failed.txt is removed. This script ends when no job is left.
param([switch]$Check, [switch]$Look, [string]$Folder = '', [int]$QuietSeconds = 600, [int]$Threads = 0,
      [switch]$WhileWorking, [int]$Minutes = 0)
$ErrorActionPreference = 'Stop'

$EVERY = 4               # seconds between two looks
$KEEP_GB = 4             # memory left free for the PC when work starts
$LOW_GB = 2.5            # work ends when less than this is free
$KEEP_THREADS = 2
$MOST = 11               # processors for work while the PC is free
$MOST_WORKING = 6        # the same while somebody may be using it
$MOST_TIMES = 60         # so often work that Docker ended is started again, a minute apart
$MOST_STUCK = 2          # killed so often in a row without one more finished piece, work is not started again

# Games by the name of their program. 'League of Legends' is the game itself; the client and the launchers are not here.
$GAMES = 'League of Legends', 'TFTClient', 'Wow', 'WowT', 'WowB', 'WowClassic', 'hoi4'
# Any program inside these folders is a game, unless its name says it is a helper.
$FOLDERS = '\\steamapps\\common\\(?!Steamworks Shared\\)', '\\XboxGames\\', '\\Epic Games\\(?!Launcher\\)', '\\GOG Galaxy\\Games\\'
$HELPERS = 'launcher|crash|helper|report|install|setup|redist|dowser|browser|overlay|service|updat'
# Full-screen windows that are not a game: the desktop, the lock screen, the sign-in screen.
$DESK = 'explorer', 'LockApp', 'LogonUI', 'SearchHost', 'StartMenuExperienceHost', 'ShellExperienceHost'

function Test-Game($name, $path) {
    if ($GAMES -contains $name) { return $true }
    if ($path -and $name -notmatch $HELPERS) { foreach ($f in $FOLDERS) { if ($path -match $f) { return $true } } }
    return $false
}

# A window as large as its whole screen, or Windows saying that a full-screen program runs (2, 3, 4).
function Test-Full($name, $covers, $state) {
    if (-not $name -or $DESK -contains $name -or $name -like '*.scr') { return $false }
    return ($covers -or $state -in 2, 3, 4)
}

# The one rule. $last: when a game was last seen. Gives why work may not run now, or ''.
function Get-Block($now, $last, $game, $away, $free, $running, $quiet, $working) {
    if ($game) { return "game: $game" }
    if (-not $working -and $away -lt $quiet) { return 'somebody is at the PC' }
    if (($now - $last) -lt $quiet) { return 'a game ran less than the quiet time ago' }
    if ($running) { if ($free -lt $LOW_GB) { return 'little memory left' } }
    elseif ($free -lt $KEEP_GB + 2) { return 'little memory left' }
    return ''
}

# How many processors work may take now. $asked: -Threads, 0 when not given.
function Get-Threads($all, $asked, $working) {
    $n = [Math]::Min($all - $KEEP_THREADS, $(if ($working) { $MOST_WORKING } else { $MOST }))
    if ($asked -gt 0) { $n = [Math]::Min($n, $asked) }
    return [int][Math]::max(1, $n)
}

# How many processes fit: with too many for its memory, a job is killed and never finishes.
function Get-Processes($threads, $gb, $each) {
    if (-not $each) { return $threads }
    return [int][Math]::max(1, [Math]::Min($threads, [Math]::Floor($gb / $each)))
}

# The memory a job gets: what it asks for, but the PC keeps its own. $free: GB free on the PC.
function Get-Gb($asked, $free) { return [Math]::Floor([Math]::Min([double]$asked, $free - $KEEP_GB)) }

# With "gb_least" in a job: with less it waits, for it would be killed again and again. -> why it waits, or ''.
function Get-Room($gb, $least) {
    if ($least -and $gb -lt $least) { return "this job needs $least GB, $gb GB are there" }
    return ''
}

# How often in a row work was killed without one more finished piece. $had, $has: finished pieces at its start and its end.
function Get-Stuck($code, $stuck, $had, $has) {
    if ($has -gt $had -or $code -in 0, 3) { return 0 }
    if ($code -eq 137) { return $stuck + 1 }
    return $stuck
}

# Did Docker or the PC end the work, and not a mistake in it? Then it goes on later. $code: exit code, $said: what docker wrote,
# $times: how often this happened already, a minute apart. $stuck: from Get-Stuck.
function Test-Again($code, $said, $times, $stuck = 0) {
    if ($times -ge $MOST_TIMES -or $stuck -ge $MOST_STUCK) { return $false }
    return ($code -in 125, 137, 143 -or "$said" -match 'error during connect|Cannot connect to the Docker|error waiting for container')
}

# With while-working.txt: is somebody there now? Work gets fewer processors only then.
function Test-InUse($working, $away, $quiet) { return [bool]($working -and $away -lt $quiet) }

if ($Check) {
    $script:bad = 0
    function Assert-Same($what, $got, $want) { if ("$got" -ne "$want") { $script:bad++; "WRONG $what`: got '$got', want '$want'" } }
    $steam = 'C:\Program Files (x86)\Steam'
    Assert-Same 'league' (Test-Game 'League of Legends' $null) $true
    Assert-Same 'tft' (Test-Game 'TFTClient' $null) $true
    Assert-Same 'wow' (Test-Game 'wow' 'C:\Program Files (x86)\World of Warcraft\_retail_\Wow.exe') $true
    Assert-Same 'unknown steam game' (Test-Game 'abc' "$steam\steamapps\common\Some Game\bin\abc.exe") $true
    foreach ($n in 'steam', 'steamwebhelper', 'Battle.net', 'Agent', 'Riot Client', 'RiotClientServices', 'LeagueClient',
                   'LeagueClientUx', 'vgtray', 'Overwolf', 'Discord', 'chrome') { Assert-Same $n (Test-Game $n "$steam\$n.exe") $false }
    Assert-Same 'steam tools' (Test-Game 'x' "$steam\steamapps\common\Steamworks Shared\x.exe") $false
    Assert-Same 'game launcher' (Test-Game 'dowser' "$steam\steamapps\common\Hearts of Iron IV\dowser.exe") $false
    Assert-Same 'unknown full screen' (Test-Full 'abc' $true 5) $true
    Assert-Same 'exclusive full screen' (Test-Full 'abc' $false 3) $true
    Assert-Same 'window' (Test-Full 'abc' $false 5) $false
    Assert-Same 'desktop' (Test-Full 'explorer' $true 5) $false
    Assert-Same 'lock screen' (Test-Full 'LockApp' $true 2) $false
    Assert-Same 'free pc' (Get-Block 10000 0 '' 700 12 $false 600 $false) ''
    Assert-Same 'game starts' (Get-Block 10000 0 'Wow' 700 12 $true 600 $false) 'game: Wow'
    Assert-Same 'game while working allowed' (Get-Block 10000 0 'Wow' 700 12 $true 600 $true) 'game: Wow'
    Assert-Same '9 minutes after a game' (Get-Block 10000 9460 '' 5000 12 $false 600 $true) 'a game ran less than the quiet time ago'
    Assert-Same '10 minutes after a game' (Get-Block 10000 9400 '' 5000 12 $false 600 $true) ''
    Assert-Same 'mouse moved' (Get-Block 10000 0 '' 1 12 $true 600 $false) 'somebody is at the PC'
    Assert-Same 'mouse moved, allowed' (Get-Block 10000 0 '' 1 12 $true 600 $true) ''
    Assert-Same 'no memory to start' (Get-Block 10000 0 '' 700 5 $false 600 $false) 'little memory left'
    Assert-Same 'memory goes on' (Get-Block 10000 0 '' 700 5 $true 600 $false) ''
    Assert-Same 'memory runs out' (Get-Block 10000 0 '' 700 2 $true 600 $false) 'little memory left'
    Assert-Same 'enough memory' (Get-Processes 6 8 0.6) 6
    Assert-Same 'short of memory' (Get-Processes 6 2 0.6) 3
    Assert-Same 'very short of memory' (Get-Processes 6 0.5 0.6) 1
    Assert-Same 'job says nothing' (Get-Processes 6 2 $null) 6
    Assert-Same 'processors, free pc' (Get-Threads 20 0 $false) 11
    Assert-Same 'processors, pc in use' (Get-Threads 20 0 $true) 6
    Assert-Same 'processors, asked for more' (Get-Threads 20 18 $true) 6
    Assert-Same 'processors, asked for less' (Get-Threads 20 4 $false) 4
    Assert-Same 'processors, small pc' (Get-Threads 8 0 $false) 6
    Assert-Same 'processors, tiny pc' (Get-Threads 2 0 $false) 1
    Assert-Same "docker went away" (Test-Again 125 "" 0) $true
    Assert-Same "docker not there yet" (Test-Again 1 "error during connect: Get http" 0) $true
    Assert-Same "killed" (Test-Again 137 "" 5) $true
    Assert-Same "told to end" (Test-Again 143 "" 5) $true
    Assert-Same "a mistake in the work" (Test-Again 1 "ValueError: seven" 0) $false
    Assert-Same "killed for an hour" (Test-Again 137 "" 60) $false
    Assert-Same 'memory for a job' (Get-Gb 10 9.7) 5
    Assert-Same 'memory for a job, plenty' (Get-Gb 10 20) 10
    Assert-Same 'the job has room' (Get-Room 5 5) ''
    Assert-Same 'too little for this job' (Get-Room 3 5) 'this job needs 5 GB, 3 GB are there'
    Assert-Same 'the job names no least' (Get-Room 2 $null) ''
    Assert-Same 'killed once, nothing finished' (Get-Stuck 137 0 4 4) 1
    Assert-Same 'killed again, nothing finished' (Get-Stuck 137 1 4 4) 2
    Assert-Same 'killed after a finished piece' (Get-Stuck 137 1 4 5) 0
    Assert-Same 'docker went away, not memory' (Get-Stuck 125 1 4 4) 1
    Assert-Same 'told to stop, not killed' (Get-Stuck 3 1 4 4) 0
    Assert-Same 'killed twice for nothing' (Test-Again 137 '' 1 2) $false
    Assert-Same 'killed once for nothing' (Test-Again 137 '' 0 1) $true
    Assert-Same "in use, somebody there" (Test-InUse $true 5 600) $true
    Assert-Same "in use, nobody there" (Test-InUse $true 600 600) $false
    Assert-Same "only the free pc" (Test-InUse $false 5 600) $false
    if ($script:bad) { exit 1 }
    'all rules as expected'; exit 0
}

Add-Type -Namespace Lab -name Pc -MemberDefinition @'
[StructLayout(LayoutKind.Sequential)] public struct Input { public uint size; public uint time; }
[StructLayout(LayoutKind.Sequential)] public struct Box { public int l, t, r, b; }
[StructLayout(LayoutKind.Sequential)] public struct Screen { public int size; public Box all; public Box work; public uint flags; }
[DllImport("user32.dll")] static extern bool GetLastInputInfo(ref Input i);
[DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
[DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr w, out uint id);
[DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr w, out Box b);
[DllImport("user32.dll")] static extern IntPtr MonitorFromWindow(IntPtr w, uint f);
[DllImport("user32.dll")] static extern bool GetMonitorInfo(IntPtr m, ref Screen s);
[DllImport("user32.dll")] static extern bool SetProcessDPIAware();
[DllImport("shell32.dll")] static extern int SHQueryUserNotificationState(out int s);
public static void Ready() { SetProcessDPIAware(); }
public static double Away() { var i = new Input(); i.size = 8; if (!GetLastInputInfo(ref i)) return 0; return unchecked((uint)Environment.TickCount - i.time) / 1000.0; }
public static int State() { int s; return SHQueryUserNotificationState(out s) == 0 ? s : 0; }
public static uint Front() { uint id; var w = GetForegroundWindow(); if (w == IntPtr.Zero) return 0; GetWindowThreadProcessId(w, out id); return id; }
public static bool Covers() {
  var w = GetForegroundWindow(); Box b; var s = new Screen(); s.size = 40;
  if (w == IntPtr.Zero || !GetWindowRect(w, out b) || !GetMonitorInfo(MonitorFromWindow(w, 2), ref s)) return false;
  return b.l <= s.all.l && b.t <= s.all.t && b.r >= s.all.r && b.b >= s.all.b; }
'@
[Lab.Pc]::Ready()

function Find-Game {
    $all = [Diagnostics.Process]::GetProcesses()
    foreach ($p in $all) {
        $path = $null
        if ($GAMES -notcontains $p.ProcessName) { try { $path = $p.MainModule.FileName } catch {} }
        if (Test-Game $p.ProcessName $path) { return $p.ProcessName }
    }
    $front = [Lab.Pc]::Front()
    $name = ($all | Where-Object { $_.Id -eq $front } | Select-Object -First 1).ProcessName
    if (Test-Full $name ([Lab.Pc]::Covers()) ([Lab.Pc]::State())) { return "$name (full screen)" }
    return ''
}
function Get-Free { (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB }
function Get-Now { [Diagnostics.Stopwatch]::GetTimestamp() / [Diagnostics.Stopwatch]::Frequency }

if ($Look) {
    $t = Get-Now; $g = Find-Game; $t = (Get-Now) - $t
    "game: '$g', no input for {0:n0} s, free {1:n1} GB, full screen {2}, state {3}, looked in {4:n2} s" -f `
        [Lab.Pc]::Away(), (Get-Free), [Lab.Pc]::Covers(), [Lab.Pc]::State(), $t
    exit 0
}

$repo = Split-Path (Split-Path $MyInvocation.MyCommand.Path)
if (-not $Folder) { $Folder = "$repo\data\lab\idle" }
foreach ($d in 'jobs', 'signal') { new-item -ItemType Directory -Force "$Folder\$d" | Out-Null }
$alive = "$Folder\signal\alive"
$docker = "$env:ProgramFiles\Docker\Docker\resources\bin\docker.exe"
if (-not (Test-Path $docker)) { $docker = 'docker.exe' }
$mutex = new-object Threading.Mutex($false, 'tft-lab-idle')
try { $mine = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $mine = $true }
if (-not $mine) { 'one is running already'; exit 0 }

function Write-Log($text) {
    $line = "{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $text
    $line; [IO.File]::AppendAllText("$Folder\log.txt", "$line`r`n")
}
function Format-Arg($a) {
    if ("$a" -match '"' -or "$a" -match '\\$') { throw "not allowed in a job: $a" }
    '"' + $a + '"'
}
function Get-Job {
    foreach ($f in Get-ChildItem "$Folder\jobs" -Filter *.json | Sort-Object name) {
        $to = "$Folder\$($f.BaseName)"
        if (-not (Test-Path "$to\done.txt") -and -not (Test-Path "$to\failed.txt")) { return $f }
    }
}
function Get-Finished($to) { return @(Get-ChildItem $to -Filter block-*.json -Recurse -ErrorAction SilentlyContinue).Count }
function Start-Job1($file, $free, $cap, $most) {
    $job = Get-Content $file.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
    $to = "$Folder\$($file.BaseName)"
    new-item -ItemType Directory -Force $to | Out-Null
    $cid = "$to\container.txt"
    if (Test-Path $cid) { Remove-Item $cid }
    $gb = Get-Gb $job.memory_gb $free
    $many = Get-Processes $most $gb $job.gb_each      # enough for the most it may get later
    $list = 'run', '--rm', '--pull', 'never', '--network', 'none', '--cidfile', $cid, '--cpus', $cap, '--cpu-shares', 64,
            '--memory', "${gb}g", '--memory-swap', "${gb}g", '-e', "PROCESSES=$many", '-e', 'OPENBLAS_NUM_THREADS=1', '-e', 'OMP_NUM_THREADS=1',
            '-v', "${to}:/out", '-v', "$Folder\signal:/signal:ro"
    foreach ($m in $job.mounts) { $list += '-v', "$($m[0]):$($m[1]):ro" }
    $list += $job.image
    $list += $job.command
    [IO.File]::WriteAllText($alive, '0')
    $p = Start-Process $docker -ArgumentList (($list | ForEach-Object { Format-Arg $_ }) -join ' ') -NoNewWindow -PassThru `
        -RedirectStandardOutput "$to\last.log" -RedirectStandardError "$to\last-errors.log"
    $null = $p.Handle                              # without this the exit code is lost
    @{ name = $file.BaseName; to = $to; cid = $cid; p = $p; gb = $gb; many = $many; cap = $cap; had = Get-Finished $to }
}
# Other processors for the running container, without ending it: nothing is lost when somebody sits down or leaves. -> did it work?
function Set-Cap($job, $cap) {
    $id = if (Test-Path $job.cid) { "$(Get-Content $job.cid -Raw)".Trim() }
    if ($id -notmatch '^[0-9a-f]{64}$') { return $false }
    $u = Start-Process $docker -ArgumentList "update --cpus $cap $id" -NoNewWindow -PassThru `
        -RedirectStandardOutput "$($job.to)\update.log" -RedirectStandardError "$($job.to)\update-errors.log"
    $null = $u.Handle
    return ($u.WaitForExit(5000) -and $u.ExitCode -eq 0)
}
# Ends the one container this script started, by its id. The missing file `alive` ends the work inside by itself too.
function Stop-Job1($job) {
    if (Test-Path $alive) { Remove-Item $alive }
    for ($n = 0; $n -lt 30 -and -not $job.p.HasExited; $n++) {
        $id = if (Test-Path $job.cid) { "$(Get-Content $job.cid -Raw)".Trim() }
        if ($id -match '^[0-9a-f]{64}$') {
            $k = Start-Process $docker -ArgumentList "kill $id" -NoNewWindow -PassThru `
                -RedirectStandardOutput "$($job.to)\stop.log" -RedirectStandardError "$($job.to)\stop-errors.log"
            $null = $k.WaitForExit(3000)
        }
        $null = $job.p.WaitForExit(1000)
    }
    return $job.p.HasExited
}

$last = Get-Now                                    # a game may have ended just before: wait the quiet time first
$began = Get-Now
$job = $null; $said = ''; $n = 0; $times = 0; $later = 0; $stuck = 0
Write-Log "started: quiet time $QuietSeconds s"
try {
    while ($true) {
        $now = Get-Now
        $game = Find-Game
        if ($game) { $last = $now }
        $working = $WhileWorking -or (Test-Path "$Folder\while-working.txt")
        $free = Get-Free
        $why = Get-Block $now $last $game ([Lab.Pc]::Away()) $free ($null -ne $job) $QuietSeconds $working
        $cap = Get-Threads ([Environment]::ProcessorCount) $Threads (Test-InUse $working ([Lab.Pc]::Away()) $QuietSeconds)
        if (-not $why -and $job -and -not $job.p.HasExited -and $job.cap -ne $cap) {
            if (Set-Cap $job $cap) { $job.cap = $cap; Write-Log "$($job.name): $cap processors from now on" }
            elseif ($job.cap -gt $cap) { $why = 'fewer processors allowed now' }
        }
        if (-not $why -and $Minutes -and ($now - $began) -gt 60 * $Minutes) { $why = 'time is up' }
        if ($job -and $job.p.HasExited) {
            $code = $job.p.ExitCode
            $has = Get-Finished $job.to
            $stuck = Get-Stuck $code $stuck $job.had $has
            if ($code -eq 0) { [IO.File]::WriteAllText("$($job.to)\done.txt", (Get-Date -Format s)) }
            elseif ($code -ne 3) {
                $said2 = "$(Get-Content "$($job.to)\last-errors.log" -Raw -ErrorAction SilentlyContinue)"
                if (Test-Again $code $said2 $times $stuck) { $times++; $later = $now + 60 }
                else {
                    $end = "exit code $code$(if ($stuck -ge $MOST_STUCK) { ", killed $stuck times without one more finished piece, with $($job.gb) GB: not started again" })"
                    [IO.File]::WriteAllText("$($job.to)\failed.txt", $end); Write-Log "$($job.name): failed, $end"; $stuck = 0
                }
            } else { $times = 0 }
            Write-Log "$($job.name): ended with exit code $code$(if ($later -gt $now) { ", by Docker, again in a minute" })"
            $job = $null; continue
        }
        if ($job -and $why) {
            $ok = Stop-Job1 $job
            Write-Log ("$($job.name): stopped, $why; {0:n1} s after it was seen{1}" -f ((Get-Now) - $now), $(if (-not $ok) { ', NOT ENDED' }))
            if (-not $ok) { throw 'the container did not end' }
            $job = $null
        } elseif ($job) {
            $n++; [IO.File]::WriteAllText($alive, "$n")
        } else {
            $next = Get-Job
            if (-not $next) { Write-Log 'no job left'; break }
            if ($why -eq 'time is up') { break }
            if (-not $why -and $now -lt $later) { $why = "Docker ended the last one a moment ago" }
            if (-not $why) {
                $wants = Get-Content $next.FullName -Raw -Encoding UTF8 | ConvertFrom-Json
                $why = Get-Room (Get-Gb $wants.memory_gb $free) $wants.gb_least
            }
            if (-not $why) { $job = Start-Job1 $next $free $cap (Get-Threads ([Environment]::ProcessorCount) $Threads $false); Write-Log "$($job.name): started, $($job.gb) GB, $($job.cap) processors, $($job.many) processes"; $said = '' }
            if ($why -and $why -ne $said) { Write-Log "waiting: $why"; $said = $why }
        }
        Start-Sleep -Seconds $EVERY
    }
} finally {
    if ($job) { $null = Stop-Job1 $job }
    if (Test-Path $alive) { Remove-Item $alive }
    $mutex.ReleaseMutex()
}
