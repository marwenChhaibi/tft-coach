# Lab: the daily download starts after a list cut at 200 games

**What:** `lab/tftlab/daily.py` waits for the day's list of games before it asks for recordings. A list that stopped at its own limit of 200 new
games now counts as that list. Before, only a list that ended "complete" did.

**Why:** on 26 December the list came at 00:46 UTC, stopped at 200, and the daily download kept waiting. It would have waited for a complete list
or for 18:00 UTC, every day this happens. The games already listed have their addresses, so nothing is missing to download them.

What the list left out comes with the next one, and the daily download takes it the next day. All its limits stay: once a day, 3 seconds or more
between requests, never during a game, stop on a refusal or a second "too many requests". A list that broke off (offline, rate limit, failed player
pages, no or an empty ladder) is still waited for until 18:00 UTC, and so are the addresses.

**Checked:** the new test failed before the change and passes now; a second one holds the lists that broke off. All lab tests pass in Docker. On the
real record, read only: the download may start, with 199 recordings to ask for.

**Limits:**
- The lasting record holds one list so far, so how often a list stops at 200 is not known yet.
- That list looked at 279 of 300 players. Games of the last 21 were not listed and come with the next list that gets that far.
- About 290 listed games ended per day on 23 to 25 December. Two lists a day (400) keep up with that, one list a day (200) does not.
- The scheduled job uses the code inside the `tft-lab` image, so the image must be built again.
