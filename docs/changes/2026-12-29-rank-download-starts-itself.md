# The rank download starts itself

**What:** `scripts/refresh.vbs` now starts `tftlab.ranks run` at the end of its 5-minute round: hidden, not waited for, in Docker
with `--rm`, one processor and 3 GB. Only the first asking, never the second one (`again`).

**Why:** the download takes more than a day with its breaks. A script in an open session started it until now, so a PC restart or
a closed app would have ended it.

- **One at a time.** The download holds a lock on `data/ranks/run.lock` (`ranks.alone`). A second start sees it, says "another
  rank download is running" and leaves without a request or a line in the record. The system gives the lock back when the
  process or its container is gone, so the file that a dead container leaves behind blocks nothing. The container has no fixed
  name for the same reason: a dead container would keep the name. `ranks list` takes the same lock.
- **Whether it may run** is still decided in the code: the day's Challenger list and its games first, no game open, the go, 500
  requests an hour for all jobs, the stop after "too many requests" or a refusal, the end on 10 January.
- **Not again once it has ended** (`ranks.over`): when every pair has its players or nobody is left to ask, later starts leave at
  once. After a run that ended with failures there is an hour without a new start.
- Its output is in `data/ranks/run-last.log`. It only starts where a list of players was made (`data/ranks`).

**Checked:** tests for a second start, a killed first one, the end and the rest after failures. With two real containers on the
Windows folder: the second one was turned away, and after killing the first the next one got the lock.
