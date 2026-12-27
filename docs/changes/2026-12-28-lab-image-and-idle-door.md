# The lab image follows the lab's commits, and heavy runs have one door

**What**
- Added `scripts/lab.vbs`, started hidden by `refresh.vbs` every 5 minutes, never with a game open, never waited for:
  - The `tft-lab` image carries the commit it was built from as a label. When `lab/` or `tftcoach/` has a newer commit, the
    image is built again from that commit. Uncommitted work never gets in. A failed build waits 20 minutes.
    It is not built while a lab container runs.
  - When a job in `data/lab/idle/jobs` is not done, it starts `idle.ps1`, which decides when the job may run.
- `idle.ps1`: at most 11 processors while the PC is free and 6 in `while-working` mode (it took all but 2 before, 18 on a
  PC with 20). When the mode changes during a job, the job is stopped and goes on with fewer.
- `setup.ps1` builds the lab image too, `uninstall.ps1` removes it.

**Why**
The image was only built by hand, so the daily jobs could run older lab code than the repository had. `idle.ps1` was only
started by hand too, so a waiting job could wait for ever.

**Good to know**
- The closed `madeup_rivals` job was not in the queue any more: the three jobs there are other ones, all done.
- `while-working` mode stays off. The file `data/lab/idle/while-working.txt` turns it on.
- An image built by hand has no label, so the chain builds it once more. That takes seconds.

**Checked**
- `idle.ps1 -Check`; one small job in a throwaway folder: started with 6 processors, ended with exit code 0.
- `lab.vbs` on this PC: built the image from the last lab commit in 3 seconds; the second run built nothing. The image has
  44 modules, the same bytes as the repository.
