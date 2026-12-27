import { useMemo } from "react";
import { useApi } from "../api/client";
import { normalizeMeta, tryNext } from "../api/meta";
import type { Advice, CompStat, GameRow, MetaComp, Profile, Rank, UnitStat } from "../api/types";
import { AfterGameBlock } from "../components/AfterGame";
import { TwoHabitsBlock } from "../components/TwoHabits";
import { Async, Card, DataTable, Empty, ItemRow, Pic, UnitAvatar, UnitName } from "../components/ui";
import { fmtDateTime, fmtPct, fmtPlace, fmtPlaces, rankName } from "../format";
import { QLink, useSet } from "../state/set";
import { RecentGames, SummaryTiles } from "./Summary";

/** Home: where you stand, your last games, and the one thing to work on. Everything else is one click away. */
export function ProfilePage() {
  const { path } = useSet();
  const p = useApi<Profile>(path("/api/profile"));
  const games = useApi<GameRow[]>(path("/api/games", { limit: 5 }));
  // The meta is optional here: without it (or before the API serves it) the "Try next" card is left out.
  const m = useApi<Record<string, unknown>>(path("/api/meta"));
  const next = useMemo(() => (m.data ? tryNext(normalizeMeta(m.data).comps) : null), [m.data]);
  return (
    <div className="page">
      <Async state={p}>{(x) => (
        <ProfileView p={x} next={next} habits={<><TwoHabitsBlock /><AfterGameBlock /></>}
          recent={<Async state={games}>{(g) => <RecentGames games={g} />}</Async>} />
      )}</Async>
    </div>
  );
}

export function ProfileView({ p, recent, habits, next }: { p: Profile; recent?: React.ReactNode; habits?: React.ReactNode; next?: MetaComp | null }) {
  const [first, ...rest] = p.advice;
  return (
    <>
      <Identity p={p} />
      {p.summary.games ? <SummaryTiles s={p.summary} /> : <Empty>No games in this set yet.</Empty>}
      <div className="grid-2">
        <Card title="Last games" actions={<QLink className="more-link" to="/games">All games →</QLink>}>{recent}</Card>
        <div className="stack-cards">
          {habits}
          <Card title="Work on this" actions={<QLink className="more-link" to="/improve?tab=plan">Your plan →</QLink>}>
            {first ? (
              <>
                <ol className="advice-list"><AdviceItem a={first} n={1} /></ol>
                {rest.length > 0 && (
                  <details className="fold">
                    <summary>{rest.length} more {rest.length === 1 ? "thing" : "things"} that cost you places</summary>
                    <ol className="advice-list" start={2}>{rest.map((a, i) => <AdviceItem key={a.title} a={a} n={i + 2} />)}</ol>
                  </details>
                )}
              </>
            ) : <Empty>No costly habit found in your games yet.</Empty>}
          </Card>
          {next && <TryNext c={next} />}
        </div>
      </div>
    </>
  );
}

/** Your best and worst comps and units side by side. One that is in "What works" is not repeated in "What costs you". */
export function BestAndWorst({ p, label }: { p: Profile; label: string }) {
  return (
    <div className="grid-2">
      <Picks title="What works" sub={`${label}: your best average places (3+ games)`} tone="good" comps={p.best.comps} units={p.best.units} />
      <Picks title="What costs you" sub={`${label}: your worst average places (3+ games)`} tone="bad"
        comps={p.worst.comps.filter((c) => !p.best.comps.some((b) => b.comp === c.comp))}
        units={p.worst.units.filter((u) => !p.best.units.some((b) => b.unit === u.unit))} />
    </div>
  );
}

const TIER_CLASS = /^(IRON|BRONZE|SILVER|GOLD|PLATINUM|EMERALD|DIAMOND|MASTER|GRANDMASTER|CHALLENGER)$/i;

