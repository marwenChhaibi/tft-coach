# One request a minute to MetaTFT

**What.** All MetaTFT jobs together now send at most one request a minute (`GAP` in `tftcoach/gate.py`, before: one every
4 seconds). That is 60 an hour and 1440 in 24 hours at most. The ceilings of 250 an hour and 2000 in 24 hours stay as
a second stop. No limit went up.

**Why.** The site answered "too many requests" in the night to 29 December, and Marwen asked for a lower rate.

**After a refusal** the gap doubles: 2 minutes, then 4, then 8 at most. The old maximum of 32 seconds was below the new
gap, so a refusal could have made us faster. Now it can't: `MAX_GAP` is counted from `GAP`, with a test.

**What the slower speed would have broken, and what we did**

- A list of games now takes about five hours, so a game can start in the middle of it. The recordings stop and go on
  later, as before. The list and the daily statistics can't go on later, so they now wait at the gate while a game is
  open, or while nobody has looked for one in the last 30 seconds. They give up after 12 hours.
- While the list waits it writes a sign of life every 10 minutes, so it doesn't look dead after 2 hours.
- The list, the statistics by rank and the global statistics can each run only once at a time. The refresh ticks every
  5 minutes and would have started second copies.
- Before 20:00 UTC the statistics wait until the day's recordings have ended, not only until they have started. From
  20:00 UTC they may go beside them, as before.
- The rank download counted on 250 requests an hour. It now counts with the 60 that fit, and leaves half of each hour to
  the statistics until these are done.

**Not changed.** The stop on 401, 403, 429 and 451, both goes, the order of the day, nothing locked is read.

**Checked.** Tests in Docker. A dry run on a copy of the real data, with a made-up time and no network: the recordings
start at 19:52 UTC, 369 requests go out exactly 60 seconds apart, and the run ends at 02:00 UTC. Then the next list is due.
