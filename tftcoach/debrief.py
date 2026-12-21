"""AI debrief: Claude explains, in a few bullets, the numbers this tool already computed for a finished game.

The numbers stay the program's; the model only puts them into words. It runs in two halves so that
only one container ever has network:

- `rounds` (no network) writes data/facts/<match_id>.json: a compact copy of the computed numbers.
- `debrief` (network) sends each recent facts file that has no debrief yet to the Claude API and
  keeps the answer in data/debriefs/<match_id>.json, so every game is paid for once. With no API
  key it does nothing. The next `rounds` run puts the debrief on the game's page.

It only ever reads games the recorders already finished, so it is after-game only.
"""
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

MODEL = "claude-opus-5-5"
FALLBACK_BETA = "server-side-fallback-2026-07-01"   # a declined request is re-run on another model
PRICE = {"claude-opus-5-5": (4, 20), "claude-opus-5": (5, 25), "claude-opus-4-8": (5, 25)}  # $ per 1M in / out
KEY_FILE = "/run/secrets/anthropic"
LAST = 10            # only the N most recent games get a debrief, so the first run cannot pay for months
MAX_TOKENS = 4000    # thinking counts against it; the answer itself is a few hundred tokens

SYSTEM = """You are a Teamfight Tactics coach writing a short debrief of one finished game for the player.
You get JSON with numbers a program computed from the game's recording: placement, the mistakes it found
(each with the health it cost), gold use per stage, and how the final board's units and items do in
high-rank games (tactics.tools stats; lower average place is better, 4.5 is average).

Write 3 to 5 bullet points, one or two sentences each, plain English, second person ("you"):
- Lead with what cost the most, then say what to do differently next game.
- Use only the numbers, units, items and rounds in the JSON. Never invent one.
- When the data is thin, write fewer bullets rather than guessing.
Only the bullets, each starting with "- ": no heading, no intro, no sign-off."""


def _safe(match_id):
    return re.sub(r"[^\w-]", "_", str(match_id))


def _write(path, obj):
    """Write JSON next to the target and rename it into place, so a reader never sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def facts(t, analysis, name):
    """The computed numbers for one game, small enough to send whole."""
    s = analysis["summary"]
    out = {
        "placement": t["placement"], "lobby": t.get("tier"), "out_at_round": s["out_at"],
        "final_level": s["final_level"], "shop_rerolls": s["rolls"], "xp_buys": s["xp_buys"],
        "units_bought": s.get("bought"), "fights": s["fights"], "hp_lost_by_stage": s["hp_by_stage"],
        "mistakes": [{"title": f["title"], "hp_lost": f["hp"], "detail": f["detail"]} for f in analysis["findings"]],
    }
    eco = analysis.get("economy") or {}
    if eco.get("stages"):
        out["gold_by_stage"] = [
            {"stage": x["stage"], "fights": x["fights"], "avg_gold_at_fight": round(x["avg_gold"], 1),
             "interest": x["interest"], "max_interest": x["max_interest"], "gold_on_rerolls": x["rerolls"],
             "gold_on_xp": x["xp"], "units_bought": x["bought"]} for x in eco["stages"]]
    if analysis.get("apm"):
        out["actions_per_minute"] = round(analysis["apm"]["game"])
    g = analysis.get("tactics")
    if g:
        out["final_board"] = {
            "stats_from": g["label"], "board_avg_place": g["board_place"] and round(g["board_place"], 2),
            "units": [{"unit": name(u["id"]), "stars": u["stars"], "avg_place": u["place"] and round(u["place"], 2),
                       "items": [{"item": name(i["id"]), "avg_place_on_unit": i["place"] and round(i["place"], 2),
                                  "among_5_most_built": i["top"]} for i in u["items"]],
                       "most_built": [name(i) for i in u["top_items"][:3]]} for u in g["units"]]}
    else:
        board = next((r["board"] for r in reversed(t["rounds"]) if r["board"]), [])
        out["final_board"] = {"units": [{"unit": name(u["name"]), "stars": u["stars"],
                                         "items": [name(i) for i in u["items"]]} for u in board]}
    return out


def write_facts(data_dir, t, analysis, name):
    """Save the facts for the debrief command; untouched when nothing changed."""
    p = Path(data_dir) / "facts" / f"{_safe(t['match_id'])}.json"
    obj = {"match_id": t["match_id"], "when": t.get("started_at") or 0, "facts": facts(t, analysis, name)}
    if p.exists():
        try:
            if json.loads(p.read_text(encoding="utf-8")) == obj:
                return p
        except ValueError:
            pass
    _write(p, obj)
    return p


def load(data_dir, match_id):
    p = Path(data_dir) / "debriefs" / f"{_safe(match_id)}.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _key():
    k = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not k and os.path.isfile(KEY_FILE):
        k = Path(KEY_FILE).read_text(encoding="utf-8", errors="ignore").strip()
    m = re.search(r"sk-ant-[\w-]+", k)      # the file may hold a label or KEY= before the key
    return m.group(0) if m else k


def cost(model, usage_in, usage_out):
    p = PRICE.get(model)
    return None if not p else (usage_in * p[0] + usage_out * p[1]) / 1e6


def ask(client, f):
    """One debrief. Returns the record to cache; text is empty when the model declined."""
    resp = client.beta.messages.create(
        model=MODEL, max_tokens=MAX_TOKENS, betas=[FALLBACK_BETA], fallbacks="default",
        output_config={"effort": "low"}, system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(f, ensure_ascii=False)}])
    text = "" if resp.stop_reason == "refusal" else "".join(
        b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
    u_in, u_out = resp.usage.input_tokens, resp.usage.output_tokens
    return {"model": resp.model, "stop_reason": resp.stop_reason, "text": text,
            "input_tokens": u_in, "output_tokens": u_out, "cost_usd": cost(resp.model, u_in, u_out),
            "made_at": int(time.time())}


def _client():
    key = _key()
    if not key:
        return None
    import anthropic
    return anthropic.Anthropic(api_key=key, max_retries=2, timeout=120)


def run(data_dir, last=LAST, client=None):
    """Debrief the most recent games that have none yet. Returns the match ids it wrote."""
    d = Path(data_dir)
    recent = []
    for p in (d / "facts").glob("*.json"):
        try:
            recent.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    recent.sort(key=lambda x: x.get("when") or 0)
    todo = [x for x in (recent[-last:] if last else recent) if load(d, x["match_id"]) is None]
    if not todo:
        print("no new games to debrief")
        return []
    client = client or _client()
    if client is None:
        print("no Anthropic API key (ANTHROPIC_API_KEY or /run/secrets/anthropic): debrief skipped")
        return []
    done = []
    for x in todo:
        try:
            rec = ask(client, x["facts"])
        except Exception as ex:             # one failed game must not stop the others; retried next run
            print(f"{x['match_id']}: debrief failed ({type(ex).__name__}: {str(ex)[:200]})")
            continue
        rec["match_id"] = x["match_id"]
        _write(d / "debriefs" / f"{_safe(x['match_id'])}.json", rec)
        done.append(x["match_id"])
        c = rec["cost_usd"]
        print(f"{x['match_id']}: {rec['stop_reason']}, {rec['input_tokens']} in + {rec['output_tokens']} out tokens"
              + (f", ${c:.4f}" if c is not None else f" (no price for {rec['model']})"))
    spent = [r.get("cost_usd") or 0 for r in (load(d, p.stem) for p in (d / "debriefs").glob("*.json")) if r]
    print(f"{len(done)} new debriefs; {len(spent)} games debriefed so far for ${sum(spent):.2f} in all")
    return done
