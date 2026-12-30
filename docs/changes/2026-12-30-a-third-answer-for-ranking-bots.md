# A third answer when ranking two bots

**What:** the print that says whether a fight model may rank two bots now has three answers. "no ranking": the middle value of the trait
error makes more than 1 point of win chance in a stage. "order hangs on the trait error of the fight model": no middle value does, but the
worse end of a stage's 95% range does. "ranking allowed": neither. Each line also shows the points at that worse end.

**Why:** the error per trait step is only known within a range. A result that turns around inside that range may be shown with the sentence,
but can't alone choose a bot.

**Same as before:** `ranking_lines` keeps its name, its inputs and its answer in the last line. `limit` is unchanged.

**Checked:** three more tests, red first. The two earlier results still read "no ranking".

**Not in it:** positions, fight augments, encounters. Simulator, not proven.
