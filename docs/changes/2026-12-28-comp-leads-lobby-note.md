# Comp leads: each lobby counts once (rule written, code later)

**What:** a dated note on the page of the comp leads (`2026-12-25-lab-comp-leads.md`). The error becomes the largest of three: by player, by game and by
lobby. The note also says when two recordings are the same lobby. No code changed.

**Why:** among 1,137 open games, 137 pairs of recordings come from one lobby. The leads code counts them as separate, so its error can come out too
small. The rule is written down now, before the leads are judged, so that the result cannot steer it.

**Still to do:** the code. `leads judge` must not run before it.
