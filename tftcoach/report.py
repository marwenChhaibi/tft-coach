"""Local HTML report pages: one per game, plus an index of recent games."""
from __future__ import annotations

import datetime as dt
import html
import json
from pathlib import Path

from .rounds import MIN_REF

CSS = """
:root{--bg:#f6f5f2;--card:#fff;--ink:#1d1d1f;--mute:#6b6b70;--line:#e4e2dc;--accent:#b4541a;--good:#2f6f4e}
@media (prefers-color-scheme:dark){:root{--bg:#161616;--card:#1f1f20;--ink:#ececec;--mute:#9a9aa0;--line:#2e2e30;--accent:#e08a4e;--good:#6cc193}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:760px;margin:0 auto;padding:32px 20px 60px}h1{font-size:24px;margin:0 0 4px}h2{font-size:16px;margin:28px 0 10px}
.sub{color:var(--mute);margin:0 0 20px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px}.stat b{display:block;font-size:18px}
.stat span{color:var(--mute);font-size:13px}.f{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:0 0 10px}
.f h3{margin:0 0 6px;font-size:16px;display:flex;justify-content:space-between;gap:12px}.cost{color:var(--accent);white-space:nowrap;font-size:14px}
.f p{margin:0}.n{color:var(--mute);font-size:12px;margin-top:6px}.note{color:var(--mute);font-size:13px;margin-top:24px}
.ok{color:var(--good)}a{color:var(--accent)}table{width:100%;border-collapse:collapse}td,th{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line)}
th{color:var(--mute);font-weight:500;font-size:13px}
:root{--s1:#257de0;--s2:#f47230}@media (prefers-color-scheme:dark){:root{--s1:#338ced;--s2:#e76624}}
.chart{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin:0 0 10px;position:relative}
.chart svg{width:100%;height:auto;display:block}.chart text{fill:var(--mute);font-size:11px}
.grid-l{stroke:var(--line);stroke-width:1}.s1{stroke:var(--s1)}.s2{stroke:var(--s2);stroke-dasharray:5 4}
.ln{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}.hit{fill:transparent}
.xh{stroke:var(--mute);stroke-width:1;opacity:0}.leg{font-size:13px;color:var(--mute);margin:0 0 6px}
.sw{display:inline-block;width:18px;height:0;border-top:2px solid var(--s1);vertical-align:middle;margin:0 5px 0 0}
.sw.s2b{border-top:2px dashed var(--s2);margin-left:12px}
.tip{position:absolute;pointer-events:none;background:var(--card);border:1px solid var(--line);border-radius:8px;
padding:6px 9px;font-size:12px;display:none;white-space:nowrap;box-shadow:0 2px 8px rgba(0,0,0,.12)}
td.num,th.num{text-align:right}tr.car td{color:var(--mute)}.small{font-size:13px}
"""


def stage(last_round):
    """Riot's round counter to the in-game stage-round label (1-1..1-4, then 7 per stage)."""
    if not last_round:
        return "?"
    if last_round <= 4:
        return f"1-{last_round}"
    n = last_round - 5
    return f"{2 + n // 7}-{n % 7 + 1}"


def ordinal(n):
    return f"{n}{'st' if n == 1 else 'nd' if n == 2 else 'rd' if n == 3 else 'th'}"


def _page(title, body):
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>{CSS}</style></head>"
            f"<body><main>{body}</main></body></html>")


def _period(s):
    return s.get("period") or f"patch {s['patch']}"


