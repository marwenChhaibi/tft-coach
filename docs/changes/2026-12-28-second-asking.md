# Rank store: the second asking

**What:** `tftlab.ranks again` asks some players a second time for their recordings. It is built and tested, not started.

- **Who:** every player asked before who had at least 1 recording from our dates and has fewer than 5 games that count. All ranks,
  all servers used. Not those with 5, not those with none, and nobody who has a game in the Challenger store.
- **When:** it can only begin on 5 January after 13:00 UTC, after the Challenger list and games of that day, when the first asking
  is over and a pair is still under its goal. Once begun it may go on the next day. It needs its own command: nothing starts it alone.
- **Order:** one seeded draw over all ranks, written to `ranks/again.json` before the first request. It runs to its end, also when the
  goal is reached before that. After it, `run` asks nobody new.
- **Games:** no recording is fetched twice. The rank stays the one on the list. An older game of another rank stops only at the games
  before it, so newer games of that player are still fetched and judged one by one.
- **`count`** shows for each rank how many players came in by it. **`plan`** shows how many would be asked now and about how many
  requests that takes at most.

**Why:** at the rate of today the list is used up before the pairs have their players. The rule for the refill was written on the page
of the rank comparison (section 9) before any result by rank.

**Not changed:** the running download. Its plan and its counts are the same with the old and the new code.

**Checked:** 11 new tests, red first; plan and count on the real store with the old and the new code side by side.
