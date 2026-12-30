# A second copy of the raw recordings that only ever adds

**What:** `scripts/second_copy.py` copies new files from `data/raw` into a folder outside the repository. A file that is already there is
compared: if it differs, the script names it and changes neither side. It never deletes or overwrites a recording. Each run ends with a
count and the prints (sha256) of all files on both sides, and keeps the list of prints beside the copy.

**Why:** the raw recordings exist only once. A wrong command or a faulty program could destroy them, and they may not be available again.

**When it runs:** by hand, after a download day. It does nothing while a game is open, while a download runs, or within ten minutes of the
last request to MetaTFT, and it looks again before each file. If it can't tell, it doesn't copy.

**Checked:** 10 tests on made-up files: new, same, different and vanished files, half a file, a damaged copy, a game that starts in the
middle, and a wrong folder. With the guards against overwriting taken out, tests fail.

**Limits:** the copy is on the same disk. It helps against mistakes, not against a broken disk. It holds player names, so it stays out of
git and off every server. MetaTFT's own lookup files are not in it, because they were never saved on this PC.
