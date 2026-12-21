import { useState } from "react";
import { useApi } from "../api/client";
import type { Challengers, Gap, RoundAvg, Rolldowns } from "../api/types";
import { LineChart } from "../charts/LineChart";
import { Legend } from "../charts/RowCharts";
import { Async, Card, DataTable, Empty, StatTile, UnitName } from "../components/ui";
import { fmtDay, fmtNum, fmtPct, fmtPlace, prettyId } from "../format";
import { useSet } from "../state/set";

const KEY_ROUNDS = ["2-1", "2-5", "3-2", "3-5", "4-1", "4-2", "4-5", "5-1", "5-5", "6-1"];
const YOU = "var(--c1)";
const THEM = "var(--c2)";

const METRICS: { key: keyof RoundAvg; label: string; dp: number; domain?: [number, number] }[] = [
  { key: "level", label: "Level", dp: 1 },
  { key: "gold", label: "Gold going into the fight", dp: 0 },
  { key: "rolls", label: "Rerolls so far", dp: 0 },
  { key: "twos", label: "2-star units on board", dp: 1 },
  { key: "hp", label: "Health", dp: 0, domain: [0, 100] },
];

export function ChallengersPage() {
  const { path } = useSet();
  const s = useApi<Challengers>(path("/api/challengers"));
  return (
    <div className="page">
      <div className="page-head">
        <h1>You vs challengers</h1>
        <p className="sub">Your games against top-4 finishes of Challenger players, round by round.</p>
      </div>
      <Async state={s}>{(c) => (c.games ? <View c={c} /> : (
        <Card><Empty>No challenger games fetched yet. Run the coach's challengers step, then come back.</Empty></Card>
      ))}</Async>
    </div>
  );
}

function View({ c }: { c: Challengers }) {
  const comps = c.comps ?? [];
  const [carry, setCarry] = useState(comps[0]?.carry ?? "");
  const comp = comps.find((x) => x.carry === carry) ?? comps[0];
  return (
    <>
      <div className="tiles">
        <StatTile hero label="Biggest gap" value={c.gaps[0] ? c.gaps[0].round : "None"} sub={c.gaps[0] ? metricName(c.gaps[0].key) : "you match their pace"} />
        <StatTile label="Your games compared" value={c.mine} sub={c.set != null ? `Set ${c.set}` : undefined} />
        <StatTile label="Challenger top-4 games" value={c.top4} sub={`of ${c.games} games · ${c.players} players`} />
        <StatTile label="Fetched" value={c.fetched_at ? fmtDay(c.fetched_at) : "—"} sub={`their average place ${fmtPlace(c.avg_place)}`} />
      </div>
      <Card title="Where you fall behind" sub="The largest gaps at the key rounds">
        <Gaps gaps={c.gaps} />
      </Card>
      <Compare title="All your games" sub={`${c.mine} of your games against ${c.top4} challenger top-4 games`} yours={c.yours} theirs={c.theirs} />
      <Card title="When the big roll-down happens" sub="Round and level of each game's biggest reroll round (5+ rerolls)">
        <Legend items={[{ label: "You", color: YOU }, { label: "Challenger top 4", color: THEM }]} />
        <RollCompare yours={c.roll_yours} theirs={c.roll_theirs} />
      </Card>
      <Card title="On your own comps" sub="Each carry you played 3+ times, against challengers on the same carry"
        actions={comps.length > 1 ? (
          <label className="field">
            <span>Carry</span>
            <select value={comp?.carry} onChange={(e) => setCarry(e.target.value)}>
              {comps.map((x) => <option key={x.carry} value={x.carry}>{x.carry_name ?? prettyId(x.carry)} · {x.mine} games</option>)}
            </select>
          </label>
        ) : undefined}>
        {comp ? (
          <>
            <p className="lead">
              <strong>{comp.carry_name ?? prettyId(comp.carry)}</strong>: {comp.mine} of your games (average place {fmtPlace(comp.your_place)})
              against {comp.theirs} challenger top-4 games.
            </p>
            <Gaps gaps={comp.gaps} />
            <Compare bare yours={comp.yours_rounds} theirs={comp.theirs_rounds} />
          </>
        ) : <Empty>No carry with 3+ of your games and enough challenger games yet.</Empty>}
        {!!c.comps_thin?.length && (
          <div className="thin">
            <h3>Not enough challenger games yet</h3>
            <ul>
              {c.comps_thin.map(([id, mine, theirs, name, icon]) => (
                <li key={id}><UnitName id={id} name={name} icon={icon ?? null} />: {mine} of yours, {theirs} of theirs (10 needed)</li>
              ))}
            </ul>
          </div>
        )}
      </Card>
    </>
  );
}

function metricName(key: string) {
  return { level: "level", gold: "gold", rolls: "rerolls", twos: "2-star units", hp: "health" }[key] ?? key;
}

