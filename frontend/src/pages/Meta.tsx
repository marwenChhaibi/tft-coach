import { type ReactNode, useEffect, useMemo, useState } from "react";
import { useApi } from "../api/client";
import { normalizeMeta, stageX } from "../api/meta";
import { lobbyStatus, normalizeLobby } from "../api/lobby";
import type { Lobby, LobbyComp, Meta, MetaComp, MetaItem, MetaItemHolder, MetaOpener, MetaSource, MetaStats, MetaUnit } from "../api/types";
import { Async, Card, DataTable, Empty, ItemIcon, ItemRow, Page, Tabs, TraitChips, UnitAvatar, UnitName } from "../components/ui";
import { fmtDay, fmtPct, fmtPlace } from "../format";
import { Moved, useTab } from "../state/routes";
import { useSet } from "../state/set";
import { CarryCards } from "./Improve";
import { GlobalView } from "./Stats";

const TABS: { value: "comps" | "everyone"; label: string }[] = [
  { value: "comps", label: "Strong players" },
  { value: "everyone", label: "Everyone, by rank" },
];

/** What to play now. The two lists come from different sources, so they are never added together. */
export function MetaPage() {
  const { tab, choose, params } = useTab(TABS);
  const { path } = useSet();
  // Open / crowded in your lobbies: optional, the page works without it.
  const lobbyRaw = useApi<Record<string, unknown>>(path("/api/lobby"));
  const lobby = useMemo(() => (lobbyRaw.data ? normalizeLobby(lobbyRaw.data) : undefined), [lobbyRaw.data]);
  if (params.get("tab") === "openers") return <Moved to="/meta/boards" tab="openers" />;
  if (params.get("tab") === "items") return <Moved to="/meta/units" tab="holders" />;
  return (
    <Page title="Comps" sub="What to play now. Open a comp for its board, items and level plan.">
      <Tabs label="Show" value={tab} onChange={choose} options={TABS} />
      {tab === "comps" ? (
        <>
          <MetaData>{(m) => <MetaView meta={m} focus={params.get("comp")} lobby={lobby} />}</MetaData>
          <Fold title="Top players' winning boards, by carry"><CarryCards /></Fold>
        </>
      ) : <GlobalView show="comps" />}
    </Page>
  );
}

/** Closed until asked for; its content is only loaded then. */
function Fold({ title, children }: { title: string; children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <details className="fold" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>{title}</summary>
      {open && children}
    </details>
  );
}

/** Loads what strong players play in the chosen set, and says where it comes from. */
export function MetaData({ children }: { children: (m: Meta) => ReactNode }) {
  const { path } = useSet();
  const raw = useApi<Record<string, unknown>>(path("/api/meta"));
  const meta = useMemo(() => (raw.data ? normalizeMeta(raw.data) : undefined), [raw.data]);
  return (
    <Async state={{ ...raw, data: meta }}>
      {(m) => <div className="page"><Sources sources={m.sources} />{children(m)}</div>}
    </Async>
  );
}

function Sources({ sources }: { sources: MetaSource[] }) {
  if (!sources.length) return null;
  return (
    <p className="meta-sources muted small">
      From{" "}
      {sources.map((s, i) => {
        const bits = [s.games != null ? `${s.games.toLocaleString("en-GB")} games` : null,
          s.patch ? `patch ${s.patch}` : null, s.fetched_at != null ? `read ${fmtDay(s.fetched_at)}` : null].filter(Boolean);
        return (
          <span key={s.name}>
            {i > 0 && (i === sources.length - 1 ? " and " : ", ")}
            {s.name}{bits.length ? ` (${bits.join(", ")})` : ""}
          </span>
        );
      })}.
    </p>
  );
}

const byAvg = <T extends { avg_place: number | null }>(a: T, b: T) => (a.avg_place ?? 9) - (b.avg_place ?? 9);

/** Their stats and yours, side by side; your average is green when it beats theirs. */
function VsYou({ them, yours, themLabel = "Strong players" }: { them: MetaStats; yours?: MetaStats | null; themLabel?: string }) {
  const better = yours?.avg_place != null && them.avg_place != null ? yours.avg_place <= them.avg_place : null;
  return (
    <dl className="vs">
      <div>
        <dt>{themLabel}</dt>
        <dd><strong>{fmtPlace(them.avg_place)}</strong> avg · {fmtPct(them.top4_rate)} top 4 · {them.games.toLocaleString("en-GB")} games</dd>
      </div>
      <div className={yours ? "yours" : "yours none"}>
        <dt>You</dt>
        <dd>
          {yours?.games ? (
            <><strong>{fmtPlace(yours.avg_place)}</strong> avg
              {yours.top4_rate != null && <> · {fmtPct(yours.top4_rate)} top 4</>} · {yours.games} {yours.games === 1 ? "game" : "games"}</>
          ) : "Not played yet"}
          {better != null && yours?.games ? (
            <span className={`delta ${better ? "good" : "bad"}`}>
              <span aria-hidden="true">{better ? "▲" : "▼"}</span> {Math.abs((them.avg_place ?? 0) - (yours.avg_place ?? 0)).toFixed(2)} places {better ? "better" : "worse"} than theirs
            </span>
          ) : null}
        </dd>
      </div>
    </dl>
  );
}

