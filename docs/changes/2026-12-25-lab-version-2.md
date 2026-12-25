# Lab: version 2 of the fight explainer, and how it will be judged

**What:** `lab/tftlab/stage1b.py`. Version 2 learns only from fights where both recorded boards are whole
(`fights.boards`). For any other fight it answers "not known". The file also holds the single judging: the pass marks, the
number of fights to wait for, and the comparison with version 1, an outside fight simulator and MetaTFT. All of it is
committed before any new game is scored.

**Why:** Stage 1 learned from boards that miss about one opponent unit in five. On whole boards it is too careful.

**The pass marks**, all on whole boards, in games that ended from 26 December 2026 00:00 UTC in the running patch:

- its AUC beats board cost by 0.05 or more, with the range above zero over games and over players;
- when it says about 70% (65% to 75%), that side wins 65% to 75% of the time, over at least 200 fights;
- it beats version 1 on the same fights, by AUC and by Brier score, every range above zero over games and over players.
  Version 1 counts twice: as judged on 25 December, and the same recipe learned from the games version 2 learned from;
- learned from shuffled results, its mean AUC is 0.48 to 0.52.

The Brier comparison of version 2, version 2 with the simulator, and MetaTFT runs in the same judging. It does not decide
whether version 2 passes. The two mixing weights are learned on the older open games only.

**The wait: 6000 whole-board fights.** Measured by drawing whole games again from the open ones, 3000 times:

| Fights | Said about 70% | The 70% mark passes when the truth is 72% | 73% | 78% | Brier gap to MetaTFT it shows 4 times in 5 |
|---:|---:|---:|---:|---:|---:|
| 1500 | 257 | 85% | 77% | 15% | 0.015 |
| 3000 | 513 | 93% | 84% | 6% | 0.011 |
| 6000 | 1026 | 99% | 93% | 2% | 0.008 |

On open games a stated 70% held 73%. So 3000 fights would fail such a model one time in six by bad luck alone; 6000 one
time in fourteen. More would cost days: at 1600 to 2200 whole-board fights a day, 6000 take three to four days, and the
patch ends around 5 January. If the patch ends first, there is no judging. The number is not lowered.

**The one setting:** how freely the model learns, 0.2 (version 1: 0.05). Five values were tried on the open games, each fight
scored by a model that had not seen its lobby. At 0.2 the stated chances fit best. There it reached AUC 0.862 and Brier
0.151 on 8816 fights; the version 1 recipe reached 0.803 and 0.183, board cost 0.742, MetaTFT's own number Brier 0.134. These
are trial numbers on games already looked at, not the result.

**Checked:** 18 tests on made-up games. They cover: whole boards only, no result visible before the judging, one judging ever,
nothing opened when a file is missing or changed, and no pass where boards say nothing. Of 32 faults planted in the
code, the tests caught all 32 (six only after tests were added). A rehearsal on a copy of the real open games worked; it found
no new fights yet.

**Limits:** it knows nothing about positions or augments. A fight with a unit nobody has a price for is left out. The games
to be judged are inside the lock, so the judging needs the lead's written yes, opens only the listed games and logs it. The
wait may not be reached if few new recordings come in.

**Frozen on 25 December 2026:** `data/lab/stage1b/frozen.json`, learned from 8816 whole-board fights in 1099 open games. Its sha256
stands in `stage1b.py`; the judging takes no other file.
