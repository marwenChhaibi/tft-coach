"""Player names never go into the lab files: each becomes a short keyed hash, the same one every time.

A plain hash of a name can be undone by hashing a list of known names, so the hash is keyed with a random salt.
The salt (`data/lab/salt`) and the list hash -> name (`data/lab/names.json`, needed by the names test) stay in the
git-ignored data folder. Losing the salt only means old and new hashes no longer match.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from pathlib import Path

HASHED = re.compile(r"p_[0-9a-f]{12}")


def _salt(data_dir):
    p = Path(data_dir) / "lab" / "salt"
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(p, "xb") as f:                   # "x": two runs at once cannot write two salts
            f.write(os.urandom(16).hex().encode())
    except FileExistsError:
        pass
    salt = p.read_bytes()
    if len(salt) != 32:
        raise ValueError(f"{p} is damaged")
    return salt


def is_hashed(x):
    return isinstance(x, str) and bool(HASHED.fullmatch(x))


class Hasher:
    def __init__(self, data_dir):
        self.salt = _salt(data_dir)
        self.path = Path(data_dir) / "lab" / "names.json"
        self.known = known(data_dir)

    def __call__(self, name):
        name = (name or "").strip()
        if not name:
            return None
        h = "p_" + hmac.new(self.salt, name.casefold().encode("utf-8"), hashlib.sha256).hexdigest()[:12]
        if h not in self.known:
            self.known = {**known(self.path.parents[1]), **self.known, h: name}      # another run may have added some
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.known, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.path)
        return h


def known(data_dir):
    """{hash: name} of every player whose games are in the lab files."""
    try:
        return json.loads((Path(data_dir) / "lab" / "names.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
