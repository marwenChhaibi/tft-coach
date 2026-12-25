# Lab: rule tests across games

**What:** `lab/tftlab/samespot.py` tests a rule by comparing the same spot in different games, one player per game. Five rules are written
in, word for word from the plan of the tests. What it does:
- `count` says how many games each side of a rule has. It never shows a place.
- `run` runs a rule once per step and saves the result. Step 1 uses the older open games, step 2 the locked games from 26 December on.
- Two ranges are measured, one over lobbies and one over players. Both must agree before a rule passes.
- The result also shows the earlier and the later half of the games.
- A rule gives no verdict when more than 2% of the known games could not be downloaded, or with fewer than 30 games on a side.
- After a crash the rule stays blocked. One rerun is possible, on the same saved games, with a written OK in the exact words asked for.

`fights.py` drops the win chances and traits that MetaTFT leaves standing from an earlier fight, 5,766 in the 1,308 challenger games and about 500 in the
119 own ones. No rule or number used them yet; the model of board strength would have. `fights clean` does it for the rows already stored.

`fights fetch` now writes down how each run ended and which games failed. A game counts as missing for good when the site says it is gone, or
after failures on three different days. The opening log counts only the games a run used.

**Why:** our recordings hold one player per game, so two players of one lobby can almost never be compared. A rule must also be tried only
once on unseen games, otherwise a lucky result looks like a real one.

**Checked:** on made-up games only, in Docker. A separate program, written by another worker from the text alone, gave the same answers. **No rule has been
run on real games.**

**Limits:**
- With 200 made-up games and a real gain of one place, the rule was confirmed in 174 of 200 runs. The others said "can't say yet".
- An effect that exists only in the earlier half was still confirmed in 86 of 200 runs. A note says so in 82 of them. Recheck a rule in the
  next patch.
- With few players, the range over lobbies alone was right in 73% of the runs. The range over players was right in 92.5%, not the 95% aimed at.
- Whether a crashed run showed a place to someone, and whether a change in the code is only the crash fix, needs a person's judgement. The
  tool shows which files changed.
- A game that is the only one left and only times out is never counted as missing. It holds the last count back.
