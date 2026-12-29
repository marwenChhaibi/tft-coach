# Two separate goes and much lower limits for MetaTFT

**Why.** On 29 December at 00:13 UTC MetaTFT answered "too many requests" for the second time in ten hours. The hour before
held 345 requests, the 24 hours before 6,171. The site named a waiting time of 3,600 seconds, so until 01:13 UTC. Everything
stopped by itself and stays stopped until a new go. One go also opened the door for both downloads, the daily Challenger
games and the rank comparison, so the first could not be started again without the second.

**What.**

- `tftcoach/gate.py`: two goes, `data/lab/challenger-go.json` (list, recordings, statistics) and `data/lab/ranks-go.json`
  (only the rank download). Each names what it is for. The old single go counts for neither. A "too many requests", 401, 403
  or 451 closes both, and each needs a newer go of its own.
- For all jobs together, counted by the pace file and by the request logs, whichever is higher: at most 2000 requests in any
  24 hours (new), 250 in any hour (was 500), 4 seconds between two (was 2 at best). These are ceilings, not targets.
- The waiting time the site names is now written in the request log, and `tftlab.daily status` shows it with both goes and
  how full the last hour and the last 24 hours are.
- Challenger first: the ranks get only what is left once today's statistics, the next list, its recordings and its
  statistics have their place (`ranks.room`, 900 requests kept for a Challenger day). This holds back more than most days
  need; the ranks lose some hundreds of requests a day by it.
- The list starts only when all of its 303 requests have room, the recordings when 50 have.
- A Challenger download cut short by a game, a stop or a full day goes on later the same day. Before, the rest waited for
  the next list. At 250 requests an hour it takes hours, so `scripts/daily.vbs` watches it for twelve hours instead of two.
- `scripts/refresh.vbs` starts the rank download only where its own go exists.

**Go commands.** `tftlab.daily go --for challenger --who NAME --terms TEXT`, or `--for ranks`. Without `--for` nothing is written.

**Checked.** Tests first, red, then green; no request was sent to MetaTFT for this change.

**Also.** The names test found that a number in two test pages is now part of a new player's name. The two places say the same
in another form (`docs/tests/choice-at-five-rounds.md`: 91 yes and 168 no; `docs/tests/who-holds-the-item.md`: a thousands
comma left out). No figure or rule changed.
