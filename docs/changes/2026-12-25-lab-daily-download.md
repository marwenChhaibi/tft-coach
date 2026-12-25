# Lab: one download of challenger recordings a day, with an end date

**What:** `lab/tftlab/daily.py` runs `fights fetch` once a day, hidden, started by `scripts/refresh.vbs` through `scripts/daily.vbs`.
- It takes new games from 26 December until 5 January, then only retries. It ends by itself on 10 January 2027.
- One request at a time, at least 3 seconds apart. A 403, a refusal like it, or a second 429 after one wait stops it. It then stays stopped until
  someone gives a new go.
- It needs a written go that says who read MetaTFT's terms and what they say. From 1 January that go must be new, so the terms are read again.
- It does not start during a League of Legends game, and stops within seconds when one starts.
- While it runs, the other download jobs of the refresh are skipped, so MetaTFT is asked by one job at a time.
- Recordings stay in the git-ignored `data/` folder. One marked private is not kept.

**Why:** the rule tests need new games from the days after 26 December, and a recording may be gone if we ask weeks later. The refresh itself
is cut off after 15 minutes, too short for a day's games, so this runs on its own.

**Checked:** in Docker, with made-up answers. The tests cover the end date, an end date reached during a run, the stop on 403, the single wait
on 429, once a day, and the stop for a game. Each limit was also removed once, and a test failed each time. The hidden starter was tried without a
network: one run ended normally, one stopped when a game was simulated, and no container was left. MetaTFT's terms, read on 25 December
(in force since 29 September 2026), do not mention automated reading.

**Limits:**
- Not yet run against the real site when this was written.
- No recording seen so far (122 checked) has a field that says private, so the names of that field are a guess.
- If the PC is off for a day, that day has no run. The next one asks for the games still missing.
