# A store of its own for the rank comparison, and the lab image is built again by itself

**What:** `lab/tftlab/ranks.py` collects recordings of Challenger, Grandmaster, Master and Diamond players, for the page that compares the ranks.

- `list` reads the ladder of every server once and saves rank, points, place, server and time for each player. The order inside a rank and server is
  random, with a seed that is written down before the first request. The world's first 300 and everybody in the Challenger store are left out.
- `plan` says, without the network, how many requests are still needed.
- `run` asks until every pair of ranks has its players and then stops. Both ranks of a pair get the same number of players from the same servers, at
  least three servers, none above half of the pair. Grandmaster and Master players serve both their pairs. No page and no recording is asked for twice,
  also after a break.
- `count` shows counts only. There is no average by rank anywhere, and the games are open to nobody: `lock.games` does not know this store.

**It stands back for the Challenger download:** it does not start before the day's Challenger list and its games are complete, nor while the daily job is
at work, nor with a game open, and it checks this again before every player. On 5 January it waits for the last list and its games.

**How fast:** at most 500 requests in any hour, counted over all jobs together, and none from 23:00 UTC until the next Challenger list and its games are
in. On 28 December at 15:35 UTC the site answered "too many requests" and asked for an hour of silence. That was the 1,423rd request of that hour,
at 60 a minute; the night before, 927 in an hour had been fine. So there seems to be a limit for longer than a minute. Where it lies is not known.
The stop rule worked: that one answer closed the door for every job. The whole collection needs about 15,400 more requests, so about 31 hours of
downloading at this speed.

**It touches no other store:** only `data/ranks`, `data/raw/ranks` and `data/lab/ranks.jsonl.gz` (hashed names). Tests show that the counts of the frozen
tests are the same with and without rank games, and that the Challenger record does not change.

**The names test** now also looks for the players of the new list.

**The image:** `refresh.vbs` started `lab.vbs` without waiting and then the daily job, whose short lab container most likely made `lab.vbs` skip the
build each time (it never builds beside a lab container). So the image kept the old limit of 1,000 requests a day after the commit that removed it.
`refresh.vbs` now waits for that step. Red first: `test_playing`.

**Checked:** 32 new tests on a made-up site, the real lists, and a test download of 23 players (41 recordings) until the site stopped it.

**Limits:** counts only so far. A site page shows recordings for a part of the players only (about 1 in 5), so these are players who use the MetaTFT app
and not a sample of everybody of that rank.
