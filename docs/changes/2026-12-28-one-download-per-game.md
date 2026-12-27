# One download per game, one brake for every job that asks MetaTFT

**Why.** The real load on MetaTFT was about three times what we said. Three jobs each downloaded the same game files:
the list job, the boards job and the lab. Only the lab's daily download respected the go, the stop after a refusal and
the end on 10 January.

**What changed**
- Only the lab's daily download fetches game files. The list job (`tftcoach/challengers.py`) writes down which games
  there are; `backend/jobs/challenger_boards.py` reads the lab's files, and now runs without network.
- `tftcoach/gate.py` is the one door to MetaTFT for all five jobs (list, lab, statistics by rank, comp statistics, and
  the manual list command). No valid go, a refusal (401, 403, 451) in any job, or 10 January: nobody asks any more.
- Every request is written to `data/requests/YYYY-MM-DD.jsonl` (time, job, kind, game, answer; no player names).
- A ladder that fails or says "too many requests" is left alone for at least an hour. Before, it was asked again every
  5 minutes. The comp statistics stop at the first refusal or "too many requests" instead of trying the next comp.
- A Riot key that Riot refused is tried once a day, by all jobs together (`data/riot-key.json` holds a fingerprint, not
  the key). A new key is tried at once.
- The collector's comps step failed on a comp the site lists twice (62,898 and 1,871 boards). The larger one is kept.
- A lab test checks that no lab module reads the content of `data/challengers/games.json` or `boards.json`.

**Checked.** On a copy of the real data, 300 games: boards and summaries from the lab's files are equal to those of the
old second download. 50 games taken out came back identical.

**Consequences**
- The meta page gets a new game after the lab's daily download, so up to a day later than before.
- From 1 January all MetaTFT jobs wait for a new go, and all end on 10 January. The app then shows its last copies.
- `fights fetch` started by hand still asks MetaTFT without the gate: `fights.py` is frozen until the last count.

**Not proven yet.** The load of a full day. The log starts with this change; expected is about 1,200 requests.
