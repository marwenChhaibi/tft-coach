# The last count's list is made on time, and its late games may still be downloaded

**What:**
- `tftcoach/challengers.py`: on 5 January 2027, from 01:00 to 13:00 UTC, no challenger list starts. The next one starts after 13:00 UTC.
- `lab/tftlab/daily.py`: from 6 to 9 January the daily download may also ask for games on the last count's fixed list
  (`samespot.last_list`), and only those whose known end is before 5 January 13:00 UTC. A game with no known end is not asked for.

**Why:** the last count needs a game list that starts after 5 January 13:00 UTC. Lists are 12 hours apart, and today's rhythm (00:25 and 12:25 UTC)
would put one 35 minutes too early and the next one on 6 January. From that day on the download took only games already known, so any game first
seen in that list could never arrive, and the last count would wait for it for good. Waiting until 13:00 avoids this. The second part is for a PC
that is off then.

The wait never adds a list: two are still 12 hours apart or more. The download keeps all its limits: once a day, 3 seconds or more between requests,
never during a game, stop on a refusal or a second "too many requests", nothing from 10 January on. The list is made by the unchanged rule in
`samespot.py`, once, and never grows. If it is damaged, no game is taken from it.

**Checked:** the new tests failed before the change and pass now. All lab and main tests pass in Docker. On a copy of the real record with a made-up
refresh on 6 January: a listed game that ended in time is allowed; one that ended at 13:00 and one first seen after the list was fixed are not.

**Limits:**
- If the PC is off or in a game from 5 January 13:00 UTC to midnight, the list is made later and only the second part helps.
- A listed game without a known end that was not seen before 6 January stays "still to download", and the last count then waits. None of the 1,558
  games known today lacks an end time.
- Games known before 6 January are still tried again, as before, also when they ended after 13:00 UTC on the 5th.
- The scheduled jobs use the code inside the images `tft-coach` and `tft-lab`, so both must be built again.