def render_game(game, analysis, name):
    e = html.escape
    s = analysis["summary"]
    when = ""
    if game.get("game_datetime"):
        when = dt.datetime.fromtimestamp(game["game_datetime"] / 1000).strftime("%d %b %Y %H:%M")
    carry = f"{name(s['carry'])} {s['carry_tier'] or 1}★" if s["carry"] else "none"
    items = ", ".join(name(i) for i in s["carry_items"]) or "no items"
    augs = ", ".join(name(a) for a in s["augments"]) or "not in Riot's data"
    stats = [
        (ordinal(s["placement"]), "placement"),
        (f"Level {s['level']}", f"out at {stage(s['last_round'])}" if s["placement"] > 1 else "won"),
        (carry, items),
        (f"{s['gold_left']} gold", "left at the end"),
    ]
    body = [f"<h1>{ordinal(s['placement'])} with {e(s['comp'])}</h1>",
            f"<p class='sub'>{e(_period(s).capitalize())} · {e(when)} · augments: {e(augs)}</p>",
            "<div class='grid'>" + "".join(
                f"<div class='stat'><b>{e(a)}</b><span>{e(b)}</span></div>" for a, b in stats) + "</div>",
            "<h2>What went wrong</h2>"]
    if analysis["findings"]:
        for f in analysis["findings"]:
            cost = f"≈ {f['places']:.1f} places" if f["places"] >= 0.05 else ""
            body.append(
                f"<div class='f'><h3>{e(f['title'])}<span class='cost'>{cost}</span></h3>"
                f"<p>{e(f['detail'])}</p><div class='n'>based on {f['n']} top-player boards</div></div>")
    elif not analysis.get("note"):
        body.append(f"<p class='ok'>Nothing stood out against top players ({e(_period(s))}).</p>")
    if analysis.get("note"):
        body.append(f"<p class='note'>{e(analysis['note'])}</p>")
    if s["comp_avg"] is not None:
        body.append(f"<p class='note'>Your comp: top players average {s['comp_avg']:.1f} place on it "
                    f"({s['comp_n']} boards).")
    body.append(
        f"<p class='note'>Compared with {s['bench_n']} ranked boards from challenger-ladder players "
        f"({e(_period(s))}). “Places” is the gap in average placement between top-player "
        f"boards like yours and boards that made the better choice: it shows what goes with winning, "
        f"not proof of cause. Timing mistakes (when you rolled or levelled) need the game timeline "
        f"(layer 4).</p><p class='note'><a href='index.html'>All games</a></p>")
    return _page(f"TFT coach – {s['comp']}", "".join(body))


def write_game(out_dir, game, analysis, name):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{game['match_id']}.html"
    path.write_text(render_game(game, analysis, name), encoding="utf-8")
    s = analysis["summary"]
    _merge_entry(out, game["match_id"], {
        "when": game.get("game_datetime") or 0, "placement": s["placement"], "comp": s["comp"],
        "patch": s["patch"], "top": analysis["findings"][0]["title"] if analysis["findings"] else "",
        "l1": True})
    return path


def _merge_entry(out, mid, fields, keep=()):
    """Add or update one game in games.json (both report kinds share it) and rewrite the index.
    Fields named in `keep` are only set when the game has no value for them yet."""
    entries_path = Path(out) / "games.json"
    entries = json.loads(entries_path.read_text(encoding="utf-8")) if entries_path.exists() else {}
    cur = entries.setdefault(mid, {})
    for k, v in fields.items():
        if k in keep and cur.get(k):
            continue
        cur[k] = v
    entries_path.write_text(json.dumps(entries), encoding="utf-8")
    write_index(out, entries)


def _apm_line(ap):
    """Actions a minute per stage, under the stat tiles (MetaTFT games only)."""
    if not ap or not ap["stages"]:
        return ""
    parts = " · ".join(f"stage {st}: {v:.0f}" for st, v in ap["stages"])
    return f"<p class='small'>Actions a minute (clicks and keys while the game was active): {parts}.</p>"


def _apm_index(a):
    """Actions a minute in your top-4 games against the rest."""
    sp = a.get("apm") or {}
    (top, nt), (bot, nb) = sp.get("top4", (None, 0)), sp.get("bottom4", (None, 0))
    if top is None or bot is None:
        return ""
    return (f"<p class='small'>Speed: <b>{top:.0f}</b> actions a minute in your top-4 games ({nt}) "
            f"against <b>{bot:.0f}</b> in the others ({nb}).</p>")


