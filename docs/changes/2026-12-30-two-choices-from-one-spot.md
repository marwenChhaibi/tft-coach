# Two choices from one spot, played against each other

**What.** Adds `lab/tftlab/arms.py` with `lab/tests/test_arms.py`. It plays the seventeen known-answer questions for the simulator:
from one spot, side X does one thing and side Y another. What comes after that depends on the question:

- **Played on by the bot, same luck on both sides:** 1, 2, 4, 7, 8, 9, 11, 12, 13, 15 and 17, until the number asked for is known.
- **Played on by the bot, but side Y has other luck:** 3. That is the question itself: the same plan twice, with different luck.
- **Not played on:** 5 and 14 stop at the income, 6, 10 and 16 at the cards shown. Both sides have the same luck there too.

- `QUESTIONS` holds the seventeen questions: which spots fit, what each side is made to do, what is measured.
- `fits` and `pick` find the spots in a recorded game; one spot a game, drawn by lot.
- `play` plays one side, `measure` gives its number, `spread` gives the average of Y minus X with its range, whole players redrawn.
- `Once` asks a fight model that always repeats itself only once for the same fight.
- A game stops once its number is known. A test checks that this changes no number.

**Why.** Before the simulator is asked which choice is better, it has to give the right answer to questions whose answer is known.

**What did not change.** The bot, the simulated game and the shared-luck code were not edited. The forced part lives in a class of its
own, so a game without it plays as before.

**Where the three purses come from.** The 34, 19 and 29 gold of questions 2, 8 and 13 are copied from the questions page, which was
written and frozen before this code. They are not chosen here. That page gives no source for them. The 34 and 19 match averages on
our own pages; for the 29 no source has been found so far.

**Limits.** Simulator, not proven. Fight augments, positions and encounters are not in it. The shared round (x-4) is in no recording and
not in the simulator, so "the next five rounds" are the next five that are played. Units to unlock and whole lobbies are refused by the
shared-luck code.

**Checked.** 24 tests on made-up games. State on 30 December 2026, 17:30: with this code, only questions 3 and 12 have been played from
recorded games, to choose how often each question is repeated. That was done with the quick fight model and is still running with the
slower one. For the other fifteen, only the spots and the gold at their start were looked at. They are to be played later, once.
