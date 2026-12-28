# Lab: a fixed list of comp leads, judged once on unseen games

**What:** `lab/tftlab/leads.py`. `scan` tries every unit and pair at a round on the open games. `LEADS` is a short list taken from that. `count` says how
many unseen games are stored, and `judge` is the one try on them. `comp.smooth` can now also take out other columns, here the strength of the board.

**Why:** a scan of 300 pairs always finds something that looks good. Only games nobody had seen can tell luck from a real lead, so the list and the pass
rule are written down before those games exist.

**Rule:** all leads together, once, at one thousand unseen games of 19.2b from 26 December on, or on 5 January 13:00 UTC with what there is. At most a 10%
chance that even one of the list holds by luck.

**On the games the list came from (this proves nothing):** gap in places, minus is better.

| Round | Held | Games, players | Average place | Gap in the same spot | Also at equal board strength |
|---|---|---|---|---|---|
| 4-2 | Jax + Seraphine | 83, 31 | 3.36 | -1.21 ± 0.36 | -0.91 ± 0.35 |
| 5-1 | Jax + Seraphine | 75, 31 | 3.12 | -1.00 ± 0.29 | -0.16 ± 0.31 |
| 4-2 | Twisted Fate | 99, 35 | 3.23 | -0.73 ± 0.25 | -0.68 ± 0.25 |
| 5-1 | Twisted Fate | 113, 35 | 2.95 | -0.47 ± 0.21 | -0.48 ± 0.20 |
| 4-2 | Ezreal + Kayn | 68, 27 | 4.29 | +0.79 ± 0.35 | +0.54 ± 0.33 |
| 5-1 | Ezreal + Kayn | 53, 25 | 4.43 | +0.82 ± 0.31 | +0.54 ± 0.30 |
| 5-1 | Kayn + Yone | 80, 32 | 4.20 | +0.65 ± 0.25 | +0.46 ± 0.24 |

At 3-2 the best units found on half of the players were almost worth nothing on the other half (-0.57, then -0.06), so no 3-2 lead is on the list.

**Limits:** "holds" will mean that players who hold these units finish so, not that holding them is the reason. The players partly stay the same. A lead
that does not hold may simply have had too few games.

**Checked:** 11 tests in Docker on made-up games: true effect, no effect, turned lead, one try only, a crash uses the try. No unseen game was opened.

## Note of 28 December 2026: each lobby counts once

Written before the leads were judged. The list, the counts, the dates and the 10% are unchanged. The code follows
in a later change; `judge` must not run before it.

**The error:** the largest of three: each player counted once, each game counted once, each lobby counted once. Everything else is unchanged.

**Same lobby:** two recordings are the same lobby when they ended at most 25 minutes apart and share at least six player names, the recording player's
included, **or** when both hold the same fight (same round, same two boards) and ended at most an hour apart. This holds for every recording, with or
without names. If A and B are the same lobby, and B and C are, all three are. Names are read from the raw recording, only to compare them, and are never
printed or stored.

**Why:** the code counts by player and by game, never by lobby. Two recordings of one lobby then count as separate, so the error can come out too small.

## Note of 28 December 2026: unit names

Written before the leads were judged. The list, the code and the dates are unchanged.

A few recordings use the spelling of the set before for a unit, or name a changed form of it. The code reads names as they are written. On the open games
of this patch, reading every name correctly moves no seat in any of the seven leads. The unseen games may differ, so at the judging:

- The code as it is gives the verdict, and it is written down first.
- The same code then runs once more on the same games with the names read correctly. The number of seats that change is printed beside the verdict.
- If a lead holds in one reading and not in the other, "this hangs on unit names" is written beside it, and it is not told as confirmed. The second
  reading can never turn a lead that does not hold into one that does.
- If the second reading meets a name it does not know, no lead is told as confirmed until that name is settled, without looking at places.
- If 2 in 100 seats or more change, the lead session is told, even when no verdict changes.
