# MetaTFT: 100 requests a minute instead of a daily limit

**What:** `tftcoach/gate.py` now allows at most 100 requests in any 60 seconds, all jobs together, and no daily limit. For now requests
start at least one second apart, so about 60 a minute. A job takes its place in `data/requests/pace.json`, under a lock, before it sends.
A full minute makes a job wait; it does not end it.

- **Slower by itself:** after "too many requests" nobody asks before the time MetaTFT gave (a minute if it gave none), and the gap doubles
  for a day, up to 8 seconds. After a slow answer the site gets as much rest as it took. Asked to stay away for over 2 minutes, all jobs stop until then.
- **Closed:** when the log or the pace file can't be read or written, and when less than 100 GB is free. A damaged pace file counts as a full minute at the slowest speed.
- **Pauses:** the list and the recordings now wait half a second after an answer (was 3 seconds); the gate sets the speed.
- **Still one list of top-300 games a day.** A download now follows each finished list instead of a fixed time of day. Two lists a day were tried in the first commit and taken back the same hour, before one ran: they would keep games that one list misses, and the frozen tests count what is kept.
- **5 January** keeps its one list after 13:00 UTC.
- A second "too many requests" on the same day still stops the recordings, also when the first came in an earlier download that day.

**Unchanged:** the stop on 401, 403 and 451, private games skipped, no player names in the log, the new reading of the terms before
1 January, nothing after 10 January.

**Why:** Marwen raised the limit on 28 December.

**Checked:** The tests were written first and failed. They cover two real processes at once, midnight, a computer time set back, a damaged file and a full disk.

**Limits:** Only the speed changed. Which games count for a frozen test is decided by its own page, as before.