def _pct(v):
    return "" if v is None else f"{v * 100:.0f}%"


def _habits_block(h):
    """Layer 3: habits ranked by places a game, then how often each showed up in the last weeks."""
    if not h or not h.get("habits"):
        return ""
    e = html.escape
    f1 = lambda v: "" if v is None else f"{v:.1f}"
    rows = "".join(
        f"<tr><td>{e(x['label'])}</td><td class='num'>{x['hit']} of {x['games']} ({_pct(x['share'])})</td>"
        f"<td class='num'>{f1(x['place_with'])}</td><td class='num'>{f1(x['place_without'])}</td>"
        f"<td class='num'><b>{'' if x['per_game'] is None else f'{x['per_game']:+.2f}'}</b></td></tr>"
        for x in h["habits"])
    out = ("<h2>Your habits, costliest first</h2>"
           "<p class='small'>Place with / without: your average place in games where it happened and where it "
           "did not. Places a game: that gap times how often it happens, so the top row is the habit worth "
           "fixing first. This compares your own games, it does not prove cause: a habit that comes with "
           "losing (long losing runs) looks costlier than one that only leads to losing. Blank: fewer than "
           "5 games on one side.</p>"
           "<table><tr><th>Habit</th><th class='num'>Games with it</th><th class='num'>Place with</th>"
           f"<th class='num'>Place without</th><th class='num'>Places a game</th></tr>{rows}</table>")
    weeks = h.get("weeks") or []
    if len(weeks) >= 2:
        head = "".join(f"<th class='num'>{e(w['monday'])}</th>" for w in weeks)
        games = "".join(f"<td class='num'>{w['games']}</td>" for w in weeks)
        place = "".join(f"<td class='num'>{f1(w['avg_place'])}</td>" for w in weeks)
        body = "".join(
            f"<tr><td>{e(x['label'])}</td>"
            + "".join(f"<td class='num'>{_pct(w['share'].get(x['key']))}</td>" for w in weeks) + "</tr>"
            for x in h["habits"])
        out += ("<h2>Week by week</h2><p class='small'>Share of that week's games where each habit showed up "
                "(weeks start on the Monday shown; only weeks you played).</p>"
                f"<table><tr><th>Week of</th>{head}</tr><tr><td>Games</td>{games}</tr>"
                f"<tr><td>Average place</td>{place}</tr>{body}</table>")
    return out


def _debrief_block(d):
    """Claude's few bullets on this game, written after it from the numbers on this page."""
    if not d or not d.get("text"):
        return ""
    e = html.escape
    lines = [ln.strip() for ln in d["text"].splitlines() if ln.strip()]
    items = "".join(f"<li>{e(ln.lstrip('-*• ').strip())}</li>" for ln in lines)
    return (f"<h2>Coach's notes</h2><ul>{items}</ul>"
            f"<p class='note'>Written by Claude ({e(d.get('model') or '')}) after the game, from the numbers on "
            f"this page only. If a note and a number disagree, trust the number.</p>")


