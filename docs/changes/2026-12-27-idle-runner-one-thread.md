# The idle runner: one thread for each process

**What:** `scripts/idle.ps1` now also sets `OMP_NUM_THREADS=1` in the container.

**Why:** Tree models start one thread for each processor of the PC. With 6 processes in a container that may use 6 processors,
the threads fought each other. Blocks of the exam trials took 5 to 49 minutes. Alone, with one thread, a block took 16 to 30 seconds.

**Checked:** Two saved blocks were computed again with one thread and gave the same results. `tests.test_playing` now fails without the setting.

**Limits:** A runner that was already started keeps the old setting until it is started again.
