# The speed at MetaTFT is a setting with four steps

**What.** `tftcoach/gate.py` now has the steps 1, 2, 3 and 4 requests a minute, all jobs together. It starts at 1, as before.
The present step is in `data/requests/speed.json`, with everything that changed it and who decided; without the file it is 1.

- **Up** only by command: `python -m tftlab.daily speed --step 2 --who ... --why ...`. One step at a time, and only when the
  present step has had a finished run (Challenger recordings or ranks) with at least 300 answered requests, and no job has been
  refused since the step began. Runs before 29 December, 12:00 UTC, were faster and prove nothing.
- **Down** by itself after "too many requests" (429), to the step below the one the request was sent at. That step is blocked.
  The door closes as before and needs a new go. At step 1 everything stops: a new go alone is not enough, somebody must
  also decide with `speed --step 1 --who ... --why ...`. The same command goes down by hand at any time.
- **401, 403 and 451** close the door and leave the step alone.
- **Ceilings** follow the step: 60, 120, 180 or 240 in any hour. In any 24 hours 2000 stays at step 1 (one a minute can't send
  more than 1440 anyway, but the faster requests of the day before count too); from step 2 on it is 2880, 4320 or 5760.
- The third 429 still ends the rank download for good, and the slower day after a 429 stays.
- A damaged speed file means step 1 with every other step blocked; one that can't be read shuts the door.

**Why.** If one request a minute works, we want to try a little faster, and step back when the site says no. A blocked step
stays blocked until the end of the downloads on 10 January, which is longer than the patch: there is no rule that opens it again.

**Checked.** Tests for each rule, written first (`tests/test_speed.py`, `lab/tests/test_speed.py`). No request was sent to
MetaTFT for this, so what the site says to 2, 3 or 4 a minute is not known.
