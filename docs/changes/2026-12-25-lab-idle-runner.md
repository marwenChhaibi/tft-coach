# Heavy lab work runs only while the PC is free

**What:** `scripts/idle.ps1` runs jobs in Docker when nobody plays and nobody is at the PC, and stops them when that
changes. `lab/tftlab/blocks.py` cuts long work into small saved blocks, so a stopped job goes on where it was.

- It knows the game programs of League, Teamfight Tactics and World of Warcraft by name, any program in a Steam, Xbox, Epic or GOG
  games folder, and any full-screen program. Open launchers are not games.
- It looks every 4 seconds. Work starts after 10 quiet minutes without a game, keyboard or mouse. A file,
  `data/lab/idle/while-working.txt`, makes only games count.
- It leaves 2 threads and 4 GB of memory free, gives its container no network, and ends only that container, by its id.
- When the script itself is gone, the work notices within about 20 seconds and ends by itself.

**Why:** Fight simulations need much more of the PC than the small tests, and Marwen plays on it. `daily.vbs` knows only
one game program.

**Checked:** `idle.ps1 -Check` tries the rules on made-up readings, launchers and lock screen included. With a copy of
`ping.exe` as a fake `Wow.exe`, then as an unknown program in a Steam games folder, the container was gone 3 to 5 seconds
after the start. With the script ended by force, the container was gone after 19 seconds. The job, cut three times, gave
the same files as an unbroken run. `tests.test_blocks` holds the rest.

**Limits:** An unknown game in a window, outside those folders, is seen only through the keyboard and mouse. Full-screen
video counts as a game. Not tried with a real game yet. Low priority holds between containers only: Windows does not let
the script lower Docker's own priority. Nothing starts the script by itself after a restart of the PC.