def _tactics_block(g, name):
    """Your final board graded with tactics.tools' stats for the last two days of games at a rank."""
    if not g:
        return ""
    e = html.escape
    rows = []
    for u in g["units"]:
        place = "" if u["place"] is None else f"{u['place']:.2f}"
        items = ", ".join(
            (f"<b>{e(name(i['id']))}</b>" if i["top"] else e(name(i["id"])))
            + ("" if i["place"] is None else f" <span class='n'>({i['place']:.2f})</span>") for i in u["items"])
        top = ", ".join(e(name(i)) for i in u["top_items"][:3]) if len(u["items"]) >= 2 else ""
        rows.append(f"<tr><td>{e(name(u['id']))} {'★' * (u['stars'] or 0)}</td><td class='num'>{place}</td>"
                    f"<td>{items}</td><td class='n'>{top}</td></tr>")
    lead = []
    if g["board_place"] is not None:
        lead.append(f"Your final units average <b>{g['board_place']:.2f}</b> place in {e(g['label'])} games "
                    f"(4.50 is an average unit).")
    if g["carry_items"]:
        lead.append(f"<b>{g['carry_on_list']} of {g['carry_items']}</b> items on your item holders are among "
                    f"the five most built on that unit.")
    return (f"<h2>Your final board against {e(g['label'])}</h2><p class='small'>{' '.join(lead)}</p>"
            "<table class='small'><tr><th>Unit</th><th class='num'>Avg place</th>"
            "<th>Items (bold: in its most-built five; avg place)</th><th>Most built on it</th></tr>"
            + "".join(rows) + "</table>"
            f"<p class='note'>Stats from tactics.tools: ranked games at {e(g['label'])} over the last two days"
            + (f", {g['games']:,} boards" if g.get("games") else "")
            + ". A 3-star unit shows its 3-star average when enough boards had one. Lower is better.</p>")


def _tactics_index(a):
    t = a.get("tactics")
    if not t:
        return ""
    pct = lambda v: "n/a" if v["share"] is None else f"{v['share'] * 100:.0f}%"
    return (f"<p class='small'>Items: <b>{pct(t['top4'])}</b> of the items on your item holders were among "
            f"{html.escape(t['label'])}'s five most built for that unit in your top-4 games ({t['top4']['games']}), "
            f"against <b>{pct(t['bottom4'])}</b> in the others ({t['bottom4']['games']}).</p>")


def _early_line(a):
    """Interest per fight in stages 2-3, in games you finished top 4 against the rest."""
    ei = a.get("early_interest") or {}
    (top, nt), (bot, nb) = ei.get("top4", (None, 0)), ei.get("bottom4", (None, 0))
    if top is None or bot is None:
        return ""
    return (f"<p class='small'>Economy in stages 2–3: <b>{top:.1f}</b> interest a fight in your top-4 games "
            f"({nt}) against <b>{bot:.1f}</b> in the others ({nb}). The most is 5.</p>")


def _across_block(a):
    e = html.escape
    rows = "".join(
        f"<tr><td>{e(c)}</td><td class='num'>{'' if mine is None else f'{mine:.1f}'}</td>"
        f"<td class='num'>{'' if ref is None else f'{ref:.1f}'}</td><td class='num'>{n}</td></tr>"
        for c, mine, ref, n in a["levels"])
    return (f"<h2>Across your {a['games']} recorded games</h2>"
            f"<div class='grid'><div class='stat'><b>{a['avg_place']:.1f}</b><span>average place</span></div>"
            f"<div class='stat'><b>{a.get('streaks_per_game', 0):.1f}</b><span>runs of 4+ lost fights a game</span></div>"
            f"<div class='stat'><b>{a['bank_per_game']:.1f}</b><span>fights a game with 60+ gold</span></div>"
            f"<div class='stat'><b>{a['empty_per_game']:.1f}</b><span>fights a game with an empty slot</span></div>"
            + (f"<div class='stat'><b>{a['held_per_game']:.1f}</b><span>components a game left idle 7+ rounds</span></div>"
               if a.get("held_per_game") is not None else "")
            + (f"<div class='stat'><b>{a['passed_per_game']:.1f}</b><span>copies of your own units skipped a game</span></div>"
               if a.get("passed_per_game") is not None else "") + "</div>"
            + _early_line(a) + _apm_index(a) + _tactics_index(a) + _habits_block(a.get("habits")) +
            "<h2>Your level against the lobby's top 4</h2>"
            "<table><tr><th>Round</th><th class='num'>You (avg)</th><th class='num'>Top 4 (avg)</th>"
            f"<th class='num'>Top-4 samples</th></tr>{rows}</table>")