/** A unit with its stars, and its items underneath, like on a board. */
function BoardSlot({ u, size = 40, share = false }: { u: MetaUnit; size?: number; share?: boolean }) {
  return (
    <figure className="slot" title={u.name}>
      <UnitAvatar name={u.name} icon={u.icon} cost={u.cost} stars={u.stars} size={size} />
      {!!u.items?.length && <ItemRow items={u.items} size={Math.round(size * 0.4)} />}
      <figcaption>{u.name}{share && u.share != null && <small className="slot-share">{fmtPct(u.share)}</small>}</figcaption>
    </figure>
  );
}

// ---- Comps ----

type Filter = "all" | "mine" | "new";

export function MetaView({ meta, focus, lobby }: { meta: Meta; focus?: string | null; lobby?: Lobby }) {
  const [filter, setFilter] = useState<Filter>("all");
  const played = (c: MetaComp) => (c.yours?.games ?? 0) > 0;
  const comps = [...meta.comps].sort((a, b) => byAvg(a.stats, b.stats))
    .filter((c) => filter === "all" || (filter === "mine" ? played(c) : !played(c)));
  if (!meta.comps.length) return <Empty>No meta comps for this set yet.</Empty>;
  return (
    <>
      <div className="filters">
        <Tabs label="Comps" value={filter} onChange={setFilter} options={[
          { value: "all", label: `All · ${meta.comps.length}` },
          { value: "mine", label: `You play · ${meta.comps.filter(played).length}` },
          { value: "new", label: `New to you · ${meta.comps.filter((c) => !played(c)).length}` },
        ]} />
        <span className="muted small">Best average place first</span>
      </div>
      {comps.length ? (
        <ol className="meta-comps">
          {comps.map((c, i) => <CompCard key={c.key} c={c} rank={i + 1} focused={focus === c.key} spot={lobbyStatus(lobby, c.carry.id)} />)}
        </ol>
      ) : <Card><Empty>{filter === "mine" ? "You have not played any of these comps yet." : "You have played every one of these comps."}</Empty></Card>}
    </>
  );
}

/** One line to compare comps by; the board, items and level plan open underneath. */
function CompCard({ c, rank, focused, spot }: { c: MetaComp; rank: number; focused: boolean; spot?: LobbyComp | null }) {
  const ref = useScrollTo(focused);
  const [open, setOpen] = useState(focused);
  useEffect(() => { if (focused) setOpen(true); }, [focused]);
  return (
    <li ref={ref} className={`card meta-comp${focused ? " focused" : ""}${open ? " open" : ""}`} aria-labelledby={`mc-${c.key}`}>
      <div className="meta-comp-head">
        <span className="meta-comp-rank muted">{rank}</span>
        <UnitAvatar name={c.carry.name} icon={c.carry.icon} cost={c.carry.cost} stars={c.carry.stars} size={44} />
        <div className="meta-comp-title">
          <h2 id={`mc-${c.key}`}><button type="button" aria-expanded={open} onClick={() => setOpen(!open)}>{c.name}</button></h2>
          <div className="meta-comp-tags">
            <TraitChips traits={c.traits} max={open ? 5 : 3} />
            {spot?.status && (
              <span className={`badge ${spot.status}`}>{spot.status === "open" ? "Open in your lobbies" : "Crowded in your lobbies"}</span>
            )}
          </div>
        </div>
        {!open && !!c.core_units.length && (
          <div className="meta-comp-core">{c.core_units.slice(0, 8).map((u) => <UnitAvatar key={u.id} name={u.name} icon={u.icon} cost={u.cost} size={30} />)}</div>
        )}
        <dl className="meta-comp-nums">
          <div><dt>Avg place</dt><dd>{fmtPlace(c.stats.avg_place)}</dd></div>
          <div><dt>Top 4</dt><dd>{fmtPct(c.stats.top4_rate)}</dd></div>
          <div className="you"><dt>Your avg</dt><dd>{c.yours?.games ? fmtPlace(c.yours.avg_place) : "–"}</dd></div>
        </dl>
        <span className="chevron" aria-hidden="true" />
      </div>
      {open && <CompDetail c={c} spot={spot} />}
    </li>
  );
}

