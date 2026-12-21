"""Display names for units, traits, items and augments, refreshed from CommunityDragon.

CommunityDragon republishes the game's data files after every patch, so names
follow new sets and patches with no manual work. If the download fails, the
last cached copy is used; if there is none, names are prettified from the ids.
"""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

META_URL = "https://raw.communitydragon.org/latest/content-metadata.json"
DATA_URL = "https://raw.communitydragon.org/latest/cdragon/tft/en_us.json"

_TAG = re.compile(r"<[^>]+>")
_PREFIX = re.compile(r"^(TFT\d*_Item_|TFT\d*_Augment_|TFT\d*_|Set\d+_|DA_\d+_|DA_)", re.I)
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")


def _fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "tft-coach"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read().decode("utf-8")


def build_names(raw):
    names = {}

    def add(api, name):
        if api and name:
            names[api] = _TAG.sub("", name).strip()

    for it in raw.get("items", []):
        add(it.get("apiName"), it.get("name"))
    sets = list(raw.get("setData", [])) + list((raw.get("sets") or {}).values())
    for s in sets:
        for c in s.get("champions", []):
            add(c.get("apiName"), c.get("name"))
            add(c.get("characterName"), c.get("name"))
        for t in s.get("traits", []):
            add(t.get("apiName"), t.get("name"))
    return names


def prettify(api_id):
    if not api_id:
        return "?"
    s = _PREFIX.sub("", api_id)
    if api_id[:3].upper() == "DA_":           # overlay ids carry the set number at the end: DA_Sett19
        s = re.sub(r"(?<=[A-Za-z])\d+(?=_|$)", "", s)
        s = re.sub(r"(?<=[a-z])Trait$", "", s)
        s = re.sub(r"(?<=[a-z])Augment$", "", s)
        s = re.sub(r"(Plus)+$", lambda m: "+" * (len(m.group(0)) // 4), s)
    s = s.replace("_", " ")
    return _CAMEL.sub(" ", s).strip() or api_id


class Names:
    def __init__(self, names=None, version=None):
        self.names = names or {}
        self.version = version
        # MetaTFT names augments DA_<Name>; the game data calls them TFT<n>_Augment_<Name>
        self.augments = {}
        for k in sorted(self.names, reverse=True):     # newest set wins
            if "_Augment_" in k:
                self.augments.setdefault(k.split("_Augment_", 1)[1], self.names[k])

    def __call__(self, api_id):
        n = self.names.get(api_id)
        if not n and api_id and api_id[:3] == "DA_":
            n = self.augments.get(api_id[3:])
        return n or prettify(api_id)


def load(data_dir, refresh=True, fetch=_fetch, log=print):
    path = Path(data_dir) / "names.json"
    cached = None
    if path.exists():
        cached = json.loads(path.read_text(encoding="utf-8"))
    if refresh:
        try:
            version = json.loads(fetch(META_URL))["version"]
            if not cached or cached.get("version") != version:
                log(f"patch data: downloading names for {version}")
                names = build_names(json.loads(fetch(DATA_URL)))
                cached = {"version": version, "names": names}
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(cached), encoding="utf-8")
        except Exception as e:  # network down: keep the cached copy
            log(f"patch data: refresh failed ({e}); using cached names")
    if not cached:
        return Names()
    return Names(cached["names"], cached.get("version"))