def write_index(out, entries):
    e = html.escape
    rows = []
    for mid, g in sorted(entries.items(), key=lambda kv: kv[1].get("when") or 0, reverse=True):
        when = dt.datetime.fromtimestamp(g["when"] / 1000).strftime("%d %b %H:%M") if g.get("when") else ""
        links = []
        if g.get("l1"):
            links.append(f"<a href='{e(mid)}.html'>comp &amp; items</a>")
        if g.get("rounds"):
            links.append(f"<a href='{e(mid)}-rounds.html'>round by round</a>")
        top = g.get("top") or g.get("rounds_top") or ""
        rows.append(f"<tr><td>{e(when)}</td><td>{ordinal(g['placement'])}</td><td>{e(g.get('comp', ''))}</td>"
                    f"<td>{e(top)}</td><td class='small'>{' · '.join(links)}</td></tr>")
    across = Path(out) / "across.json"
    head = _across_block(json.loads(across.read_text(encoding="utf-8"))) if across.exists() else ""
    body = ("<h1>Your games</h1>" + head
            + f"<h2>Every game ({len(rows)})</h2><p class='sub'>Newest first. Open a game for what went wrong.</p>"
            "<table><tr><th>When</th><th>Place</th><th>Comp</th><th>Biggest issue</th><th>Reports</th></tr>"
            + "".join(rows) + "</table>")
    (Path(out) / "index.html").write_text(_page("TFT coach – games", body), encoding="utf-8")


# ---- layer 4: round-by-round page ---------------------------------------------------------

def _chart(cid, title, labels, mine, ref, lo, hi, unit, digits=1):
    """Line chart: you (solid) vs top-4 average (dashed), crosshair tooltip per round."""
    W, H, L, R, T, B = 720, 190, 34, 64, 10, 24
    pw, ph = W - L - R, H - T - B
    n = len(labels)
    x = (lambda i: L + (pw * i / (n - 1) if n > 1 else pw / 2))
    y = (lambda v: T + ph - (v - lo) / ((hi - lo) or 1) * ph)

    def path(vals):
        d, pen = [], False
        for i, v in enumerate(vals):
            if v is None:
                pen = False
                continue
            d.append(f"{'L' if pen else 'M'}{x(i):.1f},{y(v):.1f}")
            pen = True
        return " ".join(d)

    ticks = [lo + (hi - lo) * k / 4 for k in range(5)]
    grid = "".join(f"<line class='grid-l' x1='{L}' x2='{W - R}' y1='{y(v):.1f}' y2='{y(v):.1f}'/>"
                   f"<text x='{L - 6}' y='{y(v) + 4:.1f}' text-anchor='end'>{v:g}</text>" for v in ticks)
    xl = "".join(f"<text x='{x(i):.1f}' y='{H - 6}' text-anchor='middle'>{html.escape(lab)}</text>"
                 for i, lab in enumerate(labels) if lab.endswith("-1"))

    def end_label(vals, text):
        last = max((i for i, v in enumerate(vals) if v is not None), default=None)
        if last is None:
            return "", None
        return text, (x(last) + 6, y(vals[last]))

    lbl = []
    a, pa = end_label(mine, "You")
    b, pb = end_label(ref, "Top 4")
    if pa and pb and abs(pa[1] - pb[1]) < 13:          # keep the two end labels apart
        shift = (13 - abs(pa[1] - pb[1])) / 2
        up, down = (pa, pb) if pa[1] <= pb[1] else (pb, pa)
        up, down = (up[0], up[1] - shift), (down[0], down[1] + shift)
        pa, pb = (up, down) if pa[1] <= pb[1] else (down, up)
    for t, p in ((a, pa), (b, pb)):
        if p:
            lbl.append(f"<text x='{p[0]:.1f}' y='{p[1] + 4:.1f}'>{t}</text>")
    step = pw / max(n - 1, 1)
    hits = "".join(f"<rect class='hit' data-i='{i}' x='{x(i) - step / 2:.1f}' y='{T}' width='{step:.1f}' "
                   f"height='{ph}'/>" for i in range(n))
    data = json.dumps([[lab, mine[i], None if ref[i] is None else round(ref[i], digits)]
                       for i, lab in enumerate(labels)])
    return (f"<div class='chart' id='{cid}' data-unit='{html.escape(unit)}'><div class='leg'><b>{html.escape(title)}</b> · "
            f"<span class='sw'></span>You<span class='sw s2b'></span>Lobby top-4 average</div>"
            f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='{html.escape(title)}'>{grid}{xl}"
            f"<path class='ln s2' d='{path(ref)}'/><path class='ln s1' d='{path(mine)}'/>{''.join(lbl)}"
            f"<line class='xh' x1='0' x2='0' y1='{T}' y2='{T + ph}'/>{hits}</svg>"
            f"<div class='tip'></div><script type='application/json'>{data}</script></div>")


