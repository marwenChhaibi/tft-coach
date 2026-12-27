# Idle runner: fewer processes when memory is short

**What:** a job for `scripts/idle.ps1` can now say how many GB each of its processes needs (`"gb_each": 0.6`). With little free memory it starts fewer processes.

**Why:** other work was using the memory, so three jobs got 2 GB for 6 processes. Each was killed within seconds and marked as failed.
No finished block was lost.

**Checked:** four new rules in `-Check`, written first. Jobs without `gb_each` run as before.