function CompDetail({ c, spot }: { c: MetaComp; spot?: LobbyComp | null }) {
  return (
    <div className="meta-comp-detail">
      <p className="muted small">
        Carry {c.carry.name}{c.play_rate != null && <> · in {fmtPct(c.play_rate)} of their games</>}
        {spot?.status && <> · {spot.lobby_games} {spot.lobby_games === 1 ? "player" : "players"} on it in your lobbies ({fmtPct(spot.lobby_play_rate, 1)} of the other boards)</>}
      </p>
      <VsYou them={c.stats} yours={c.yours} />
      {!!c.core_units.length && (
        <section>
          <h3>Core units</h3>
          <div className="slots">{c.core_units.map((u) => <BoardSlot key={u.id} u={u} size={36} />)}</div>
        </section>
      )}
      <section>
        <h3>Build on {c.carry.name}</h3>
        {c.carry_items.length ? (
          <ol className="item-sets">
            {[...c.carry_items].slice(0, 3).map((s, i) => (
              <li key={i}>
                <ItemRow items={s.items} size={26} />
                <span className="small"><strong>{fmtPlace(s.avg_place)}</strong> avg{s.top4_rate != null && <> · {fmtPct(s.top4_rate)} top 4</>} · <span className="muted">{s.games.toLocaleString("en-GB")} {s.games === 1 ? "game" : "games"}</span></span>
              </li>
            ))}
          </ol>
        ) : <p className="muted small">No item data yet.</p>}
        {!!c.diamond_items?.length && (
          <p className="diamond-build small"><span className="muted">Most built in Diamond+:</span> <ItemRow items={c.diamond_items} size={20} /></p>
        )}
        {!!c.other_items?.length && (
          <ul className="other-items">
            {c.other_items.map((o) => (
              <li key={o.unit.id}><UnitName id={o.unit.id} name={o.unit.name} cost={o.unit.cost} icon={o.unit.icon} /> <ItemRow items={o.items} size={20} /></li>
            ))}
          </ul>
        )}
      </section>
      <section>
        <h3>When to level</h3>
        <LevelTimeline timing={c.level_timing} rolldown={c.rolldown_round} rolldownLevel={c.rolldown_level} reached={c.level_reached} />
      </section>
      {!!c.guide.length && (
        <section>
          <h3>How to play it</h3>
          <ul className="guide">{c.guide.map((g) => <li key={g}>{g}</li>)}</ul>
        </section>
      )}
    </div>
  );
}

function useScrollTo(on: boolean) {
  const [el, setEl] = useState<HTMLLIElement | null>(null);
  useEffect(() => { if (on && el?.scrollIntoView) el.scrollIntoView({ block: "start" }); }, [on, el]);
  return setEl;
}

const AXIS = ["2-1", "3-1", "4-1", "5-1"];
const pctWord = (x: number) => `${Math.round(x * 100)}%`;

