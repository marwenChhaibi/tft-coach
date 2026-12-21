"""Icon download: unit, item, trait and augment pictures into data/assets/<kind>/<id>.png.

Runs in its own container with only data/ mounted (scripts/refresh.vbs, every auto-refresh) and is polite:
- the two catalogs (CommunityDragon's TFT data, Data Dragon's tft-*.json) are fetched again only when
  their version changes, and the versions are checked at most every RECHECK seconds;
- a picture is downloaded only when its file is missing; a failed download waits RETRY seconds.

Which ids: every DA_ id either catalog lists (the ids MetaTFT and Riot use for the current sets) plus
every id seen in data/tft.db and the challenger store. Each id is looked up, in order:
1. CommunityDragon, same id   2. Data Dragon, same id   3. CommunityDragon by name (same champion,
trait or item under an older set's id). Ids none of these know are listed in index.json "missing".

The API never downloads; it serves these files and reads index.json.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

CD = "https://raw.communitydragon.org/latest"
DD = "https://ddragon.leagueoflegends.com"
KINDS = ("unit", "item", "trait", "augment")
DD_FILES = {"unit": ("tft-champion", "tft-champion"), "trait": ("tft-trait", "tft-trait"),
            "item": ("tft-item", "tft-item"), "augment": ("tft-augments", "tft-augment")}
RECHECK = 12 * 3600      # seconds between catalog version checks
RETRY = 24 * 3600        # seconds before a failed download is tried again
PAUSE = 0.05             # seconds between downloads
SAFE = re.compile(r"^[A-Za-z0-9_.\-]{1,120}$")


def _fetch(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "tft-coach"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _json(fetch, url):
    return json.loads(fetch(url))


def cd_png(path):
    """CommunityDragon game path (.tex/.dds) -> png URL."""
    p = re.sub(r"\.(tex|dds)$", ".png", (path or "").lower())
    return f"{CD}/game/{p}" if p else None


# --- catalogs ---------------------------------------------------------------
def catalog_cdragon(raw):
    """{kind: {id: {"url", "name", "set"}}} from CommunityDragon's en_us.json."""
    out = {k: {} for k in KINDS}
    for s in raw.get("setData") or []:
        n = s.get("number") or 0
        for c in s.get("champions") or []:
            url = cd_png(c.get("squareIcon") or c.get("tileIcon") or c.get("icon"))
            if url and c.get("apiName"):
                prev = out["unit"].get(c["apiName"])
                if not prev or prev["set"] < n:
                    out["unit"][c["apiName"]] = {"url": url, "name": c.get("name"), "set": n}
        for t in s.get("traits") or []:
            url = cd_png(t.get("icon"))
            if url and t.get("apiName"):
                prev = out["trait"].get(t["apiName"])
                if not prev or prev["set"] < n:
                    out["trait"][t["apiName"]] = {"url": url, "name": t.get("name"), "set": n}
    for i in raw.get("items") or []:
        url = cd_png(i.get("icon"))
        if url and i.get("apiName"):
            m = re.match(r"TFT(\d+)_", i["apiName"])
            out["augment" if i.get("isAugment") else "item"][i["apiName"]] = {
                "url": url, "name": i.get("name"), "set": int(m.group(1)) if m else 0}
    return out


def catalog_ddragon(fetch, version):
    out = {k: {} for k in KINDS}
    for kind, (file, img) in DD_FILES.items():
        try:
            data = _json(fetch, f"{DD}/cdn/{version}/data/en_US/{file}.json").get("data") or {}
        except (urllib.error.URLError, OSError, ValueError):
            continue
        for v in data.values():
            pic = (v.get("image") or {}).get("icon") or (v.get("image") or {}).get("full")
            if v.get("id") and pic:
                out[kind][v["id"]] = {"url": f"{DD}/cdn/{version}/img/{img}/{pic}", "name": v.get("name"), "set": 0}
    return out


def load_catalogs(assets, fetch, now, log):
    """Cached catalogs; refreshed when a source's version changed (checked every RECHECK s)."""
    path = assets / "catalog.json"
    cat = _read(path) or {}
    if cat and now - cat.get("checked_at", 0) < RECHECK:
        return cat
    cat.setdefault("cd", {k: {} for k in KINDS})
    cat.setdefault("dd", {k: {} for k in KINDS})
    try:
        v = _json(fetch, f"{CD}/content-metadata.json").get("version")
        if v and v != cat.get("cd_version"):
            log(f"CommunityDragon {v}: reading the TFT data")
            cat["cd"], cat["cd_version"] = catalog_cdragon(_json(fetch, f"{CD}/cdragon/tft/en_us.json")), v
    except (urllib.error.URLError, OSError, ValueError) as e:
        log(f"CommunityDragon not reached: {e}")
    try:
        v = _json(fetch, f"{DD}/api/versions.json")[0]
        if v != cat.get("dd_version"):
            log(f"Data Dragon {v}: reading the TFT data")
            cat["dd"], cat["dd_version"] = catalog_ddragon(fetch, v), v
    except (urllib.error.URLError, OSError, ValueError, IndexError) as e:
        log(f"Data Dragon not reached: {e}")
    cat["checked_at"] = now
    _write(path, cat)
    return cat


