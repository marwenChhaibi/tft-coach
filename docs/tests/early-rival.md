# Test page: does an early rival hurt a Jax start?

**CLOSED FOR THIS PATCH on 27 December 2026, by NOUR. Never frozen, never run, no new game opened.** Reason: it needs 2,500 games by 5 January, and the cautious count is 2,110. The number is not lowered. Its check on made-up games never ran either, so we don't know whether the test would have worked. The seven comp leads stay exactly as frozen. The rest of this page is the draft as it stood, by KARIM.

**Question:** among Jax starts at 3-2, do players who met a rival early finish worse than players who met none?

**A pass means only this:** "players who met a rival early finished worse". It never means "leave the comp". Nobody who left is compared with anybody who stayed.

## Known before the test

- In the older games this gap was about 1.45 places. **It was the largest of about 100 comparisons**, so the real one is probably smaller.
- **The list of seven comp leads uses the same new games**, and Jax is on it. So this page must be frozen before that list is opened, which can happen from 30 December. If it is not frozen by then, the question is closed for this patch.
- The question was first written for the next patch. NOUR allowed it for 19.2b on 27 December.

## Words

| Word | Meaning |
|---|---|
| Jax start | At 3-2, on board or bench: Jax and Seraphine together, or 3 copies of either |
| Rival seen | An opponent's recorded board showed Jax or Seraphine at 2-1, 2-2, 2-3, 2-5, 2-6 or 3-1 |
| No rival seen | None of those boards did |
| Left out | Jax starts with fewer than 5 of the 6 boards recorded, with or without a rival. They are counted and shown |

**"No rival seen" is not "no rival".** We see one opponent a round. A sixth board can be missing too, so a few starts counted as "none" did meet one. Both make the gap look smaller.

## How it is measured

- Games: challengers, patch 19.2b, new to every test, ended by 5 January 2027 13:00 UTC.
- Compared at similar health, gold, level and experience at 3-1, and for similar players. All games teach what those are worth. The gap itself is only between Jax starts with and without a rival.
- The error counts games of one player, or of one lobby, as going together, whichever is larger. The code is `lab/tftlab/rivals.py`.

## Pass mark

The gap is above 0, worse with a rival, with 5% on one side. The direction was written before the new games.

- **One look**, from 7 January 2027 08:00 UTC, so that the last games have been downloaded. It needs NOUR's separate written OK.
- **Under 2,500 games it is not run.** The cautious count is 2,110, so this may well happen. The number is not lowered.
- Fewer than 25 starts on either side: "can't say".
- No second try, even after a crash.

## Check on made-up games, before freezing

Same players, each as often as before, with real situations and made-up places. 2000 sets for each case.

**Go on only if** a gap of 0.8 is found in at least 80% of sets at 2,500 games, and a gap of 0 passes in at most 5%. Otherwise the question is closed for this patch.

Two sizes of error are tried: the careful one used for comps, and the same without its extra 1.2. The smaller one is used only if a gap of 0 passes in at most 5% in both zero cases, also when the gap differs from player to player.

**Result: never run.** Taken off the list before its turn.

## What it can't say

- Whether to leave, stay or choose another comp.
- Why the place was worse. Something we don't see, such as an augment, or the lobby itself, may be behind both.
- Anything about positioning or special rounds: they are not looked at here.
- Anything about other comps, other patches or lower ranks.
- **A miss does not mean rivals don't matter.** A gap under about 0.8 can easily be missed.
