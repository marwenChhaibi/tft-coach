import { useApi } from "../api/client";
import type { HabitGap, HabitMiss, HabitRate, TwoHabits } from "../api/types";
import { fmtDateTime, fmtPct, ordinal } from "../format";
import { QLink } from "../state/set";
import { Card } from "./ui";

const LEVELS = "level-on-time";
const NAMES: Record<string, { title: string; rule: string; part: string }> = {
  [LEVELS]: { title: "Level on time", rule: "6 by 3-2, 7 by 3-7, 8 by 4-2, when 10 gold is left", part: "level" },
  "items-built": { title: "Items built", rule: "at most one loose component at the 3-2 and 4-2 fights", part: "items" },
};
const NOTHING_TO_READ = "the game ended before";

/** Home: the two habits over the first 20 ranked games. Left out when the API does not serve it. */
export function TwoHabitsBlock() {
  const { data } = useApi<TwoHabits>("/api/two-habits");
  return data ? <TwoHabitsCard d={data} /> : null;
}

export function TwoHabitsCard({ d }: { d: TwoHabits }) {
  const last = d.last_game;
  const whole = last && !last.recorded;
  const gaps = whole ? [] : last?.not_counted ?? [];
  const n = d.not_recorded.length;
  return (
    <Card title="Your two habits" sub={`${d.games} of ${d.goal_games} ranked games counted, after each game`}>
      <div className="two-habits">{d.habits.map((h) => <Rate key={h.id} h={h} />)}</div>
      {!last ? <p className="muted small">No ranked game counted yet.</p> : (
        <div className="two-habits-last">
          <h3>
            <QLink to={`/games/${encodeURIComponent(last.match_id)}`}>Last game</QLink>
            <span className="muted small"> {last.placement ? `${ordinal(last.placement)} · ` : ""}{fmtDateTime(last.ended_at)}</span>
          </h3>
          {whole ? <p>Not counted: no recording of this game.</p> : (
            <>
              {last.missed.length > 0 ? <ul>{last.missed.map((m) => <li key={m.habit + m.round}><Miss m={m} /></li>)}</ul>
                : <p>Nothing missed in what was counted.</p>}
              {gaps.length > 0 && <p className="muted small">Not counted: {gaps.map(gap).join(", ")}.</p>}
            </>
          )}
        </div>
      )}
      {d.patch_not_confirmed > 0 && (
        <p className="muted small">Patch not confirmed for {d.patch_not_confirmed} of the counted games.</p>
      )}
      {n > 0 && <p className="muted small">{n} {n === 1 ? "game" : "games"} not counted, no recording.</p>}
      {d.ranked_games.length > 0 && (
        <details className="two-habits-list">
          <summary>{d.ranked_games.length} ranked {d.ranked_games.length === 1 ? "game" : "games"} since the start</summary>
          <ul>{d.ranked_games.map((g) => (
            <li key={g.match_id}>
              {fmtDateTime(g.ended_at)}{g.placement ? ` · ${ordinal(g.placement)}` : ""} · {g.recorded ? "recorded" : <strong>not recorded</strong>}
            </li>
          ))}</ul>
        </details>
      )}
      <p className="muted small">
        {d.checked_until ? `Missing games checked up to ${fmtDateTime(d.checked_until)}, later ones are unknown.`
          : "Missing games not checked: that needs a fresh Riot key."}
      </p>
    </Card>
  );
}

function Rate({ h }: { h: HabitRate }) {
  const name = NAMES[h.id] ?? { title: h.id, rule: "" };
  const rate = h.of ? h.good / h.of : null;
  return (
    <div>
      <div className="two-habits-row"><strong>{name.title}</strong><strong>{rate == null ? "—" : fmtPct(rate)}</strong></div>
      <div className="bar-track two-habits-track" aria-hidden="true">
        <span className="bar" style={{ width: `${(rate ?? 0) * 100}%` }} />
        <span className="two-habits-target" style={{ left: `${h.target * 100}%` }} />
      </div>
      <div className="muted small">{h.of ? `${h.good} of ${h.of} · ` : ""}target {fmtPct(h.target)}</div>
      <div className="muted small">{name.rule}</div>
      {h.reached != null && <div className="small">{verdict(h)}</div>}
    </div>
  );
}

function verdict(h: HabitRate) {
  if (h.reached) return "Target reached";
  const n = h.rolled_for_a_reason;
  return h.short_only_by_rolls ? `Under target, only because of ${n} ${n === 1 ? "roll" : "rolls"} at level 7 with a reason` : "Under target";
}

function Miss({ m }: { m: HabitMiss }) {
  if (m.habit === LEVELS) return <>Not level {m.level} at {m.round}{m.reason && <span className="muted"> ({m.reason})</span>}</>;
  return <>{m.loose} loose components at {m.round}</>;
}

function gap(g: HabitGap) {
  const part = NAMES[g.habit]?.part ?? g.habit;
  return `${part}${g.round ? ` at ${g.round}` : ""} (${g.why === NOTHING_TO_READ ? "game already over" : g.why})`;
}