CHART_JS = """<script>
document.querySelectorAll('.chart').forEach(function(c){
  var d=JSON.parse(c.querySelector('script').textContent),tip=c.querySelector('.tip'),
      xh=c.querySelector('.xh'),svg=c.querySelector('svg'),u=c.dataset.unit;
  c.querySelectorAll('.hit').forEach(function(h){
    h.addEventListener('mouseenter',function(){
      var r=d[+h.dataset.i],cx=+h.getAttribute('x')+(+h.getAttribute('width'))/2;
      xh.setAttribute('x1',cx);xh.setAttribute('x2',cx);xh.style.opacity=.5;
      tip.innerHTML='<b>'+r[0]+'</b><br>You: '+(r[1]==null?'–':r[1]+u)+'<br>Top 4: '+(r[2]==null?'–':r[2]+u);
      var s=svg.getBoundingClientRect(),k=s.width/svg.viewBox.baseVal.width;
      tip.style.display='block';
      var left=cx*k+12;if(left+tip.offsetWidth>c.clientWidth)left=cx*k-tip.offsetWidth-12;
      tip.style.left=left+'px';tip.style.top='34px';});
  });
  svg.addEventListener('mouseleave',function(){tip.style.display='none';xh.style.opacity=0;});
});
</script>"""


def _carry(board, name):
    if not board:
        return ""
    u = max(board, key=lambda u: (len(u["items"]), u["stars"]))
    return f"{name(u['name'])} carry" if u["items"] else ""


SOURCES = {None: "TFTAcademy", "metatft": "MetaTFT"}


def _bought(r, name):
    """Units bought this round, e.g. 'Leona, KSante ×2'."""
    n = {}
    for u in r.get("bought") or []:
        n[u] = n.get(u, 0) + 1
    return ", ".join(name(u) + (f" ×{k}" if k > 1 else "") for u, k in n.items())


