"""Riot API client for TFT, with the developer-key rate limits built in."""
from __future__ import annotations

import collections
import hashlib
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

PLATFORM_REGION = {
    "euw1": "europe", "eun1": "europe", "tr1": "europe", "ru": "europe", "me1": "europe",
    "na1": "americas", "br1": "americas", "la1": "americas", "la2": "americas",
    "kr": "asia", "jp1": "asia",
    "oc1": "sea", "sg2": "sea", "tw2": "sea", "vn2": "sea",
}
# Developer key: 20 calls per second and 100 calls per 2 minutes, per routing host.
DEV_LIMITS = ((20, 1.0), (100, 120.0))
RANKED_TFT_QUEUE = 1100
ELITE_TIERS = ("challenger", "grandmaster", "master")


class RiotAuthError(RuntimeError):
    pass


class RateLimiter:
    """Sliding-window limiter: blocks until one more call fits in every window."""

    def __init__(self, limits, clock=time.monotonic, sleep=time.sleep):
        self.limits = limits
        self.clock = clock
        self.sleep = sleep
        self.calls: collections.deque = collections.deque()
        self.longest = max(w for _, w in limits)

    def wait(self):
        while True:
            now = self.clock()
            while self.calls and now - self.calls[0] >= self.longest:
                self.calls.popleft()
            delay = 0.0
            for n, window in self.limits:
                recent = [t for t in self.calls if now - t < window]
                if len(recent) >= n:
                    delay = max(delay, window - (now - recent[-n]))
            if delay <= 0:
                self.calls.append(now)
                return
            self.sleep(delay + 0.05)


class KeyMark:
    """Remembers, for all jobs together, that Riot refused a key: data/riot-key.json. Never the key itself, only a
    fingerprint, so that a new key is tried at once."""

    AGAIN = 86400

    def __init__(self, data_dir, now=time.time):
        self.path, self.now = Path(data_dir) / "riot-key.json", now

    @staticmethod
    def _print(key):
        return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]

    def dead(self, key):
        try:
            m = json.loads(self.path.read_text(encoding="utf-8"))
            return m["key"] == self._print(key) and self.now() - m["at"] < self.AGAIN
        except (OSError, ValueError, KeyError, TypeError):
            return False

    def refused(self, key):
        try:
            self.path.write_text(json.dumps({"key": self._print(key), "at": self.now()}), encoding="utf-8")
        except OSError:
            pass


class RiotClient:
    def __init__(self, api_key, platform="euw1", limits=DEV_LIMITS,
                 opener=urllib.request.urlopen, sleep=time.sleep, clock=time.monotonic, mark=None):
        """mark: a KeyMark, so a key Riot refused is tried again once a day only."""
        if not api_key:
            raise RiotAuthError(
                "No Riot API key. Put RIOT_API_KEY=... in tft-coach/.env (see README).")
        if mark and mark.dead(api_key):
            raise RiotAuthError("Riot refused this API key less than a day ago; not asked again until tomorrow, or "
                                "until there is a new key in tft-coach/.env.")
        self._mark, self._worked = mark, False
        platform = platform.lower()
        if platform not in PLATFORM_REGION:
            raise ValueError(f"unknown platform {platform!r}; one of {sorted(PLATFORM_REGION)}")
        self.key = api_key
        self.platform = platform
        self.region = PLATFORM_REGION[platform]
        self.account_region = "asia" if self.region == "sea" else self.region
        self._opener = opener
        self._sleep = sleep
        self._limiters = collections.defaultdict(lambda: RateLimiter(limits, clock, sleep))
        self.calls = 0

    def _get(self, host, path, params=None):
        url = f"https://{host}.api.riotgames.com{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        for attempt in range(6):
            self._limiters[host].wait()
            self.calls += 1
            req = urllib.request.Request(
                url, headers={"X-Riot-Token": self.key, "User-Agent": "tft-coach"})
            try:
                with self._opener(req, timeout=30) as resp:
                    self._worked = True
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    retry = (e.headers.get("Retry-After") if e.headers else None) or 10
                    self._sleep(float(retry))
                    continue
                if e.code in (500, 502, 503, 504):
                    self._sleep(2 ** attempt)
                    continue
                if e.code == 404:
                    return None
                if e.code in (401, 403):
                    if self._mark and not self._worked:      # a key that just worked is not dead: one page refused it
                        self._mark.refused(self.key)
                    raise RiotAuthError(
                        f"Riot API key rejected or expired (HTTP {e.code}). Developer keys "
                        "expire every 24 h: get a fresh one at developer.riotgames.com "
                        "and put it in tft-coach/.env.") from None
                raise
            except urllib.error.URLError:
                self._sleep(2 ** attempt)
        raise RuntimeError(f"Riot API: gave up after retries on {path}")

    # --- endpoints -------------------------------------------------------
    def account_by_riot_id(self, game_name, tag_line):
        q = urllib.parse.quote
        return self._get(self.account_region,
                         f"/riot/account/v1/accounts/by-riot-id/{q(game_name)}/{q(tag_line)}")

    def league(self, tier):
        """Ranked TFT ladder for an apex tier: list of (puuid, league points)."""
        if tier not in ELITE_TIERS:
            raise ValueError(f"tier must be one of {ELITE_TIERS}")
        data = self._get(self.platform, f"/tft/league/v1/{tier}", {"queue": "RANKED_TFT"}) or {}
        out = []
        for e in data.get("entries", []):
            puuid = e.get("puuid")
            if not puuid and e.get("summonerId"):  # older response shape
                s = self._get(self.platform, f"/tft/summoner/v1/summoners/{e['summonerId']}")
                puuid = (s or {}).get("puuid")
            if puuid:
                out.append((puuid, int(e.get("leaguePoints", 0))))
        return out

    def entries(self, tier, division, page=1):
        """One page of the ranked ladder below the apex tiers: list of (puuid, league points)."""
        rows = self._get(self.platform, f"/tft/league/v1/entries/{tier.upper()}/{division}",
                         {"queue": "RANKED_TFT", "page": int(page)}) or []
        return [(e["puuid"], int(e.get("leaguePoints", 0))) for e in rows if e.get("puuid")]

    def match_ids(self, puuid, count=20, start_time=None, start=0):
        params = {"count": count}
        if start:
            params["start"] = int(start)
        if start_time:
            params["startTime"] = int(start_time)
        return self._get(self.region, f"/tft/match/v1/matches/by-puuid/{puuid}/ids", params) or []

    def match(self, match_id):
        return self._get(self.region, f"/tft/match/v1/matches/{match_id}")
