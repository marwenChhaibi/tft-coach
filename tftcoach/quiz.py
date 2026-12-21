"""L5: practice quiz between games.

Two kinds of questions, both from finished games only:
- moments: a real decision point from your recent recorded games where the coach found a costly
  habit (lose streak, behind on levels, levelled ahead and losing, banked gold, skipped copies).
  The question shows the state at that round; the answer is the coach's rule for that habit, and
  the explanation says what happened and what it cost.
- knowledge: what the challenger ladder does right now (items on a carry, the best carry) and the
  level pace of the top 4 in your lobbies, from the same numbers as the plan page.

`moments()` needs the round timelines (built in `rounds`), so it is saved to moments.json and the
page is rebuilt with the plan.
"""
import datetime as dt
import html
import json
import random
from pathlib import Path

from . import rounds
from .report import _page

MOMENTS = 6          # questions from your games
PER_KEY = 2          # at most this many of one habit
ITEM_QS = 3          # item questions from the winning comps
BEHIND_HP = 10       # a streak question is asked where your HP is this far below the top 4
MIN_COST = 0.05      # a habit cost below this many places a game is not quoted

CHOICES = {
    "streak": ["Keep saving: a lose streak pays gold",
               "Spend now: roll or level to win the next fights",
               "Sell units to reach the next interest step"],
    "streak_late": ["Keep the board, it will turn",
                    "Upgrade now: 2-star the carry, finish its items, or pivot",
                    "Save for the next level first"],
    "levels": ["Stay at this level and save",
               "Level up to the lobby's pace",
               "Roll all your gold at this level"],
    "ahead": ["Buy the next level",
              "Roll for 2-star upgrades at this level",
              "Save for interest"],
    "bank": ["Hold it: more gold, more interest",
             "Spend what is above 50 on a level or rolls before the fight",
             "Sell a unit to get to 70"],
    "passed": ["Skip it and keep the gold for interest",
               "Buy the copy",
               "Reroll the shop instead"],
}
ANSWER = 1           # the right choice is listed second in CHOICES, shuffled on the page


def _round(t, label):
    return next((r for r in t["rounds"] if r["round"] == label), None)


def _state(t, r, ref):
    lv = rounds._my_level(t, r)
    s = f"you are level {lv} with {r['fight_gold'] or 0} gold and {r['hp_start']} HP"
    b = ref.get(r["round"]) or {}
    if b.get("n", 0) >= rounds.MIN_REF:
        hp = f" and {b['hp']:.0f} HP" if b.get("hp") is not None else ""
        s += f". The lobby's top 4 average level {b['level']:.1f}{hp}"
    return s


def _streak_pick(t, labels, ref):
    """From the 3rd loss on, the first round where your HP is BEHIND_HP below the top 4's: the point
    where the rule (spend instead of saving) clearly applies."""
    for label in labels[2:]:
        r, b = _round(t, label), ref.get(label) or {}
        if r and b.get("hp") is not None and b.get("n", 0) >= rounds.MIN_REF \
                and b["hp"] - (r["hp_start"] or 0) >= BEHIND_HP:
            return label
    return None


def _moment(t, f, ref, name):
    key = f["key"]
    if key == "passed":
        hit = rounds.passed_copies(t)
        if not hit:
            return None
        r, missed = hit[0]
        unit = name(next(iter(missed)))
        prompt = (f"Round {r['round']}: {unit} is on your board at 1 star and the shop shows another copy; "
                  + _state(t, r, ref) + ". What do you do?")
        return key, r, prompt
    if key not in CHOICES or not f.get("rounds"):
        return None
    lost = 1
    if key == "streak":
        pick = _streak_pick(t, f["rounds"], ref)
        if pick is None:
            return None
        lost = f["rounds"].index(pick) + 1
    else:
        pick = f["rounds"][0]
    r = _round(t, pick)
    if r is None:
        return None
    lead = {"streak": f"Round {pick}: you have lost {lost} fights in a row; ",
            "levels": f"Round {pick}: ", "ahead": f"Round {pick}: you are losing fights; ",
            "bank": f"Round {pick}: "}[key]
    if key == "streak" and int(pick.split("-")[0]) >= 5:
        key = "streak_late"
    return key, r, lead + _state(t, r, ref) + ". What is the move?"


def moments(games, ref, name, habit_cost=None, k=MOMENTS):
    """Decision points from your newest games, at most one per game and PER_KEY per habit."""
    out, per = [], {}
    for t in sorted(games, key=lambda t: -(t.get("started_at") or 0)):
        if len(out) >= k:
            break
        found = [f for f in (fn(t, ref, name) for fn in rounds.FINDINGS) if f]
        found.sort(key=lambda f: -f["hp"])
        for f in found:
            base = f["key"]
            if per.get(base, 0) >= PER_KEY:
                continue
            m = _moment(t, f, ref, name)
            if not m:
                continue
            key, r, prompt = m
            cost = (habit_cost or {}).get(base)
            why = f["detail"] + (f" Across your games this habit costs about {cost:.2f} places a game."
                                 if cost and cost >= MIN_COST else "")
            when = dt.datetime.fromtimestamp(t.get("started_at") or 0).strftime("%d %b %H:%M")
            out.append({"kind": "moment", "key": key, "match_id": t["match_id"], "round": r["round"],
                        "title": f"Your game of {when}, {f['title'].split(' (')[0].lower()}",
                        "prompt": prompt, "choices": CHOICES[key], "answer": ANSWER, "why": why})
            per[base] = per.get(base, 0) + 1
            break
    return out


