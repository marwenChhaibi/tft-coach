# A reserve day for the second asking

**What:** the second asking of the rank download may now also begin on 6 January, if 5 January was lost to the machine: PC or
Docker off, a game open, or no room under the request limits. It does not begin on the 6th if

- there was no valid go on 5 January (one written only on the 6th does not help),
- MetaTFT refused any of our jobs on 5 or 6 January,
- the files do not show that the machine was the reason. The log says so, and only a written yes for that day opens it
  (`ranks reserve --who NAME --why TEXT`). That yes opens nothing else: not a missing go, not a refusal.

There is no second reserve day.

**How the reason is seen:** every try on 5 January after 13:00 UTC now writes down why it did not begin
(`data/ranks/reserve.jsonl`). A game or a full day in it counts as the machine, and so does an hour without a sign of any job.
A try that found the door open and still did not begin, errors of the site at the end of the Challenger download, or silence
of this program while other jobs worked do not count.

**Ticks of 5 January:** `refresh.vbs` quits when a game is open, so this program never saw most games and an evening of games
looked like an unknown reason. On 5 and 6 January `refresh.vbs` now first writes one line per tick with the time and "game" or
"free" (`data/ranks/ticks-5-january.txt`). A "game" line counts as a game open. An hour of silence counts as "PC off" only
where no "free" line stands in it. "Free" lines without a try of this program mean that the PC was on and the fault is ours
or Docker's: that needs the written yes, also when there was a short game the same day. Without any line, tries that stop
are an unknown reason.

**Goes:** `daily go` keeps the go that a new one replaces (`…-go-before.jsonl`), so a go renewed on the 6th does not hide the
one of the 5th.

**Why:** one evening with a game or a PC that is off would have ended the whole rank comparison. The rule is on its page,
written before any result by rank.

**Unchanged:** the last game time (5 January 13:00 UTC), the Challenger list and its games first, one check after the second
asking, the end on 9 January.

**Checked:** tests first, they failed. The new lines of `refresh.vbs` were run in a test folder: "free", "game", and nothing
outside the two days. No request was sent, no go was written.