/** Stage axis from 2-1, with the round each level is reached above it and the roll-down below. */
export function LevelTimeline({ timing, rolldown, rolldownLevel, reached = {} }: {
  timing: Record<string, string | null>; rolldown?: string | null; rolldownLevel?: number | null; reached?: Record<string, number>;
}) {
  const levels = Object.entries(timing)
    .map(([lvl, round]) => ({ lvl, round, x: stageX(round) }))
    .filter((l): l is { lvl: string; round: string; x: number } => l.x != null)
    .sort((a, b) => a.x - b.x);
  // Levels taken on the same round share one marker, so none hides another.
  const groups = levels.reduce<{ round: string; x: number; lvls: string[] }[]>((acc, l) => {
    const g = acc.find((a) => a.round === l.round);
    if (g) g.lvls.push(l.lvl); else acc.push({ round: l.round, x: l.x, lvls: [l.lvl] });
    return acc;
  }, []);
  const rx = stageX(rolldown);
  const end = Math.max(5, ...levels.map((l) => Math.ceil(l.x)), rx != null ? Math.ceil(rx) : 5);
  const ticks = end > 5 ? [...AXIS, ...Array.from({ length: end - 5 }, (_, i) => `${6 + i}-1`)] : AXIS;
  const pos = (x: number) => `${((x - 2) / (end - 2)) * 100}%`;
  const roll = rolldown ? `roll down at ${rolldown}${rolldownLevel ? ` on level ${rolldownLevel}` : ""}` : null;
  const said = [
    ...levels.map((l) => `level ${l.lvl} at ${l.round}`),
    ...Object.entries(timing).filter(([, r]) => r == null).map(([lvl]) => `no level ${lvl}`),
    ...(roll ? [roll] : []),
  ].join(", ");
  // Levels most games do not reach are drawn hollow, and the share is said under the axis.
  const rare = Object.entries(reached).filter(([, v]) => v < 0.5).sort(([a], [b]) => Number(a) - Number(b));
  if (!levels.length && rx == null) return <p className="muted small">No level timing yet.</p>;
  return (
    <>
      <div className="timeline" role="img" aria-label={said[0].toUpperCase() + said.slice(1)}>
        <div className="tl-track">
          {groups.map((g) => (
            <span key={g.round} className="tl-level" style={{ left: pos(g.x) }}>
              <span className="tl-dots">
                {g.lvls.map((lvl) => (
                  <b key={lvl} className={(reached[lvl] ?? 1) < 0.5 ? "rare" : undefined}
                    title={`Level ${lvl} at ${g.round}${reached[lvl] != null ? `, reached in ${pctWord(reached[lvl])} of games` : ""}`}>{lvl}</b>
                ))}
              </span>
              <small>{g.round}</small>
            </span>
          ))}
          {rx != null && (
            <span className="tl-roll" style={{ left: pos(rx) }} title={roll![0].toUpperCase() + roll!.slice(1)}>
              <small>roll {rolldown}{rolldownLevel ? ` · lvl ${rolldownLevel}` : ""}</small>
            </span>
          )}
          <span className="tl-axis" />
          {ticks.map((t) => <span key={t} className="tl-tick" style={{ left: pos(stageX(t)!) }}>{t}</span>)}
        </div>
      </div>
      {!!rare.length && (
        <p className="muted small tl-note">
          {rare.map(([lvl, v]) => `Level ${lvl} in only ${pctWord(v)} of games`).join(" · ")}
        </p>
      )}
    </>
  );
}

// ---- Openers ----

export function Openers({ starters, openers }: { starters: MetaOpener[]; openers: MetaOpener[] }) {
  if (!starters.length && !openers.length) return <Empty>No openers for this set yet.</Empty>;
  return (
    <>
      {!!starters.length && (
        <section aria-labelledby="starters-h">
          <h2 className="section" id="starters-h">Start around one unit</h2>
          <p className="muted small meta-note">Boards at 2-1 grouped by their strongest unit, best average place first. The % under a partner is how often it stood next to it.</p>
          <OpenerCards list={starters} lead />
        </section>
      )}
      {!!openers.length && (
        <section aria-labelledby="openers-h">
          <h2 className="section" id="openers-h">Exact openers</h2>
          <p className="muted small meta-note">The three strongest units on the board at 2-1, best average place first.</p>
          <OpenerCards list={openers} />
        </section>
      )}
    </>
  );
}

/** The best six; the rest on request. */
const FIRST = 6;

function OpenerCards({ list, lead = false }: { list: MetaOpener[]; lead?: boolean }) {
  const [all, setAll] = useState(false);
  const sorted = [...list].sort(byAvg);
  return (
    <>
    <ol className="opener-cards">
      {(all ? sorted : sorted.slice(0, FIRST)).map((o, i) => (
        <li key={o.key ?? o.units.map((u) => u.id).join("+")} className={`card opener${o.yours?.games ? " played" : ""}`}>
          <div className="opener-head">
            <span className="muted small">#{i + 1}{lead && o.units[0] ? ` · ${o.units[0].name}` : ""}</span>
            {o.yours?.games ? <span className="you-pill">you: {o.yours.games} {o.yours.games === 1 ? "game" : "games"}, {fmtPlace(o.yours.avg_place)}</span> : null}
          </div>
          <div className="slots">{o.units.map((u, k) => <BoardSlot key={`${u.id}${k}`} u={u} size={48} share={lead && k > 0} />)}</div>
          <p className="small opener-stats">
            <strong>{fmtPlace(o.avg_place)}</strong> avg{o.top4_rate != null && <> · {fmtPct(o.top4_rate)} top 4</>} · <span className="muted">{o.games.toLocaleString("en-GB")} games</span>
          </p>
          {(!!o.first_items?.length || o.win_streak_rate != null) && (
            <dl className="opener-more small">
              {!!o.first_items?.length && (
                <div><dt>First item</dt><dd>{o.first_items.slice(0, 2).map((f) => (
                  <span key={f.item.id} className="unit-name"><ItemIcon name={f.item.name} icon={f.item.icon} size={18} /> {f.item.name}{f.round ? ` by ${f.round}` : ""}</span>
                ))}</dd></div>
              )}
              {o.win_streak_rate != null && <div><dt>Win streak</dt><dd>{fmtPct(o.win_streak_rate)} of games</dd></div>}
            </dl>
          )}
        </li>
      ))}
    </ol>
    {!all && sorted.length > FIRST && <button type="button" className="more" onClick={() => setAll(true)}>Show all {sorted.length}</button>}
    </>
  );
}