function Gaps({ gaps }: { gaps: Gap[] }) {
  if (!gaps.length) return <Empty>No gap big enough to call out.</Empty>;
  return (
    <ul className="gaps">
      {gaps.map((g, i) => (
        <li key={i}>
          <span className="gap-round">{g.round}</span>
          <span>{g.text}</span>
        </li>
      ))}
    </ul>
  );
}

function Compare({ title, sub, yours, theirs, bare }: {
  title?: string; sub?: string; yours: Record<string, RoundAvg>; theirs: Record<string, RoundAvg>; bare?: boolean;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);
  const rounds = KEY_ROUNDS.filter((r) => yours[r] || theirs[r]);
  const body = !rounds.length ? <Empty>No key rounds to compare.</Empty> : asTable ? (
    <DataTable dense rowKey={(r) => r} rows={rounds} caption="You vs challengers by round"
      columns={[
        { key: "round", label: "Round", render: (r) => r },
        ...METRICS.flatMap((m) => [
          { key: `y${m.key}`, label: `${shortName(m.key)} you`, numeric: true, render: (r: string) => fmtNum(yours[r]?.[m.key] as number | null, m.dp) },
          { key: `t${m.key}`, label: "them", numeric: true, render: (r: string) => fmtNum(theirs[r]?.[m.key] as number | null, m.dp) },
        ]),
      ]} />
  ) : (
    <>
      <Legend items={[{ label: "You", color: YOU }, { label: "Challenger top 4", color: THEM }]} />
      <div className="multiples five">
        {METRICS.map((m) => (
          <figure key={m.key}>
            <figcaption>{m.label}</figcaption>
            <LineChart labels={rounds} height={160} hover={hover} onHover={setHover} markers
              ariaLabel={`${m.label}: you vs challengers`} domain={m.domain} include={m.key === "hp" ? [] : [0]}
              fmt={(v) => v.toFixed(m.dp)} tipTitle={(i) => `Round ${rounds[i]}`}
              series={[
                { key: "you", label: "You", color: YOU, values: rounds.map((r) => (yours[r]?.[m.key] as number | null) ?? null) },
                { key: "them", label: "Challenger top 4", color: THEM, values: rounds.map((r) => (theirs[r]?.[m.key] as number | null) ?? null) },
              ]} />
          </figure>
        ))}
      </div>
    </>
  );
  const toggle = (
    <div className="seg" role="group" aria-label="View">
      <button type="button" aria-pressed={!asTable} onClick={() => setAsTable(false)}>Chart</button>
      <button type="button" aria-pressed={asTable} onClick={() => setAsTable(true)}>Table</button>
    </div>
  );
  if (bare) return <div className="compare-bare"><div className="right">{toggle}</div>{body}</div>;
  return <Card title={title} sub={sub} actions={toggle}>{body}</Card>;
}

const shortName = (k: keyof RoundAvg) => ({ level: "Lvl", gold: "Gold", rolls: "Rolls", twos: "2★", hp: "HP", n: "n" }[k]);

function RollCompare({ yours, theirs }: { yours: Rolldowns; theirs: Rolldowns }) {
  const keys = new Map<string, { round: string; level: number | null }>();
  for (const r of [...theirs.rows, ...yours.rows]) keys.set(`${r.round}|${r.level}`, r);
  const find = (d: Rolldowns, k: string) => d.rows.find((r) => `${r.round}|${r.level}` === k);
  const rows = [...keys.entries()].map(([k, r]) => ({ k, label: `${r.round} at level ${r.level ?? "?"}`, you: find(yours, k), them: find(theirs, k) }));
  rows.push({ k: "none", label: "No big roll-down", you: { round: "", level: null, share: yours.none, rolls: null }, them: { round: "", level: null, share: theirs.none, rolls: null } });
  const max = Math.max(0.01, ...rows.flatMap((r) => [r.you?.share ?? 0, r.them?.share ?? 0]));
  return (
    <div className="pairs">
      {rows.map((r) => (
        <div className="pair" key={r.k}>
          <span className="dots-label">{r.label}</span>
          <div className="pair-bars">
            {([["You", YOU, r.you], ["Challenger top 4", THEM, r.them]] as const).map(([who, color, d]) => (
              <div className="pair-bar" key={who} title={`${who}: ${fmtPct(d?.share ?? 0)}${d?.rolls ? ` · ${d.rolls.toFixed(0)} rerolls` : ""}`}>
                <span className="bar" style={{ width: `${((d?.share ?? 0) / max) * 100}%`, background: color }} />
                <span className="bar-value">{fmtPct(d?.share ?? 0)}{d?.rolls ? <span className="muted"> · {d.rolls.toFixed(0)} rolls</span> : null}</span>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}
