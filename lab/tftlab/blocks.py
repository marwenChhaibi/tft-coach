"""Long work in small saved blocks, so that it can be stopped at any moment and go on later with the same result.

    run(items, work, out)      calls work(item, seed) for every item; True when all is done, False when told to stop
    read(out)                  the results, in the order of the items; only when all blocks are there

An item's seed depends on the items and on its place, not on the block, the process or the day. Each block is one file,
written whole or not at all. `plan.json` holds a mark of the items and of the version of the work: a folder made for
other work is refused, never mixed.

scripts/idle.ps1 starts such work when the PC is free. It keeps writing to a file; `watch()` reads it. When a game starts
the file goes away, and the work ends, even when the script itself was stopped and cannot end the container.
"""
from __future__ import annotations

import hashlib
import json
import os
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

from .daily import Alive

STOPPED = 3          # exit code: told to stop, not finished
SIGNAL = "/signal/alive"


class Mixed(RuntimeError):
    """The folder holds blocks of other work."""


def mark(items, version):
    return hashlib.sha256(json.dumps([version, items], sort_keys=True).encode()).hexdigest()


def seed(sign, n):
    return int(hashlib.sha256(f"{sign} {n}".encode()).hexdigest()[:12], 16)


def _name(out, b):
    return Path(out) / f"block-{b:05d}.json"


def _save(path, value):
    new = path.with_suffix(".new")
    new.write_text(json.dumps(value), encoding="utf-8")
    os.replace(new, path)


def _block(work, items, first, sign, path):
    _save(path, [work(x, seed(sign, first + n)) for n, x in enumerate(items)])


def watch(path=SIGNAL):
    """A function that says whether to stop. Without the file from the start (a run by hand) it never does."""
    return Alive(path) if Path(path).exists() else lambda: ""


def run(items, work, out, version="1", size=20, processes=None, stop=None, log=print):
    """`items`: a list that can be written as JSON. `work`: a function of a module, so other processes can call it."""
    items, out, stop = list(items), Path(out), stop or watch()
    processes = processes or int(os.environ.get("PROCESSES", "1"))
    out.mkdir(parents=True, exist_ok=True)
    plan = {"mark": mark(items, version), "items": len(items), "size": size}
    kept = out / "plan.json"
    if kept.exists():
        if json.loads(kept.read_text(encoding="utf-8")) != plan:
            raise Mixed(f"{out} holds other work")
    elif any(out.glob("block-*.json")):
        raise Mixed(f"{out} holds blocks without a plan")
    else:
        _save(kept, plan)
    starts = range(0, len(items), size)
    todo = [(b, n) for b, n in enumerate(starts) if not _name(out, b).exists()]
    log(f"{len(starts)} blocks, {len(starts) - len(todo)} done before, {processes} processes")
    if stop():
        return False
    pool = ProcessPoolExecutor(processes)
    try:
        left = {pool.submit(_block, work, items[n:n + size], n, plan["mark"], _name(out, b)) for b, n in todo}
        while left:
            done, left = wait(left, timeout=1, return_when=FIRST_COMPLETED)
            for d in done:
                d.result()                       # a mistake in the work, or a process killed for memory, ends it here
            why = stop()
            if why:
                log(f"{why}, {len(left)} blocks left")
                return False
        return True
    finally:
        for p in list((pool._processes or {}).values()):
            p.kill()
        pool.shutdown(wait=True, cancel_futures=True)


def read(out):
    out = Path(out)
    plan = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    got = []
    for b, _ in enumerate(range(0, plan["items"], plan["size"])):
        got += json.loads(_name(out, b).read_text(encoding="utf-8"))
    if len(got) != plan["items"]:
        raise ValueError(f"{len(got)} results for {plan['items']} items")
    return got


def _count(item, number):
    """The proof job: some work that takes a moment and can be checked."""
    x = number
    for _ in range(item):
        x = (x * 6364136223846793005 + 1442695040888963407) % 2 ** 64
    return x


if __name__ == "__main__":                       # python -m tftlab.blocks proof OUT: used to try out scripts/idle.ps1
    import sys

    from tftlab import blocks                    # by its real name, so the other processes find _count

    if len(sys.argv) != 3 or sys.argv[1] != "proof":
        sys.exit(__doc__)
    sys.exit(0 if blocks.run([2_000_000 + n for n in range(400)], blocks._count, sys.argv[2], size=4) else STOPPED)
