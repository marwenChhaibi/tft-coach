# Rank download: floors first, five recordings, and a second asking that leaves time

**What:** the download for the rank comparison (`tftlab.ranks`) follows section 13 of its page, accepted on 29 December. It is
not started by this: it still needs its own written go.

1. All three pairs are first brought to their floor plus 3 players. Only then does it go on towards the goals.
2. Five usable recordings per player instead of seven. If one of the five later turns out to be a lobby we already have, the
   player gets the next recording, in the same run.
3. The second asking begins on 5 January after 13:00 UTC, once that day's Challenger list and recordings are in. It no longer
   waits for the end of the first asking, and it goes on over the next days until everybody on its list was asked. Nobody new is
   asked meanwhile. A page that fails three times is given up, so it does not block the rest.
4. After it, new players may be asked once each, in the same random order, until the goals, the end of the list or the end of
   9 January.
5. Between the two stands one check by counts alone. If the requests left until 9 January cannot bring every pair to its floor,
   the download ends there. It uses the rates counted by then, not the earlier guesses; a server with few players asked leans
   on the rate of its whole rank.

`count` now also gives, per rank, how many player pages do not go back to 20 December, and the longest page seen. A page shows recorded
games only, so this also counts people who began to record later. For the players asked before today this was not written down,
and `count` says so. `plan` now tells the requests to the floors and to the goals apart.

**Why:** at most 2000 requests a day are allowed now, and the Challenger download takes its part first. Towards the goals of all
pairs at once, every pair could have ended below its floor.

**How it runs:** `run` alone decides what is next, so `scripts/refresh.vbs` stays as it is. The command `ranks again` is gone. If
the second asking cannot begin on 5 January, the download ends, as the page says.

**Unchanged:** Challenger first each day, the limits of the gate, the random order, the limits per server, no rank requests from
23:00 UTC on, the end on 10 January, and a new go for everything after 31 December.

**Checked:** the tests of `ranks.py` were written first and failed. `plan` and `count` on the real store, without network: about
4,800 requests until every pair has its floor and 3 players more, about 9,600 until the goals.
