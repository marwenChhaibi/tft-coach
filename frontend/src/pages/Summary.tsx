import type { GameRow, Summary } from "../api/types";
import { ColumnChart } from "../charts/ColumnChart";
import { LineChart } from "../charts/LineChart";
import { Legend } from "../charts/RowCharts";
import { ChartCard, Empty, PlaceBadge, StatTile, TraitChips, UnitName } from "../components/ui";
import { fmtDateTime, fmtDay, fmtPct, fmtPlace, ordinal } from "../format";
import { QLink } from "../state/set";

/** The four headline numbers: average place, games, top 4, wins. */
export function SummaryTiles({ s }: { s: Summary }) {
  const places = [1, 2, 3, 4, 5, 6, 7, 8].map((p) => s.placements[String(p)] ?? 0);
  return (
    <div className="tiles">
      <StatTile hero label="Average place" value={fmtPlace(s.avg_place)} sub={`over ${s.games} games · 4.50 is even`} />
      <StatTile label="Games" value={s.games} sub="recorded in the app" />
      <StatTile label="Top 4" value={fmtPct(s.top4_rate)} sub={`${places.slice(0, 4).reduce((a, b) => a + b, 0)} games`} />
      <StatTile label="Wins" value={fmtPct(s.win_rate)} sub={`${places[0]} games`} />
    </div>
  );
}

export function SummaryView({ s }: { s: Summary }) {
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

export function RecentGames({ games }: { games: GameRow[] }) {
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
