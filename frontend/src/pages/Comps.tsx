import { useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "../api/client";
import type { CompStat, NamedStat } from "../api/types";
import { Legend, PlaceDots, StackedRows } from "../charts/RowCharts";
import { Async, Card, DataTable, Empty, IconName, Tabs, TraitChips, UnitName } from "../components/ui";
import { fmtPct, fmtPlace } from "../format";
import { useSet } from "../state/set";

type Tab = "comps" | "traits" | "augments";

interface Row {
  key: string;
  name: string;
  label: ReactNode;
  extra?: ReactNode;
  games: number;
  avg_place: number | null;
  top4_rate: number | null;
  wins: number;
}

export function CompsPage() {
  const [params, setParams] = useSearchParams();
  const tab = (["comps", "traits", "augments"].includes(params.get("tab") ?? "") ? params.get("tab") : "comps") as Tab;
  const choose = (t: Tab) => { const p = new URLSearchParams(params); p.set("tab", t); setParams(p); };
  const { label } = useSet();
  return (
    <div className="page">
      <div className="page-head">
        <h1>Comps, traits & augments</h1>
        <p className="sub">{label}: wins, top 4 and average place for each.</p>
      </div>
      <Tabs label="Group by" value={tab} onChange={choose} options={[
        { value: "comps", label: "Comps" }, { value: "traits", label: "Traits" }, { value: "augments", label: "Augments" },
      ]} />
      {tab === "comps" ? <CompsTab /> : <NamedTab kind={tab} />}
    </div>
  );
}

function CompsTab() {
  const { path } = useSet();
  const s = useApi<CompStat[]>(path("/api/comps"));
  return (
    <Async state={s}>
      {(rows) => <Breakdown noun="comp" rows={rows.map((c) => ({
        key: c.comp, name: c.comp, label: <UnitName id={c.carry} name={c.comp} icon={c.carry_icon} />,
        extra: <TraitChips traits={c.trait_list ?? c.traits} max={3} />,
        games: c.games, avg_place: c.avg_place, top4_rate: c.top4_rate, wins: c.wins,
      }))} />}
    </Async>
  );
}

function NamedTab({ kind }: { kind: "traits" | "augments" }) {
  const { path } = useSet();
  const s = useApi<NamedStat[]>(path(`/api/${kind}`));
  return (
    <Async state={s}>
      {(rows) => rows.length ? (
        <Breakdown noun={kind === "traits" ? "trait" : "augment"} rows={rows.map((t) => ({
          key: t.id, name: t.name, label: <IconName kind={kind === "traits" ? "trait" : "augment"} name={t.name} icon={t.icon} />,
          games: t.games, avg_place: t.avg_place, top4_rate: t.top4_rate, wins: t.wins,
        }))} />
      ) : (
        <Card><Empty>{kind === "augments"
          ? "No augments in this set's games: none of them has an augment recorded, from any source."
          : "No traits recorded for this set."}</Empty></Card>
      )}
    </Async>
  );
}

const SEGMENTS = [
  { label: "Wins", color: "var(--ord-3)" },
  { label: "2nd–4th", color: "var(--ord-2)" },
  { label: "5th–8th", color: "var(--neutral)" },
];

function Breakdown({ rows, noun }: { rows: Row[]; noun: string }) {
  const [min, setMin] = useState(2);
  const charted = rows.filter((r) => r.games >= min);
  const byPlace = [...charted].sort((a, b) => (a.avg_place ?? 9) - (b.avg_place ?? 9));
  const byGames = [...charted].sort((a, b) => b.games - a.games);
  const tip = (r: Row) => [
    { label: "Games", value: String(r.games) },
    { label: "Avg place", value: fmtPlace(r.avg_place) },
    { label: "Top 4", value: fmtPct(r.top4_rate) },
    { label: "Wins", value: String(r.wins) },
  ];
  return (
    <>
      <div className="filters">
        <label className="field">
          <span>Min games</span>
          <select value={min} onChange={(e) => setMin(Number(e.target.value))}>
            {[1, 2, 3, 5, 10].map((n) => <option key={n} value={n}>{n}+</option>)}
          </select>
        </label>
        <span className="muted small">{charted.length} of {rows.length} {noun}s shown in the charts</span>
      </div>
      {charted.length ? (
        <div className="grid-2">
          <Card title="Average place" sub="Best first; the stem runs from the 4.5 even line">
            <PlaceDots ariaLabel={`Average place by ${noun}`}
              rows={byPlace.map((r) => ({ key: r.key, name: r.name, label: r.label, value: r.avg_place, tip: tip(r) }))} />
          </Card>
          <Card title="How the games ended" sub="Most played first; the number is games">
            <Legend items={SEGMENTS} />
            <StackedRows ariaLabel={`Finishes by ${noun}`}
              rows={byGames.map((r) => {
                const top4 = Math.round((r.top4_rate ?? 0) * r.games);
                return {
                  key: r.key, name: r.name, label: r.label, total: r.games,
                  segments: [
                    { ...SEGMENTS[0], value: r.wins },
                    { ...SEGMENTS[1], value: Math.max(0, top4 - r.wins) },
                    { ...SEGMENTS[2], value: Math.max(0, r.games - top4) },
                  ],
                };
              })} />
          </Card>
        </div>
      ) : <Card><Empty>No {noun} has {min}+ games here.</Empty></Card>}
      <Card title={`Every ${noun}`} sub="Click a column to sort">
        <DataTable dense rowKey={(r) => r.key} rows={rows} caption={`${noun}s`} initialSort={{ key: "games", dir: "desc" }}
          columns={[
            { key: "name", label: noun[0].toUpperCase() + noun.slice(1), sort: (r) => r.name, render: (r) => r.label },
            ...(rows.some((r) => r.extra) ? [{ key: "extra", label: "Traits", render: (r: Row) => r.extra }] : []),
            { key: "games", label: "Games", numeric: true, sort: (r) => r.games, render: (r) => r.games },
            { key: "avg", label: "Avg", title: "Average place", numeric: true, sort: (r) => r.avg_place, render: (r) => fmtPlace(r.avg_place) },
            { key: "top4", label: "Top 4", numeric: true, sort: (r) => r.top4_rate, render: (r) => fmtPct(r.top4_rate) },
            { key: "wins", label: "Wins", numeric: true, sort: (r) => r.wins, render: (r) => r.wins },
          ]} />
      </Card>
    </>
  );
}
