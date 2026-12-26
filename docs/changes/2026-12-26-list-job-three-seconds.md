# The challenger list job asks every 3 seconds

**What:** Every request the list job makes to MetaTFT now starts at least 3 seconds after the one before it, as in the
daily download. It was 2 seconds. This also holds after a failed page, before the first request, and when the site
answers "too many requests" and asks for a shorter wait. The boards job uses the same number, from its next image on.
`scripts/refresh.vbs` now checks whether a list job is still running, and leaves its other MetaTFT steps for later if so.

**Why:** One spacing for all big downloads. A full run now takes about 28 minutes instead of 19. The scheduled task ends its
script after 15 minutes, but the list job goes on by itself, so a later tick could have started another MetaTFT step
beside it.

**Checked:** Five new tests failed on the old code and pass now: they use a made-up time and the real request function. All
220 main tests pass.

**Limits:** The 15-minute limit and the two-hour running mark are unchanged. Requests to Riot are unchanged. The small
statistics jobs keep their own spacing.
