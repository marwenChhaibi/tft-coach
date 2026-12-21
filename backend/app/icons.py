"""Icon URLs for the API: data/assets/<kind>/<id>.png, written by jobs/assets.py (the API never downloads).

An `icon` field is the URL the web app loads (/api/assets/<kind>/<id>.png) or null when there is no file.
"""
from __future__ import annotations

import re
from pathlib import Path

KINDS = ("unit", "item", "trait", "augment")
SAFE_ID = re.compile(r"^[A-Za-z0-9_.\-]{1,120}$")


def asset_path(data_dir, kind, api_id):
    """The file for (kind, id), or None when the kind or id is not a valid name."""
    if kind not in KINDS or not api_id or not SAFE_ID.match(api_id) or api_id.startswith("."):
        return None
    return Path(data_dir) / "assets" / kind / f"{api_id}.png"


class Icons:
    def __init__(self, data_dir):
        root = Path(data_dir) / "assets"
        self.have = {k: ({p.stem for p in (root / k).glob("*.png")} if (root / k).is_dir() else set())
                     for k in KINDS}

    def __call__(self, kind, api_id):
        return f"/api/assets/{kind}/{api_id}.png" if api_id and api_id in self.have.get(kind, ()) else None

    def coverage(self, kind, ids):
        ids = {i for i in ids if i}
        return {"ids": len(ids), "with_icon": sum(1 for i in ids if i in self.have.get(kind, ()))}
