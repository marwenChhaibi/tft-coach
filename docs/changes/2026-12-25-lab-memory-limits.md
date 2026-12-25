# Lab: memory limits

**What:**
- `madeup.py regulars` makes and tests one run's games at a time. Before, it held all 2000 runs of a cell at once.
- The daily download starts its container with `--memory 2g`.
- `lab/README.md`: every command carries `--memory 2g`, the limit is written down (2g, at most 4g for a training, two containers at a time), and the shop calculator's two files are in the table.

**Why:** a long check of the same-game tester grew to 9.5 GB on a PC that is also used for playing.

**Checked:**
- Old and new `regulars` print the same 32 lines, byte for byte (25 runs per cell, 100 and 1000 games).
- The new one peaks at 144 MB with 60 runs of 1000 games. It keeps only the verdicts, so more runs add little.
- Loading the stored games takes 348 MB at most, so 2g leaves room for the daily download.

**Limits:** the daily download itself has not run with the limit yet; its first run is on 26 December. The jobs in `scripts/refresh.vbs` still start without a limit.