# --- ids in data/ -------------------------------------------------------------
def ids_in_data(data_dir):
    """{kind: set of ids} from tft.db boards and the challenger store."""
    out = {k: set() for k in KINDS}
    db = Path(data_dir) / "tft.db"
    if db.exists():
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
        try:
            for units, traits, augs in con.execute("SELECT units, traits, augments FROM boards"):
                for u in json.loads(units or "[]"):
                    out["unit"].add(u.get("id") or u.get("character_id"))
                    out["item"].update(u.get("items") or u.get("itemNames") or [])
                out["trait"].update(t.get("name") for t in json.loads(traits or "[]"))
                out["augment"].update(json.loads(augs or "[]"))
        except sqlite3.Error:
            pass
        finally:
            con.close()
    store = _read(Path(data_dir) / "challengers" / "games.json") or {}
    for g in (store.get("games") or {}).values():
        out["unit"].add(g.get("carry"))
        for r in g.get("rounds") or []:
            for u in r.get("board") or []:
                out["unit"].add(u.get("name"))
                out["item"].update(u.get("items") or [])
    return {k: {i for i in v if isinstance(i, str) and i} for k, v in out.items()}


# --- matching -----------------------------------------------------------------
def base(api_id):
    """Set-free name of an id: DA_19_Ahri, DA_Ahri19, TFT17_Ahri -> 'ahri'; DA_SteraksGage, TFT_Item_SteraksGage
    -> 'steraksgage'; DA_KDA19, TFT10_KDA, Set10_KDA -> 'kda'."""
    s = re.sub(r"^(DA_|TFT\d*_|Set\d+_)", "", api_id)
    s = re.sub(r"^(\d+_)", "", s)
    s = re.sub(r"^(Item_|Augment_)", "", s)
    s = re.sub(r"_UniqueTrait$", "", s)
    s = "_".join(re.sub(r"\d+$", "", p) for p in s.split("_"))
    return re.sub(r"[^a-z0-9]", "", s.lower())


def name_index(entries):
    """base -> entry, newest set first."""
    idx = {}
    for k, e in sorted(entries.items(), key=lambda kv: kv[1].get("set") or 0):
        b = base(k)
        if b:
            idx[b] = e
    return idx


def resolve(kind, api_id, cat, idx):
    """(url, source) or None."""
    for src in ("cd", "dd"):
        e = (cat.get(src) or {}).get(kind, {}).get(api_id)
        if e:
            return e["url"], {"cd": "communitydragon", "dd": "datadragon"}[src]
    if kind == "item" and api_id.endswith("_Emblem"):    # an emblem: its trait's picture
        r = resolve("trait", api_id[:-len("_Emblem")], cat, idx)
        if r:
            return r[0], r[1] + "-trait"
    b = base(api_id)
    if kind == "trait" and api_id.endswith("_UniqueTrait"):
        e = idx["unit"].get(b)          # a one-champion trait: the champion's picture
        if e:
            return e["url"], "communitydragon-name"
    e = idx[kind].get(b)
    return (e["url"], "communitydragon-name") if e else None


# --- run ------------------------------------------------------------------------
def _read(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write(p, obj):
    p = Path(p)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(p)


def run(data_dir, fetch=_fetch, now=None, log=print, limit=3000, pause=PAUSE):
    now = time.time() if now is None else now
    assets = Path(data_dir) / "assets"
    for k in KINDS:
        (assets / k).mkdir(parents=True, exist_ok=True)
    cat = load_catalogs(assets, fetch, now, log)
    idx = {k: name_index({**cat["cd"].get(k, {})}) for k in KINDS}
    seen = ids_in_data(data_dir)
    wanted = {k: seen[k] | {i for src in ("cd", "dd") for i in cat[src].get(k, {}) if i.startswith("DA_")}
              for k in KINDS}

    index = _read(assets / "index.json") or {}
    failed = index.get("failed") or {}
    files = {k: {} for k in KINDS}
    missing = {k: [] for k in KINDS}
    got = 0
    for kind in KINDS:
        for api_id in sorted(wanted[kind]):
            if not SAFE.match(api_id):
                continue
            path = assets / kind / f"{api_id}.png"
            r = resolve(kind, api_id, cat, idx)
            if path.exists():
                files[kind][api_id] = r[1] if r else "cached"
                continue
            if r is None:
                if api_id in seen[kind]:
                    missing[kind].append(api_id)
                continue
            key = f"{kind}/{api_id}"
            if (key in failed and now - failed[key] < RETRY) or got >= limit:
                missing[kind].append(api_id)
                continue
            try:
                png = fetch(r[0])
                if not png.startswith(b"\x89PNG"):
                    raise ValueError("not a png")
                path.write_bytes(png)
                files[kind][api_id] = r[1]
                failed.pop(key, None)
                got += 1
                time.sleep(pause)
            except (urllib.error.URLError, OSError, ValueError) as e:
                failed[key] = now
                missing[kind].append(api_id)
                log(f"{key}: {e}")
    index = {"updated_at": now, "cd_version": cat.get("cd_version"), "dd_version": cat.get("dd_version"),
             "files": files, "missing": missing, "failed": failed,
             "seen": {k: len(seen[k]) for k in KINDS},
             "seen_with_icon": {k: sum(1 for i in seen[k] if i in files[k]) for k in KINDS}}
    _write(assets / "index.json", index)
    log(f"icons: downloaded {got}; " + ", ".join(
        f"{k} {index['seen_with_icon'][k]}/{index['seen'][k]} seen ids" for k in KINDS))
    return index


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", default="/data")
    ap.add_argument("--limit", type=int, default=3000, help="most downloads in one run")
    a = ap.parse_args(argv)
    run(a.data, limit=a.limit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
