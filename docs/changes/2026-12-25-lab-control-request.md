# Lab: a run of only timeouts can now count as a failed day

**What:** when a run of `fights fetch` ends with failures and no answer at all, it makes one last request, for a recording that is already
here, from the same source.
- If that gets any answer, the run was online, and its failures count toward the 3 days after which a game is permanently missing.
- If it gets none, the run was offline and nothing counts, as before.
- The request keeps the 3-second pause and the same stops: a refusal or a second "too many requests" ends the download, and a game that
  starts means no request. What comes back is not saved or counted. The lasting record gets a `control` line.

**Why:** when the only games left were ones that always time out, every run looked offline. Such a game never became permanently missing, so the
last count of the rule tests could wait for ever. The rule text did not change.

**Checked:** in Docker, with made-up answers; the tests failed before the change. They cover an answer, silence, an error page, a
refusal, a rate limit, a stop for a game, five failures in a row, and three such days making the game permanently missing.

**Limits:**
- Not yet seen on the real site.
- If no recording with a known address is here, there is nothing to ask for, and the run counts as offline.
- The job that looks up addresses (`jobs.challenger_boards`) has no such request.
