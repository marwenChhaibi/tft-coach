# The refresh and the daily download now see Teamfight Tactics running

**What:** `scripts/refresh.vbs` and `scripts/daily.vbs` treat `TFTClient.exe` and `TFTClient-Win64-Shipping.exe` as a running game, like
`League of Legends.exe`. With `/look` each script only looks and ends: exit code 1 while a game runs, 0 when not.

**Why:** Teamfight Tactics now has its own program. Both scripts knew only the name of the League game, so they went on during a Teamfight Tactics game. `scripts/idle.ps1`
already knew the Teamfight Tactics program.

**Checked:** `lab/tests/test_playing.py` compares both scripts with the program names and with the list in `idle.ps1`. It fails on the old scripts
and passes on the new ones. With Teamfight Tactics open, `/look` gave 1 for both scripts, with no window, no container and no download.

**Limits:** nothing refreshes while the program is open, even between two games. A refresh that began before Teamfight Tactics was opened
still finishes its steps; the daily download stops within about 5 seconds. Other games are not looked for in these two scripts.