// ---- Item lookup ----

export function ItemLookup({ items }: { items: MetaItem[] }) {
  const hasComponents = items.some((i) => i.component);
  const [kind, setKind] = useState<"full" | "component">("full");
  const [q, setQ] = useState("");
  const shown = items.filter((i) => (!hasComponents || (kind === "component") === !!i.component))
    .filter((i) => i.name.toLowerCase().includes(q.trim().toLowerCase()))
    .sort((a, b) => a.name.localeCompare(b.name));
  const [picked, setPicked] = useState<string | null>(null);
  const item = items.find((i) => i.id === picked) ?? shown[0];
  if (!items.length) return <Empty>No item data for this set yet.</Empty>;
  const top4 = item?.holders.some((h) => h.top4_rate != null);
  return (
    <div className="grid-2 lookup">
      <Card title="Pick an item">
        <div className="filters">
          {hasComponents && <Tabs label="Kind" value={kind} onChange={setKind} options={[
            { value: "full", label: "Finished" }, { value: "component", label: "Components" },
          ]} />}
          <label className="field search">
            <span className="sr-only">Search items</span>
            <input type="search" placeholder="Search items" value={q} onChange={(e) => setQ(e.target.value)} />
          </label>
        </div>
        {shown.length ? (
          <ul className="item-picker" aria-label="Items">
            {shown.map((i) => (
              <li key={i.id}>
                <button type="button" aria-label={i.name} aria-pressed={item?.id === i.id} onClick={() => setPicked(i.id)}>
                  <ItemIcon name={i.name} icon={i.icon} size={28} /><span>{i.name}</span>
                </button>
              </li>
            ))}
          </ul>
        ) : <Empty>No item matches “{q}”.</Empty>}
      </Card>
      {item && (
        <Card title={<span className="unit-name"><ItemIcon name={item.name} icon={item.icon} size={26} /> Who holds {item.name} best</span>}
          sub="Strong players' final boards with the item on that unit, best average place first">
          <ItemFacts item={item} />
          {item.holders.length ? (
            <DataTable dense rowKey={(h) => h.unit.id} rows={[...item.holders].sort(byAvg)} caption={`Best holders of ${item.name}`}
              initialSort={{ key: "avg", dir: "asc" }}
              columns={[
                { key: "unit", label: "Unit", sort: (h) => h.unit.name, render: (h) => <UnitName id={h.unit.id} name={h.unit.name} cost={h.unit.cost} icon={h.unit.icon} /> },
                { key: "avg", label: "Avg", title: "Average place", numeric: true, sort: (h) => h.avg_place, render: (h) => fmtPlace(h.avg_place) },
                ...(top4 ? [{ key: "top4", label: "Top 4", numeric: true, sort: (h: MetaItemHolder) => h.top4_rate, render: (h: MetaItemHolder) => fmtPct(h.top4_rate) }] : []),
                { key: "games", label: "Games", numeric: true, sort: (h) => h.games, render: (h) => h.games.toLocaleString("en-GB") },
              ]} />
          ) : <Empty>No unit has held it in enough games yet.</Empty>}
        </Card>
      )}
    </div>
  );
}

function ItemFacts({ item }: { item: MetaItem }) {
  const facts = [
    item.stats && { k: "Strong players", v: <><strong>{fmtPlace(item.stats.avg_place)}</strong> avg · {item.stats.games.toLocaleString("en-GB")} games</> },
    item.diamond && { k: "Diamond+", v: <><strong>{fmtPlace(item.diamond.avg_place)}</strong> avg{item.diamond.top4_rate != null && <> · {fmtPct(item.diamond.top4_rate)} top 4</>} · {item.diamond.games.toLocaleString("en-GB")} games</> },
    item.first_slam_rate != null && { k: "First item", v: <>in {fmtPct(item.first_slam_rate)} of games</> },
  ].filter(Boolean) as { k: string; v: ReactNode }[];
  if (!facts.length) return null;
  return <dl className="item-facts small">{facts.map((f) => <div key={f.k}><dt>{f.k}</dt><dd><span>{f.v}</span></dd></div>)}</dl>;
}
