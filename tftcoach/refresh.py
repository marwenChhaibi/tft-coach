"""Skip a rounds run when no recorder file changed since the last good run.

The fingerprint is every recorder file's path, size and modified time, hashed. It is written to
data/.rounds-stamp only after the reports were rebuilt, so a failed run is retried next time.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

STAMP = ".rounds-stamp"


def _files(src):
    p = Path(src)
    if p.is_dir():
        return sorted(f for f in p.rglob("*") if f.is_file())
    # a SQLite log also writes its -wal / -journal siblings
    return sorted(f for f in p.parent.glob(p.name + "*") if f.is_file()) if p.parent.is_dir() else []


def fingerprint(sources):
    h = hashlib.sha256()
    for src in sources:
        if not src:
            continue
        for f in _files(src):
            st = f.stat()
            h.update(f"{f}\0{st.st_size}\0{st.st_mtime_ns}\n".encode())
    return h.hexdigest()


def unchanged(data_dir, fp):
    s = Path(data_dir) / STAMP
    return s.exists() and s.read_text().strip() == fp


def mark(data_dir, fp):
    s = Path(data_dir) / STAMP
    s.parent.mkdir(parents=True, exist_ok=True)
    s.write_text(fp + "\n")