def render_rounds(t, analysis, ref, name, has_l1=False):
    e = html.escape
    s = analysis["summary"]
    when = dt.datetime.fromtimestamp(t["started_at"]).strftime("%d %b %Y %H:%M") if t.get("started_at") else ""
    me = t["me"]
    rounds = [r for r in t["rounds"] if r["lobby"].get(me)]
    labels = [r["round"] for r in rounds]
    hp = [max(r["lobby"][me]["hp"], 0) if (r["lobby"][me]["hp"] or 0) > 0 or i == len(rounds) - 1 else None
          for i, r in enumerate(rounds)]
    lv = [r["lobby"][me]["level"] if hp[i] is not None else None for i, r in enumerate(rounds)]
    solid = {lab: v for lab, v in ref.items() if v.get("n", 0) >= MIN_REF}   # too few samples = noise
    rhp = [solid.get(lab, {}).get("hp") for lab in labels]
    rlv = [solid.get(lab, {}).get("level") for lab in labels]
    last_board = next((r["board"] for r in reversed(t["rounds"]) if r["board"]), [])
    comp = _carry(last_board, name)
    stats = [(ordinal(t["placement"]), f"{e(t.get('tier') or '')} lobby".strip()),
             (f"Level {s['final_level']}", "won" if t["placement"] == 1 else f"out at {s['out_at']}"),
             (str(s["rolls"]), "shop rerolls"), (str(s["xp_buys"]), "XP buys")]
    if s.get("bought"):
        stats.append((str(s["bought"]), "units bought"))
    ap = analysis.get("apm")
    if ap:
        stats.append((f"{ap['game']:.0f}", "actions a minute"))
    body = [f"<h1>{ordinal(t['placement'])} place{(' with ' + e(comp)) if comp else ''}</h1>",
            f"<p class='sub'>{e(when)} · round by round, from {SOURCES.get(t.get('source'), SOURCES[None])}'s "
            f"recording of this game"
            + (f" · <a href='{e(t['match_id'])}.html'>comp &amp; items report</a>" if has_l1 else "") + "</p>",
            "<div class='grid'>" + "".join(
                f"<div class='stat'><b>{e(a)}</b><span>{e(b)}</span></div>" for a, b in stats) + "</div>",
            _apm_line(ap),
            "<h2>What went wrong</h2>"]
    if analysis["findings"]:
        for f in analysis["findings"]:
            cost = f"−{f['hp']} HP" if f["hp"] else ""
            body.append(f"<div class='f'><h3>{e(f['title'])}<span class='cost'>{cost}</span></h3>"
                        f"<p>{e(f['detail'])}</p></div>")
    else:
        body.append("<p class='ok'>No round-level mistakes stood out in this game.</p>")
    body.append(_debrief_block(analysis.get("debrief")))
    body.append("<h2>Health and level</h2>")
    body.append(_chart("hp", "Health", labels, hp, rhp, 0, 100, " HP", digits=0))
    hi = max([v for v in lv + rlv if v] + [9])
    body.append(_chart("lv", "Level", labels, lv, rlv, 1, hi, ""))
    if analysis["rolldowns"]:
        items = "".join(f"<li>{e(r)}: {n} rerolls at level {lvl} "
                        + (f"(gold {g0} → {g1 if g1 is not None else '?'})" if t.get("source") != "metatft"
                           else f"({g1 if g1 is not None else '?'} gold left for the fight)") + "</li>"
                        for r, n, lvl, g0, g1 in analysis["rolldowns"])
        body.append(f"<h2>Roll-downs</h2><ul class='small'>{items}</ul>")
    eco = analysis.get("economy") or {}
    if eco.get("stages"):
        tot = eco["total"]
        erows = "".join(
            f"<tr><td>Stage {e(s['stage'])}</td><td class='num'>{s['avg_gold']:.0f}</td>"
            f"<td class='num'>{s['interest']} / {s['max_interest']}</td><td class='num'>{s['full'] or ''}</td>"
            f"<td class='num'>{s['rerolls'] or ''}</td><td class='num'>{s['xp'] or ''}</td>"
            f"<td class='num'>{s['bought'] or ''}</td></tr>" for s in eco["stages"])
        body.append(
            "<h2>Economy</h2>"
            f"<p class='small'>You earned about <b>{tot['interest']}</b> gold of interest out of "
            f"{tot['max_interest']} possible, and spent {tot['rerolls']} on rerolls and {tot['xp']} on XP.</p>"
            "<table class='small'><tr><th>Stage</th><th class='num'>Avg gold at the fight</th>"
            "<th class='num'>Interest (of max)</th><th class='num'>Fights at 50+</th>"
            "<th class='num'>Gold on rerolls</th><th class='num'>Gold on XP</th><th class='num'>Units bought</th></tr>"
            + erows + "</table>")
    body.append(_tactics_block(analysis.get("tactics"), name))
    picks = [r for r in t["rounds"] if r["augment_pick"]]
    if picks:
        li = []
        for r in picks:
            other = [name(a) for a in r["augment_offers"] if a != r["augment_pick"]]
            gone = [name(a) for a in r.get("augment_rerolled") or []]
            li.append(f"<li>{e(r['round'])}: <b>{e(name(r['augment_pick']))}</b>"
                      + (f" <span class='n'>(also offered: {e(', '.join(other))})</span>" if other else "")
                      + (f" <span class='n'>· rerolled away: {e(', '.join(gone))}</span>" if gone else "") + "</li>")
        body.append(f"<h2>Augments</h2><ul class='small'>{''.join(li)}</ul>")
    metatft = t.get("source") == "metatft"
    gold = ((lambda r: "" if r["fight_gold"] is None else str(r["fight_gold"])) if metatft else
            (lambda r: f"{r['gold_start']} → {r['fight_gold']}"))
    rows = []
    for r in t["rounds"]:
        if r["kind"] == "Carousel":
            rows.append(f"<tr class='car'><td>{e(r['round'])}</td><td colspan='8'>carousel</td></tr>")
            continue
        if r["fight_level"] is None:
            continue
        lvl = (r["lobby"].get(me) or {}).get("level") or r["fight_level"]
        b = ref.get(r["round"])
        res = {"victory": "won", "defeat": "lost"}.get(r["outcome"] or "", "")
        opp = f" vs {e(r['opponent'])}" if r["opponent"] else (" (PvE)" if r["kind"] == "PVE" else "")
        ref_lv = f" <span class='n'>({b['level']:.1f})</span>" if b else ""
        rows.append(
            f"<tr><td>{e(r['round'])}</td><td class='num'>{gold(r)}</td>"
            f"<td class='num'>{lvl}{ref_lv}</td>"
            f"<td class='num'>{r['units']}</td><td class='num'>{r['rolls'] or ''}</td>"
            f"<td class='num'>{r['xp_buys'] or ''}</td><td class='num'>{r['hp_start']} → {max(r['hp_end'], 0)}</td>"
            f"<td>{res}{opp}</td><td class='n'>{e(_bought(r, name))}</td></tr>")
    body.append("<h2>Every round</h2><table class='small'><tr><th>Round</th>"
                f"<th class='num'>{'Gold at the fight' if metatft else 'Gold (start → fight)'}</th>"
                "<th class='num'>Level (top 4)</th><th class='num'>Units</th><th class='num'>Rerolls</th>"
                "<th class='num'>XP buys</th><th class='num'>HP</th><th>Result</th><th>Bought</th></tr>" + "".join(rows) + "</table>")
    n_ref = max((v["n"] for v in ref.values()), default=0)
    body.append(
        f"<p class='note'>“Top 4” is the average of the players who finished top 4 in your recorded lobbies "
        f"(you excluded, up to {n_ref} players per round), so it shows what the people who beat you did at "
        f"your rank, not what challengers do. HP costs are the health you lost in the fights a finding covers. "
        + ("Rerolls are MetaTFT's count (the free refresh each round left out); XP buys are worked out from "
           "the XP gained between rounds.</p>" if metatft else
           "Rerolls are counted from shop changes, so they can be off by one or two.</p>")
        + "<p class='note'><a href='index.html'>All games</a></p>")
    return _page(f"TFT coach – {ordinal(t['placement'])} place, round by round", "".join(body) + CHART_JS)


def write_rounds(out_dir, t, analysis, ref, name):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    has_l1 = (out / f"{t['match_id']}.html").exists()
    path = out / f"{t['match_id']}-rounds.html"
    path.write_text(render_rounds(t, analysis, ref, name, has_l1), encoding="utf-8")
    last_board = next((r["board"] for r in reversed(t["rounds"]) if r["board"]), [])
    _merge_entry(out, t["match_id"], {
        "when": (t.get("started_at") or 0) * 1000, "placement": t["placement"],
        "comp": _carry(last_board, name), "rounds": True,
        "rounds_top": analysis["findings"][0]["title"] if analysis["findings"] else ""},
        keep=("when", "comp"))
    return path


def write_across(out_dir, summary):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "across.json").write_text(json.dumps(summary), encoding="utf-8")
