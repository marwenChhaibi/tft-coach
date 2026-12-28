# "Too many requests" now stops every MetaTFT job until a new go

**What.** An answer 429 shuts the door in `tftcoach/gate.py` for all jobs, like 401, 403 and 451 already did. Nobody asks
again until a newer go is written, also not after the time the site gave and not on the next day.

**Why.** Until now each job waited once and tried again, once a day. With the limit of 500 requests an hour, a second
"too many requests" would mean that this speed is still too high. We don't look for the site's limit by trying again.

**Unchanged.** After a new go the time the site gave still counts, and the gap between requests stays doubled for a day.