def knowledge(p):
    """Questions on the plan page's numbers: items on winning carries, the best carry, level pace."""
    qs = []
    comps = p.get("comps") or []
    firsts = [c["items"][0][0] for c in comps if c["items"]]
    for c in comps[:ITEM_QS]:
        if not c["items"]:
            continue
        mine = {i for i, _ in c["items"]}
        wrong = [i for i in dict.fromkeys(firsts) if i not in mine][:2]
        if len(wrong) < 2:
            continue
        top, share = c["items"][0]
        qs.append({"kind": "knowledge", "title": "Items on a winning carry",
                   "prompt": f"Challenger players on {c['label']}: which item do they build on the carry most?",
                   "choices": [wrong[0], top, wrong[1]], "answer": 1,
                   "why": f"{top} is on {share:.0%} of their {c['label']} boards; then "
                          + ", ".join(f"{i} ({s:.0%})" for i, s in c["items"][1:]) + "."})
    if len(comps) >= 4:
        best = comps[0]
        wrong = comps[-2:]
        qs.append({"kind": "knowledge", "title": "What wins right now",
                   "prompt": "Over the last 14 days of challenger games, which carry placed best?",
                   "choices": [wrong[0]["label"], best["label"], wrong[1]["label"]], "answer": 1,
                   "why": f"{best['label']}: {best['place']:.2f} average over {best['boards']} boards. "
                          + "; ".join(f"{c['label']}: {c['place']:.2f}" for c in wrong) + "."})
    pace = p.get("pace") or {}
    mine = {s: m for s, m, _r, _n in p.get("levels") or []}
    stage = next((s for s in ("4-1", "3-2", "4-2", "5-1") if pace.get(s)), None)
    if stage:
        v = round(pace[stage])
        you = f" You average {mine[stage]:.1f}." if mine.get(stage) else ""
        qs.append({"kind": "knowledge", "title": "Level pace",
                   "prompt": f"At round {stage}, which level are the players who finish top 4 in your lobbies on?",
                   "choices": [f"Level {v - 1}", f"Level {v}", f"Level {v + 1}"], "answer": 1,
                   "why": f"They average {pace[stage]:.1f} at {stage}.{you}"})
    return qs


def _shuffle(q):
    rnd = random.Random(f"{q.get('match_id', '')}{q.get('round', '')}{q['prompt']}")
    order = list(range(len(q["choices"])))
    rnd.shuffle(order)
    return [q["choices"][i] for i in order], order.index(q["answer"])


JS = """<script>
document.querySelectorAll('.q').forEach(q=>{q.querySelectorAll('button').forEach(b=>b.onclick=()=>{
if(q.dataset.done)return;q.dataset.done=1;const ok=b.dataset.i===q.dataset.a;
q.querySelectorAll('button').forEach(x=>{x.disabled=true;if(x.dataset.i===q.dataset.a)x.className='right'});
if(!ok)b.className='wrong';q.querySelector('.why').style.display='block';
const s=document.getElementById('score');s.dataset.n=+s.dataset.n+1;s.dataset.k=+s.dataset.k+(ok?1:0);
s.textContent=s.dataset.k+' of '+s.dataset.n+' right so far';});});
</script>"""

CSS = ("<style>.q button{display:block;width:100%;text-align:left;margin:6px 0 0;padding:8px 10px;"
       "border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink);font:inherit;"
       "cursor:pointer}.q button.right{border-color:var(--good);color:var(--good)}"
       ".q button.wrong{border-color:var(--accent);color:var(--accent)}.why{display:none;margin-top:8px}"
       "</style>")


def render(questions):
    e = html.escape
    body = [CSS, "<h1>Practice quiz</h1><p class='sub'>Decisions from your own recent games and from what the "
                 "challenger ladder plays right now. Pick an answer to see why. "
                 "<span id='score' data-n='0' data-k='0'></span></p>"]
    if not questions:
        body.append("<p>Not enough recorded games yet: play a few with TFTAcademy or MetaTFT running.</p>")
    for n, q in enumerate(questions, 1):
        choices, a = _shuffle(q)
        buttons = "".join(f"<button data-i='{i}'>{e(c)}</button>" for i, c in enumerate(choices))
        body.append(f"<div class='f q' data-a='{a}'><h3>{n}. {e(q['title'])}</h3><p>{e(q['prompt'])}</p>"
                    f"{buttons}<p class='n why'>{e(q['why'])}</p></div>")
    body.append("<p class='note'>Answers for your own games are the coach's rule for that habit, checked against "
                "what it cost you. Rebuilt after each game; nothing here reads a game in progress.</p>"
                "<p class='note'><a href='plan.html'>Before your next game</a> · <a href='index.html'>All games</a></p>")
    return _page("TFT coach – practice quiz", "".join(body) + JS)


def save_moments(out_dir, qs):
    path = Path(out_dir) / "moments.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(qs), encoding="utf-8")


def write(out_dir, p):
    out = Path(out_dir)
    m = out / "moments.json"
    qs = (json.loads(m.read_text(encoding="utf-8")) if m.exists() else []) + knowledge(p)
    path = out / "quiz.html"
    path.write_text(render(qs), encoding="utf-8")
    return path, qs
