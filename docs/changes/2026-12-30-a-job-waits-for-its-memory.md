# A job waits for its memory, and stops when it is killed twice

**What was wrong.** A long run asked for 10 GB and got 3, because the PC had little memory free. It still started 11
processes. Docker ended it, no piece was finished, and the starter began it again with even less. It could have gone on
like that for 60 times.

**What changed in `scripts/idle.ps1`.**

- A job can name `gb_least`. With less than that it waits and the log says how much it needs and how much is there.
- A job that is killed twice in a row (exit code 137) without one more finished piece is not started again. The log and
  `failed.txt` say so, with the memory it had. A finished piece, a normal end or a stop for a game sets the count back.
- `gb_each` was there already: fewer processes when memory is short. The run that failed did not use it.

**Measured.** Questions 3 and 12 with 3 processes: 1.4 GB at the highest, of which about 0.22 GB are the fight programs
of each process. The earlier run with 10 processes needed 3.9 GB. So a run counts 0.5 GB for each process.

**Tried.** `idle.ps1 -Check` has twelve new rules, and `test_blocks` one new test that fails on the script before. A
small job that takes more than its 1 GB was started four times in four minutes before, and twice now. A job that needs
99 GB was started before, and waits now.

Nothing in the simulator or the bot changes.
