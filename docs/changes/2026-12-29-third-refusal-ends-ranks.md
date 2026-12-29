# A third refusal ends the rank download for good

**What:** once MetaTFT has said "too many requests" three times, to any of our jobs, or said no once (401, 403, 451), the rank
download never starts again. A later go does not open it. It counts the answers in the request logs of all days.

**Why:** the page of the rank comparison says so: after a third refusal it ends as "not enough players". Until now a new go
would have opened the download again. There were two such answers by 29 December.

**Unchanged:** the daily Challenger download. A refusal closes it as before, until a newer go of its own.

**Checked:** tests first, they failed. On the real logs the count is two, so nothing is ended today. Also tested now: a pair
whose list is used up does not hold back the other pairs.
