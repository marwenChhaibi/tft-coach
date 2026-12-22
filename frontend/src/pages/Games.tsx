import { useMemo, useState } from "react";
import { useApi } from "../api/client";
import type { GameRow, Summary } from "../api/types";
import { Async, Card, DataTable, Empty, Page, PlaceBadge, Tabs, TraitChips, UnitName } from "../components/ui";
import { fmtDateTime, toDate } from "../format";
import { useTab } from "../state/routes";
import { QLink, useSet } from "../state/set";
import { SummaryView } from "./Summary";

type PlaceFilter = "all" | "top4" | "bot4" | "wins";
const TABS: { value: "all" | "trends"; label: string }[] = [
  { value: "all", label: "All games" },
  { value: "trends", label: "Trends" },
];

export function GamesPage() {
  const { label } = useSet();
  const { tab, choose } = useTab(TABS);
  return (
    <Page title="Games" sub={tab === "all" ? `${label}: newest first. Open one for its round-by-round review.` : `${label}: where you finish, and how it moves over time.`}>
      <Tabs label="Show" value={tab} onChange={choose} options={TABS} />
      {tab === "all" ? <AllGames /> : <Trends />}
    </Page>
  );
}

function AllGames() {
  const { path } = useSet();
  const games = useApi<GameRow[]>(path("/api/games"));
  return <Async state={games}>{(g) => <GamesTable games={g} />}</Async>;
}

function Trends() {
  const { path } = useSet();
  const summary = useApi<Summary>(path("/api/summary"));
  return <Async state={summary}>{(s) => (s.games ? <SummaryView s={s} /> : <Empty>No games in this set yet.</Empty>)}</Async>;
}

function GamesTable({ games }: { games: GameRow[] }) {
  const [place, setPlace] = useState<PlaceFilter>("all");
  const [carry, setCarry] = useState("");
  const carries = useMemo(() => [...new Set(games.map((g) => g.carry_name ?? "").filter(Boolean))].sort(), [games]);
  const rows = games.filter((g) =>
    (place === "all" || (place === "top4" && g.placement <= 4) || (place === "bot4" && g.placement > 4) || (place === "wins" && g.placement === 1))
    && (!carry || g.carry_name === carry));
  return (
    <Card>
      <div className="filters">
        <Tabs label="Place" value={place} onChange={setPlace} options={[
          { value: "all", label: "All" }, { value: "top4", label: "Top 4" }, { value: "bot4", label: "Bottom 4" }, { value: "wins", label: "Wins" },
        ]} />
        <label className="field">
          <span>Carry</span>
          <select value={carry} onChange={(e) => setCarry(e.target.value)}>
            <option value="">All carries</option>
            {carries.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
        <span className="muted small">{rows.length} of {games.length} games</span>
      </div>
      <DataTable rowKey={(g) => g.match_id} rows={rows} caption="Games"
        initialSort={{ key: "when", dir: "desc" }}
        columns={[
          { key: "when", label: "When", sort: (g) => toDate(g.ended_at)?.getTime() ?? null,
            render: (g) => <QLink to={`/games/${encodeURIComponent(g.match_id)}`}>{fmtDateTime(g.ended_at)}</QLink> },
          { key: "place", label: "Place", numeric: true, sort: (g) => g.placement, render: (g) => <PlaceBadge place={g.placement} /> },
          { key: "carry", label: "Carry", sort: (g) => g.carry_name ?? g.carry, render: (g) => <UnitName id={g.carry} name={g.carry_name} icon={g.carry_icon} /> },
          { key: "level", label: "Level", numeric: true, wide: true, sort: (g) => g.level_end, render: (g) => g.level_end ?? "—" },
          { key: "traits", label: "Traits", wide: true, render: (g) => <TraitChips traits={g.traits} max={3} /> },
          { key: "finding", label: "Biggest leak", render: (g) => <span className="clamp">{g.top_finding ?? "—"}</span> },
        ]} />
    </Card>
  );
}
