# How far to roll: outcome

**What:** the frozen test of `docs/tests/how-far-to-roll.md` ran once. Six rounds, four rounds were judged: four trial passes, no fail, two "no answer".

| Round | Answer | Games | Average miss in rolls: model, table | Miss smaller by (95% range) | Without the five busiest | More rolls than our gold pays |
|---|---|---|---|---|---|---|
| 3-2 | no answer | 189 | not computed | | | |
| 3-5 | no answer | 206 | not computed | | | |
| 4-1 | trial pass | 472 | 4.32, 4.82 | 10.3% (5.8% to 14.7%) | 7.2% | 1 |
| 4-2 | trial pass | 755 | 4.16, 4.71 | 11.8% (8.1% to 15.3%) | 11.6% | 29 |
| 4-5 | trial pass | 559 | 2.79, 3.13 | 10.9% (5.6% to 15.7%) | 8.8% | 87 |
| 5-1 | trial pass | 571 | 3.98, 4.31 | 7.7% (4.6% to 10.4%) | 3.0% | 34 |

**Why:** a test counts only if its outcome is written down, pass or fail.

**Checked:** page, code and spots were the frozen ones. All six rounds ran in one command, with no second run.

**Limits:** the gain is small: a third to a little over half a roll. 5-1 is the weakest, with 3.0% left without the five busiest players. The counter cannot tell a roll paid with gold from one given free by an augment or trait; the last column counts the games that rolled more than our gold at the start pays for. The rounds come from the same games and 48 players, so they are not independent, and with four tries one is more likely to pass by luck. These games were used before, so the passes must still hold on newer games. It says what players usually do once they roll, not what is better.
