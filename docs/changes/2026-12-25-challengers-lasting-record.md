# Challengers: a lasting record of every game

**What:** both challenger downloads now write to `data/challengers/record.jsonl`. Lines are only added, never removed. It keeps:
- every game found on a player's page, with its address and time;
- which games were downloaded, were of no use, or failed, and what the site answered;
- when a run started, when the site first answered, how the run ended and why it stopped early.

A game whose download fails also keeps its address now, so the next run can try it again.

**Why:** the list behind the page forgets a game after 14 days, and it never kept the ones that failed. The rule tests need to know which
games are missing. Otherwise a rule could look good only because its games are the ones we could download.

**Checked:** all tests of the main package, the API, the lab and the web app, in Docker. A run on a copy of the real data without network left the page's game list
unchanged, and was written down as offline.

**Limits:**
- The record starts today. A game that failed or left the list before today is known only if its address was kept.
- A game without an address that has left the 14-day list is not looked up again.
- If the record cannot be written, the download goes on and says so in its log. The record then has a gap.
