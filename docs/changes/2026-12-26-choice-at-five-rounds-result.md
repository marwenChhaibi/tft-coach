# Five-round test: outcome

**What:** the frozen test of `docs/tests/choice-at-five-rounds.md` ran once. Five rounds were tried: four trial passes and one fail.

| Round | Answer | Spots | Error lower than the table (95% range) | Bands not judged (under 100 spots) |
|---|---|---|---|---|
| 3-2 | trial pass | 903 | 9.2% (5.5% to 12.6%) | 40 to 50%, 80 to 100% |
| 3-5 | trial pass | 916 | 13.0% (9.7% to 16.4%) | 90 to 100% |
| 4-1 | **fail** | 980 | 18.3% (14.1% to 22.5%) | 70 to 100% |
| 4-5 | trial pass | 933 | 20.9% (16.4% to 24.8%) | 90 to 100% |
| 5-1 | trial pass | 946 | 11.2% (7.5% to 14.7%) | 80 to 100% |

4-1 failed on its chances only: when it said 54.1% on average, the choice happened 40.9% of the time, 13.2 points off where 10 is the most allowed. The table stays for 4-1, with no tuning and no second try on these games.

**Why:** a test counts only if its outcome is written down, pass or fail.

**Checked:** page, code and spots were the frozen ones. Every round had enough spots, so none is "can't say yet". All bands not named above were judged.

**Limits:** the five rounds come from the same games and 48 players, so they are not five independent proofs. At 3-2 the top guess is hardly better than the table's (64.6% against 64.3%), and the full model is not clearly better than one with only level, experience and gold. Rounds with unsure experience buys are not covered (84, 71, 8, 43 and 3 of 993). These games were used before, so the passes must still hold on newer games. It says what players usually do, not what is better.
