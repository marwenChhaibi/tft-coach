# Step 2 prints every reason for "can't say yet"

**What:** when a rule's second test ends in "can't say yet", the same-spot tester now prints every reason that applies, in a fixed order: too few games on one side, a range includes zero, check 4 (earlier health), check 5 (same boards), later half. "Later half" is left out when both ranges are wholly above zero. The first test still prints its first reason only, as it did when it was run, and a rule that is not opened still prints only why it was not opened.

**Why:** the page with the rules did not say what to print when several reasons apply, and the program stopped at the first one. This was settled in writing before any new game was opened. It changes words only, never a verdict.

**Checked:** a test runs the old decision and the new one over every mix of too few games, ranges below, touching, across and above zero, each check passing or failing, and a later half that holds, does not hold or has no group left: the verdict and the note are the same every time. The other two points settled the same day were already in the code: a refresh that read every player counts even when it downloaded its full 200 games (tested before), and lobbies are numbered over all clean games before the period filter (now tested in the count and in the opening). Made-up games only. No real game was opened and no rule was run again; the saved results of the first test are untouched.

**Limits:** the reasons say why there is no answer. They do not say which one matters most.
