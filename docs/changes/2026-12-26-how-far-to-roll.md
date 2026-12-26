# How far do challengers roll: the test page and its code

**What:** a test page (`docs/tests/how-far-to-roll.md`) and `lab/tftlab/rolls.py`: once a challenger rolls in a round, does a small model say the number of paid rolls better
than the middle number for the same level and gold? Rolls are judged; gold left is shown. Rounds under 300 rolling games get no answer.

**Why:** step A2 of the roadmap. After the choice (level, roll, both, save), the next question is how far to go.

**Checked:** 12 new tests on made-up games: nothing of the round reaches the inputs, no player is predicted from their own games, each part of the pass mark can fail alone,
the freeze and the run refuse changed code, page or spots, and a second run. Rolls and gold were read again in the original recordings: all the same.

**Limits:** not frozen and not run yet; no score was computed on real games. Older games only, so a pass would be a trial. It says what is usual, not what is better.
