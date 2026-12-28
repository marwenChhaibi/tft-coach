# The rank games as the judging script reads them

**What.** `python -m tftlab.ranks files` writes three things under `data/ranks/`, without network: `players.json`,
`games.jsonl.gz` and `raw/<id>.json.gz`. No player name is in them. The store itself and every Challenger file stay as they are.

**Why.** The page that compares the ranks has its own judging script, with its own file format. The store kept the
recordings as served, with names, and its list had no place on the world list and none of the Challenger-store players.

**How each point is met**

- Names: hashed in the places where names stand (health lists, outcomes, scouting, opponents, benches, summoner info).
  Tags and account ids are dropped. A player who is called like a field changes nothing else.
- Player key: hash of the name without its tag, as in the Challenger store. Where two listed players share a name, the
  hash of name and tag, so that they stay two.
- `place` of a Challenger is **counted, not read**: the site's lists gave the place on the server only. The first 300 of
  the world are not on our list, so the others are numbered from 301 by points. Players left out for another reason are
  not counted, so a place can be a little too low. `server_place` keeps what the site said.
- Challenger-store players: marked `frozen`. Their hash is made again from the name in their newest recording, not copied
  from the store, so finding it there proves that both stores hash the same way. Rank and server come from that recording.

**Checked** on the 41 recordings there are: lobby, rank, encounter, positions and rounds are the same from the hashed copy
as from the served file, 41 of 41; no name and no summoner id left; all 70 Challenger-store players found; the
Challenger files, the name list and the store unchanged. The judging script reads the files and counts. Counts only.
