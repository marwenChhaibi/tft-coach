import { useApi } from "../api/client";
import type { CompStat, GameRow, Summary, UnitStat } from "../api/types";
import { ColumnChart } from "../charts/ColumnChart";
import { LineChart } from "../charts/LineChart";
import { Legend } from "../charts/RowCharts";
import { Async, Card, ChartCard, DataTable, Empty, PlaceBadge, StatTile, TraitChips, UnitName } from "../components/ui";
import { fmtDateTime, fmtDay, fmtPct, fmtPlace, ordinal } from "../format";
import { QLink, useSet } from "../state/set";

export function Overview() {
  const { path, label } = useSet();
  const summary = useApi<Summary>(path("/api/summary"));
  const games = useApi<GameRow[]>(path("/api/games", { limit: 8 }));
  const comps = useApi<CompStat[]>(path("/api/comps"));
  const units = useApi<UnitStat[]>(path("/api/units"));

  return (
    <div className="page">
      <div className="page-head">
        <h1>Overview</h1>
        <p className="sub">{label}: how your games went.</p>
      </div>
      <Async state={summary}>
        {(s) => (s.games ? <SummaryView s={s} /> : <Empty>No games in this set yet.</Empty>)}
      </Async>
      <div className="grid-2">
        <Card title="Recent games" actions={<QLink className="more-link" to="/games">All games →</QLink>}>
          <Async state={games}>{(g) => <RecentGames games={g} />}</Async>
        </Card>
        <div className="stack-cards">
          <Card title="Best comps" sub="At least 2 games, by average place" actions={<QLink className="more-link" to="/comps">All comps →</QLink>}>
            <Async state={comps}>{(c) => <BestList rows={c.filter((x) => x.games >= 2).map((x) => ({ key: x.comp, name: <UnitName id={x.carry} name={x.comp} icon={x.carry_icon} />, games: x.games, avg: x.avg_place }))} />}</Async>
          </Card>
          <Card title="Best units" sub="At least 3 games, by average place" actions={<QLink className="more-link" to="/units">All units →</QLink>}>
            <Async state={units}>{(u) => <BestList rows={u.filter((x) => x.games >= 3).map((x) => ({ key: x.unit, name: <UnitName id={x.unit} name={x.name} cost={x.cost} icon={x.icon} />, games: x.games, avg: x.avg_place }))} />}</Async>
          </Card>
        </div>
      </div>
    </div>
  );
}

/** The four headline numbers: average place, games, top 4, wins. */
export function SummaryTiles({ s }: { s: Summary }) {
  const places = [1, 2, 3, 4, 5, 6, 7, 8].map((p) => s.placements[String(p)] ?? 0);
  return (
    <div className="tiles">
      <StatTile hero label="Average place" value={fmtPlace(s.avg_place)} sub={`over ${s.games} games · 4.50 is even`} />
      <StatTile label="Games" value={s.games} />
      <StatTile label="Top 4" value={fmtPct(s.top4_rate)} sub={`${places.slice(0, 4).reduce((a, b) => a + b, 0)} games`} />
      <StatTile label="Wins" value={fmtPct(s.win_rate)} sub={`${places[0]} games`} />
    </div>
  );
}

function SummaryView({ s }: { s: Summary }) {
  const places = [1, 2, 3, 4, 5, 6, 7, 8].map((p) => s.placements[String(p)] ?? 0);
  const total = places.reduce((a, b) => a + b, 0) || 1;
  const days = s.by_day.filter((d) => d.avg_place != null);
  return (
    <>
      <SummaryTiles s={s} />
      <div className="grid-2">
        <ChartCard title="Where you finish" sub="Games per final place"
          legend={<Legend items={[{ label: "Top 4", color: "var(--c1)" }, { label: "Bottom 4", color: "var(--neutral)" }]} />}
          table={{
            rowKey: (r) => String(r.p), caption: "Games per place",
            columns: [
              { key: "p", label: "Place", render: (r) => ordinal(r.p) },
              { key: "n", label: "Games", numeric: true, render: (r) => r.n },
              { key: "share", label: "Share", numeric: true, render: (r) => fmtPct(r.n / total) },
            ],
            rows: places.map((n, i) => ({ p: i + 1, n })),
          }}>
          <ColumnChart ariaLabel="Games per final place" height={220} valueLabels
            columns={places.map((n, i) => ({
              label: ordinal(i + 1), value: n, color: i < 4 ? "var(--c1)" : "var(--neutral)",
              tip: [{ color: i < 4 ? "var(--c1)" : "var(--neutral)", label: "Games", value: `${n} (${fmtPct(n / total)})` }],
            }))} />
        </ChartCard>
        <ChartCard title="Average place by day" sub="Lower is better; the axis runs 1st at the top"
          table={{
            rowKey: (r) => r.date, caption: "Average place by day",
            columns: [
              { key: "date", label: "Day", render: (r) => fmtDay(r.date, true), sort: (r) => r.date },
              { key: "games", label: "Games", numeric: true, render: (r) => r.games, sort: (r) => r.games },
              { key: "avg", label: "Avg place", numeric: true, render: (r) => fmtPlace(r.avg_place), sort: (r) => r.avg_place },
            ],
            rows: s.by_day, initialSort: { key: "date", dir: "desc" },
          }}>
          {days.length >= 2 ? (
            <LineChart ariaLabel="Average place by day" height={220} invert domain={[1, 8]} markers
              labels={days.map((d) => fmtDay(d.date))}
              refs={[{ value: 4.5, label: "4.5 even" }]}
              fmt={(v) => v.toFixed(v % 1 ? 2 : 0)}
              tipTitle={(i) => `${fmtDay(days[i].date, true)} · ${days[i].games} game${days[i].games === 1 ? "" : "s"}`}
              series={[{ key: "avg", label: "Average place", color: "var(--c1)", values: days.map((d) => d.avg_place) }]} />
          ) : <Empty>Play on two different days to see a trend.</Empty>}
        </ChartCard>
      </div>
    </>
  );
}

function RecentGames({ games }: { games: GameRow[] }) {
  if (!games.length) return <Empty>No games yet.</Empty>;
  return (
    <ul className="game-list">
      {games.map((g) => (
        <li key={g.match_id}>
          <QLink to={`/games/${encodeURIComponent(g.match_id)}`} className="game-item">
            <PlaceBadge place={g.placement} />
            <span className="game-main">
              <span className="game-title"><UnitName id={g.carry} name={g.carry_name} icon={g.carry_icon} /></span>
              <span className="game-sub">{fmtDateTime(g.ended_at)} · level {g.level_end ?? "—"}</span>
              {g.top_finding && <span className="game-finding">{g.top_finding}</span>}
            </span>
            <span className="game-traits"><TraitChips traits={g.traits} max={3} /></span>
          </QLink>
        </li>
      ))}
    </ul>
  );
}

function BestList({ rows }: { rows: { key: string; name: React.ReactNode; games: number; avg: number | null }[] }) {
  const best = [...rows].sort((a, b) => (a.avg ?? 9) - (b.avg ?? 9)).slice(0, 5);
  if (!best.length) return <Empty>Not enough games yet.</Empty>;
  return (
    <DataTable dense rowKey={(r) => r.key} rows={best}
      columns={[
        { key: "name", label: "Name", render: (r) => r.name },
        { key: "games", label: "Games", numeric: true, render: (r) => r.games },
        { key: "avg", label: "Avg place", numeric: true, render: (r) => fmtPlace(r.avg) },
      ]} />
  );
}
