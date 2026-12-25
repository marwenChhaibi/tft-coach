# Address lookup: a run of only timeouts can now count as a failed day

**What:** when a run of `jobs.challenger_boards` ends with failed games and no answer at all, it makes one last request, for the game file of
a game whose boards are already here, from the same source as the failed files.
- If that gets any answer, the run was online, and its failures count toward the 3 days after which a game is permanently missing.
- If it gets none, the run was offline and nothing counts, as before.
- The request keeps the same pause and stops: none is sent after a refusal, a rate limit or while the other download runs, and a rate limit
  on it holds back the next runs as usual. What comes back is not saved or counted. The lasting record gets a `control` line.

**Why:** `fights fetch` got this request earlier today. This job had the same gap: a game that always times out made every run look
offline when the ladder page was silent too, so it never became permanently missing.

**Checked:** in Docker, with made-up answers: 99 API tests pass (1 skipped). Four of the nine new tests failed before the change; the others
hold cases where no request may be sent. Eight copies of the job with one fault each were all caught.

**Limits:**
- Not yet seen on the real site.
- If no game with boards has a known address, there is nothing to ask for, and the run counts as offline.
