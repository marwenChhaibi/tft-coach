# The combined fight model is frozen, with its pass marks

**What:** `lab/tftlab/fightmix.py` says who wins a fight between two boards. It puts together a fight simulator that plays
each fight 400 times (200 as recorded, 200 with the rival's board mirrored) and version 2 of the fight explainer, with one
set of weights for early, middle and late. `lab/tftlab/mixjudge.py` judges it once, on the same new fights and in the same
single opening as version 2. The weights, settings and marks of every simulator file are in one file outside this repo;
its sha256 is in `mixjudge.py`, and a changed file stops the judging before anything is opened.

**Why:** On older games the mix did better than version 2 and about as well as MetaTFT. Those games had been seen before, so
that proves nothing yet. The rule for passing has to stand before the first new game is read:

1. against MetaTFT: Brier score not higher, and the upper end of the 95% range of the difference at most +0.005;
2. against version 2: the whole 95% range of the difference below zero.

Both must hold. Early, middle and late are shown, not judged. Late leaned towards MetaTFT on the older games, so the text
says it plainly if late is worse. A fight the simulator cannot play stays in, with version 2's chance alone.

**Checked:** The committed judging code, run on the 2,562 later fights of the older games, gives the numbers of 25 December
again: mix 0.1267, minus MetaTFT -0.0042 (-0.0109 to +0.0023). The program that will prepare the new fights rebuilt all
8,816 older ones byte for byte. 12 new tests for the judging and 11 for the model, on made-up games: one opening for both,
nothing opened when a file or an answer is wrong, a crash of the mix leaves version 2's result whole.

**Limits:** Not proven until the judging. It needs 6000 new fights and a separate written yes. Version 2 alone scores
0.1555 on those older fights as the judging takes it, and 0.1547 in the table of 25 December, which rescaled it first.
`stage1b judge` run on its own would use up the only opening: run `mixjudge judge`.
