# The lab README names the download speed in force

**What:** the row on `daily.py` in `lab/README.md` now says two requests a minute, so at most 120 in any hour and 2880 in any 24 hours,
since 30 December, 07:28 UTC. It also says that the speed changes by one step at a time and is never above four a minute.

**Why:** the row still gave the limits of the first step. Its 250 an hour is a ceiling in the code that no step reaches.

**Checked:** against `python -m tftlab.daily status` and `tftcoach/gate.py`. Only text changed.
