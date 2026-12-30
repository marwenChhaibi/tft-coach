"""A second copy of the raw recordings, in a folder of its own outside data/. It only adds.

A file that is not in the copy yet is added. A file that is there already is read on both sides: the same is left alone,
a different one is reported and neither side is changed. Nothing is ever deleted or overwritten, so a file that is gone
from data/raw stays in the copy. Repeat it after each download day with the same folder.

It does nothing while a game is open or a download runs: it looks before it starts and again before each file, and what
was copied by then stays. At the end both sides are read once more, and the prints (sha256) of all files in the copy go
into prints/<UTC time>.sha256, a new file each time.

The copy is on the same disk as the recordings. It helps against mistakes, not against a broken disk. It holds player
names, so it belongs in no git repository and on no server.

In Git Bash, from the repository (the first line keeps it from rewriting the paths; the folder must exist):
  export MSYS_NO_PATHCONV=1; D="$(pwd -W)/data"; TO="$(pwd -W)/../tft-recordings-copy/2026-12-30"
  docker run --rm --network none --cpus 1 --mount "type=bind,src=$D/raw,dst=/data/raw,readonly" \\
    --mount "type=bind,src=$D/lab,dst=/data/lab,readonly" --mount "type=bind,src=$D/requests,dst=/data/requests,readonly" \\
    --mount "type=bind,src=$D/game-look,dst=/data/game-look,readonly" --mount "type=bind,src=$TO,dst=/copy" \\
    --mount "type=bind,src=$(pwd -W)/scripts,dst=/scripts,readonly" --entrypoint python tft-coach /scripts/second_copy.py
Exit code: 0 all files are in the copy and the same, 1 something differs or is missing, 2 not now.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

FRESH = 30             # seconds for which game-look.vbs's word counts; it writes every 10
ALIVE = 60             # seconds after which data/lab/daily-alive means nothing; it is written every 5
QUIET = 600            # seconds without a request to MetaTFT: the longest gap between two requests of one job is 8 minutes
PART = ".part"         # a copy that is not finished yet; no recording ends like this


def busy(data, now):
    """Why not to copy now, or "". What can't be read counts as busy."""
    data = Path(data)
    try:
        look = data / "game-look"
        if look.read_text(encoding="utf-8").strip() != "no" or now - look.stat().st_mtime > FRESH:
            return "a game is open, or nobody has looked just now"
        alive = data / "lab" / "daily-alive"
        if alive.exists() and now - alive.stat().st_mtime < ALIVE:
            return "a download is running"
        logs = sorted((data / "requests").glob("????-??-??.jsonl"))
        lines = logs[-1].read_text(encoding="utf-8").splitlines() if logs else []
        if lines and now - json.loads(lines[-1])["t"] < QUIET:
            return "MetaTFT was asked a moment ago, so a download may be running"
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return f"can't tell whether a game or a download is running ({type(exc).__name__})"
    return ""


def files(root):
    """The finished files below a folder, by their path from there."""
    return {p.relative_to(root).as_posix(): p for p in sorted(Path(root).rglob("*"))
            if p.is_file() and p.suffix not in (PART, ".tmp")}


def sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def add(src, dst):
    """Copy one file that is not there yet. It gets its name only when it is whole and has the print of the original."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_name(dst.name + PART)
    with open(src, "rb") as a, open(part, "wb") as b:
        while block := a.read(1 << 20):
            b.write(block)
        b.flush()
        os.fsync(b.fileno())
    if sha(part) != sha(src):
        raise OSError(f"{dst.name} did not arrive whole")
    if dst.exists():
        raise FileExistsError(f"{dst.name} appeared meanwhile")
    part.rename(dst)


def copy(raw, to, why_not=lambda: ""):
    """Add what is missing, then compare both sides. Returns the counts, the differing files and all prints of the copy."""
    raw, to = Path(raw).resolve(), Path(to).resolve()
    if to == raw or raw in to.parents or to in raw.parents:
        raise ValueError("the copy must be outside the recordings")
    if not (source := files(raw)):
        raise ValueError("no recordings found")
    kept, out = to / "raw", {"added": 0, "stopped": ""}
    have = files(kept)
    for name, src in source.items():
        if why := why_not():
            out["stopped"] = why
            break
        if name not in have:
            add(src, kept / name)
            out["added"] += 1
    if out["stopped"]:
        return out
    prints = {name: sha(p) for name, p in files(kept).items()}
    out |= {"source": len(source), "copy": len(prints), "bytes": sum(p.stat().st_size for p in source.values()),
            "differ": [n for n, p in source.items() if n in prints and prints[n] != sha(p)],
            "missing": [n for n in source if n not in prints], "only_copy": len(prints.keys() - source.keys()), "prints": prints}
    return out


def main(argv=None, now=time.time):
    ap = argparse.ArgumentParser(description="Add new raw recordings to the second copy.")
    ap.add_argument("--data", default="/data")
    ap.add_argument("--to", default="/copy")
    a = ap.parse_args(argv)
    if not Path(a.to).is_dir():
        print("not now: the folder of the copy does not exist")
        return 2
    if why := busy(a.data, now()):
        print(f"not now: {why}")
        return 2
    out = copy(Path(a.data) / "raw", a.to, lambda: busy(a.data, now()))
    if out["stopped"]:
        print(f"stopped after {out['added']} new files: {out['stopped']}")
        return 2
    sheet = Path(a.to) / "prints" / time.strftime("%Y-%m-%dT%H%M%SZ.sha256", time.gmtime(now()))
    sheet.parent.mkdir(exist_ok=True)
    with open(sheet, "x", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{h}  raw/{name}\n" for name, h in out["prints"].items())
    same = out["source"] - len(out["differ"]) - len(out["missing"])
    print(f"recordings {out['source']} files, {out['bytes']:,} bytes; copy {out['copy']} files; added {out['added']}; "
          f"same print {same}; different {len(out['differ'])}; missing {len(out['missing'])}; only in the copy {out['only_copy']}")
    for name in out["differ"]:
        print(f"DIFFERENT, nothing changed: {name}")
    return 1 if out["differ"] or out["missing"] else 0


if __name__ == "__main__":
    sys.exit(main())
