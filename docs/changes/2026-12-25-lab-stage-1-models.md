# Lab: the two Stage 1 models, judged once on later games

**What:** `stage1.py` learns two models from older open games and judges them on the newest quarter of the open games.
- The fight explainer gives the chance to win from both boards. It has two versions: `results` learns from who won, `taught`
  also from MetaTFT's own win chance.
- The place model gives the expected place from round, health, level, gold, board score and streak.
- `costs.py` now knows other forms of a unit and things nobody buys. A unit without a price stops the run.
- `strength.py`: a fight from an older patch teaches costs, stars, items and traits, but no unit by name.

**Why:** Stage 1 of the plan. The pass marks were in the code before the run. Each run writes a line before it starts.

**Checked:**
- 25 tests on made-up games, and 22 planted faults, all caught. A second checker found 12 problems in the first version,
  all fixed. On that checker's made-up games with nothing to find, the place model said ok 0 times in 40 (before: 20 in 20 on one kind).
- One run on real open games, 25 December: learned from 810 games (15,983 fights), judged on 275 later ones (5,494 fights).
  The locked 20% was not opened.
- Fight explainer `results`: **ok**. AUC 0.765 against 0.666 for board cost, gain 0.100 (0.085 to 0.115 over games, 0.080 to
  0.119 over players). A stated 70% happened 72.9% of the time (1,352 fights). Learned from shuffled results: 0.504.
- Fight explainer `taught`: **off**. AUC 0.770, but a stated 70% happened 76.3% of the time, and the limit is 75%.
- Place model: **ok** with either board score. Error 1.97 places against 2.02 with round, health and level only. Squared error
  lower by 0.185 (0.084 to 0.285 over games, 0.083 to 0.303 over players).

**Limits:**
- **Recorded opponent boards miss units**, found while this run was going. Opponents were short in 55% of the later fights
  where the units could be counted. Looked at apart, after the pass marks were read:
  on complete boards a stated 70% of `results` happened 78.3% of the time (538 fights), on short ones 69.8% (648). So the pass is an
  average of two kinds of fights, and on complete boards the model is too careful.
- The model learned too little from units, because many were missing. Learned from the 5,905 complete older fights only, it reaches AUC
  0.848 on later complete fights, against 0.790 from as many random ones. That was tried on games already looked at, so it is
  a reason for a second version, not a result.
- Do not show the chance as exact until then.
- The place model knows almost nothing before stage 4: errors of 2.25 and 2.22 places in stages 2 and 3, no better than
  health and level. In stage 4 it is 1.95 against 2.06.
- All later games are challenger games, none of Marwen's. The players choose what they record: places are reweighted for that.
- The settings of the fight model came from an earlier trial on part of these recordings, so the later games are not
  perfectly new to it.