function Identity({ p }: { p: Profile }) {
  const [name, tag] = (p.riot_id ?? "").split("#");
  return (
    <div className="card identity">
      <div className="who">
        {name ? <h1>{name}{tag && <span className="tag">#{tag}</span>}</h1> : <h1>Your profile</h1>}
        <p className="sub">{p.region ?? (name ? "Region unknown" : "Riot id not read yet")}</p>
      </div>
      {p.rank ? <RankBlock r={p.rank} at={p.rank_at} stale={p.rank_stale ? p.rank_checked_at ?? true : null} /> : (
        <div className="rank none">
          <Pic name="?" className="rank-emblem unranked" size={44} label="No rank" />
          <div>
            <div className="rank-name">{p.rank_at ? `Rank not synced since ${fmtDateTime(p.rank_at)}` : "Rank not synced yet"}</div>
            <div className="muted small">{p.rank_error ?? "The rank job has not read it from Riot."}</div>
          </div>
        </div>
      )}
    </div>
  );
}

/** `stale` is set when the last rank check failed after this rank was read. */
function RankBlock({ r, at, stale }: { r: Rank; at: Profile["rank_at"]; stale: number | string | true | null }) {
  const tier = TIER_CLASS.test(r.tier) ? r.tier.toLowerCase() : "unranked";
  const games = r.wins + r.losses;
  return (
    <div className="rank">
      <Pic name={r.tier} className={`rank-emblem ${tier}`} size={44} label={rankName(r.tier, r.division)} />
      <div>
        <div className="rank-name">{rankName(r.tier, r.division)} <span className="lp">{r.lp} LP</span></div>
        <div className="muted small">
          {r.wins}W {r.losses}L · {games} ranked games{at ? ` · as of ${fmtDateTime(at)}` : ""}
        </div>
        {stale != null && <div className="muted small stale">Last check{stale === true ? "" : ` (${fmtDateTime(stale)})`} failed: this rank may be out of date.</div>}
      </div>
    </div>
  );
}

function AdviceItem({ a, n }: { a: Advice; n: number }) {
  const cost = fmtPlaces(a.cost_places);
  return (
    <li className="advice-card">
      <div className="advice-top">
        <span className="num-badge" aria-hidden="true">{n}</span>
        <h3>{a.title}</h3>
      </div>
      <p>{a.text}</p>
      <div className="advice-foot">
        {cost ? <span className="cost-pill" title="Average places this costs you per game">costs ~{cost}</span>
          : <span className="cost-pill none">cost not measured</span>}
        {a.source && <span className="muted small">from {a.source}</span>}
      </div>
    </li>
  );
}

function Picks({ title, sub, tone, comps, units }: {
  title: string; sub: string; tone: "good" | "bad"; comps: CompStat[]; units: UnitStat[];
}) {
  const rows = [
    ...comps.map((c) => ({ key: `c:${c.comp}`, kind: "Comp", label: <UnitName id={c.carry} name={c.comp} icon={c.carry_icon} />, games: c.games, avg: c.avg_place })),
    ...units.map((u) => ({ key: `u:${u.unit}`, kind: "Unit", label: <UnitName id={u.unit} name={u.name} cost={u.cost} icon={u.icon} />, games: u.games, avg: u.avg_place })),
  ];
  return (
    <Card title={title} sub={sub} className={`picks ${tone}`}>
      {rows.length ? (
        <DataTable dense rowKey={(r) => r.key} rows={rows} caption={title}
          columns={[
            { key: "name", label: "Comp or unit", render: (r) => r.label },
            { key: "kind", label: "Kind", wide: true, render: (r) => <span className="muted">{r.kind}</span> },
            { key: "games", label: "Games", numeric: true, render: (r) => r.games },
            { key: "avg", label: "Avg place", numeric: true, render: (r) => <span className={`avg-${tone}`}>{fmtPlace(r.avg)}</span> },
          ]} />
      ) : <Empty>Not enough games yet: needs 3+ games of a comp or unit.</Empty>}
    </Card>
  );
}

/** The best meta comp you have played least: a pointer to its card on the Meta side. */
function TryNext({ c }: { c: MetaComp }) {
  const to = `/meta?tab=comps&comp=${encodeURIComponent(c.key)}`;
  const n = c.yours?.games ?? 0;
  return (
    <div className="card try-next">
      <UnitAvatar name={c.carry.name} icon={c.carry.icon} cost={c.carry.cost} stars={c.carry.stars} size={56} />
      <div className="try-next-body">
        <div className="muted small">Try next</div>
        <h2>{c.name}</h2>
        <p className="small">
          Strong players average <strong>{fmtPlace(c.stats.avg_place)}</strong> with it ({fmtPct(c.stats.top4_rate)} top 4).{" "}
          {n ? `You have played it ${n} ${n === 1 ? "time" : "times"}.` : "You have not played it yet."}
        </p>
        {!!c.carry_items[0]?.items.length && (
          <div className="small try-next-build"><span className="muted">Build on {c.carry.name}:</span> <ItemRow items={c.carry_items[0].items} size={22} /></div>
        )}
      </div>
      <QLink className="more-link" to={to}>See the comp →</QLink>
    </div>
  );
}
