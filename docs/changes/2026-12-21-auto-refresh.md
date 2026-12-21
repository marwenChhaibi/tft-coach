# Auto-refresh after each game

**What**
A Windows scheduled task, "tft-coach refresh", runs `scripts/refresh.vbs` every 5 minutes and at
log-on. Within 5 minutes of a game ending, the round reports and the index are rebuilt.

**How it stays out of the way**
- `wscript.exe //B` with window style 0: no window opens, nothing takes focus.
- It quits at once while `League of Legends.exe` is running, so it never competes with a game.
- All the work runs in the `tft-coach` image: `--rm`, `--network none`, `--cpus 1`, recorder folders
  mounted read-only. No container is kept.
- `rounds --if-changed` hashes every recorder file's path, size and modified time and compares it with
  `data/.rounds-stamp`. Nothing changed: the container exits in about 2 s. A new game: the full rebuild
  takes about 30 s. The stamp is written only after a good run, so a failed run is retried.
- The last run's output is in `data/refresh-last.log`.
- Docker Desktop not running: the run fails quietly and the next one tries again.

**Remove it**: `Unregister-ScheduledTask -TaskName "tft-coach refresh" -Confirm:$false`.
After a code change, rebuild the image (`docker build -t tft-coach .`); the task uses the image as built.

Note: VBScript is still installed on Windows 11 but Microsoft plans to remove it. If that happens,
the launcher must change; the task will then fail without any window.

**Tests**: 81 pass in Docker (6 new, `tests/test_refresh.py`). Checked by hand: first launcher run
rebuilt all pages (29 s), the second printed "no new games since the last run" (2.4 s), no container left.
