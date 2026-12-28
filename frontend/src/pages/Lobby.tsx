import { useMemo, useState } from "react";
import { NotFound, useApi } from "../api/client";
import { normalizeLobby } from "../api/lobby";
import { BOARDS_NOTE } from "../components/boardsNote";
import type { BeatenBy, BoardSnap, Lobby, LobbyComp, SnapRound } from "../api/types";
import { Legend, PairDots } from "../charts/RowCharts";
import { Scatter } from "../charts/Scatter";
import { Async, Banner, Card, ChartCard, Empty, Tabs, TraitChips, UnitAvatar } from "../components/ui";
import { fmtPct, fmtPlace } from "../format";
import { useSet } from "../state/set";

/** What the other 7 players in your games played, and who beats you: counts only. The advice is among the old pages. */
export function LobbyPage() {
  const { label } = useSet();
  return (
    <div className="page">
      <div className="page-head">
        <h1>Your lobbies</h1>
        <p className="sub">{label}: what the other 7 players in your games played.</p>
      </div>
      <LobbyData />
    </div>
  );
}

/** Old page: which comps to pick or leave, and the rule about contested carries. */
export const LobbyAdvice = () => <LobbyData advice />;

function LobbyData({ advice }: { advice?: boolean }) {
  const { path } = useSet();
  const raw = useApi<Record<string, unknown>>(path("/api/lobby"));
  const lobby = useMemo(() => (raw.data ? normalizeLobby(raw.data) : undefined), [raw.data]);
  if (raw.error instanceof NotFound) return <Banner kind="info">No lobby data yet. It appears once the backend has read the other players' boards.</Banner>;
  return <Async state={{ ...raw, data: lobby }}>{(l) => <LobbyView lobby={l} advice={advice} />}</Async>;
}

export function LobbyView({ lobby, advice }: { lobby: Lobby; advice?: boolean }) {
  if (!lobby.games || !lobby.comps.length) return <Card><Empty>No lobby data for this set yet.</Empty></Card>;
  return (
    <>
      <p className="muted small">From {lobby.games} of your games, {lobby.others} other players. {BOARDS_NOTE}</p>
      {advice && <div className="grid-2">
        <CompList title="Open in your lobbies" sub="Strong at high rank, few of the other players in your lobbies on it" comps={lobby.open}
          empty={lobby.comps.some((c) => c.challenger_avg_place != null) ? "Nothing stands out as open yet." : "No challenger or Diamond+ numbers for this set yet, so nothing can be called open."} />
        <CompList title="Crowded in your lobbies" sub="The carries the other players in your lobbies play most" comps={lobby.crowded}
          empty="Nothing stands out as crowded yet." />
      </div>}
      <Contest lobby={lobby} advice={advice} />
      {!advice && <BeatenByCard rows={lobby.beaten_by} all={lobby.beaten_all} />}
      {advice && <OpenMap comps={lobby.comps} />}
    </>
  );
}

function CompList({ title, sub, comps, empty }: { title: string; sub: string; comps: LobbyComp[]; empty: string }) {
  return (
    <Card title={title} sub={sub}>
      {comps.length ? (
        <ul className="lobby-comps">
          {comps.map((c) => (
            <li key={c.key}>
              <UnitAvatar name={c.carry.name} icon={c.carry.icon} cost={c.carry.cost} size={44} />
              <div className="lobby-comp-body">
                <div className="unit-title">{c.name}</div>
                {c.traits.length > 0 && <TraitChips traits={c.traits} max={3} />}
                <dl className="lobby-facts">
                  <div><dt>{c.strength_from === "diamond" ? "Diamond+" : c.strength_from === "challenger" ? "Challengers" : "High rank"}</dt><dd><span>{c.challenger_avg_place == null ? <span className="muted">No data</span> : <>{fmtPlace(c.challenger_avg_place)} avg{c.challenger_games ? <span className="muted"> · {c.challenger_games.toLocaleString()} games</span> : null}</>}</span></dd></div>
                  <div><dt>In your lobbies</dt><dd><span>{c.lobby_games} {c.lobby_games === 1 ? "player" : "players"}{c.lobby_play_rate != null && <span className="muted"> · {fmtPct(c.lobby_play_rate)} of the other boards</span>}</span></dd></div>
                  <div><dt>You</dt><dd><span>{c.yours?.games ? <>{c.yours.games} {c.yours.games === 1 ? "game" : "games"}, {fmtPlace(c.yours.avg_place)} avg</> : <span className="muted">Not played yet</span>}</span></dd></div>
                </dl>
              </div>
            </li>
          ))}
        </ul>
      ) : <Empty>{empty}</Empty>}
    </Card>
  );
}

const bucket = (n: number) => (n >= 2 ? "2+ others seen" : n === 1 ? "1 other seen" : "None seen");

const BUCKET_KEYS: [string, number][] = [["0", 0], ["1", 1], ["2+", 2]];
const stageLabel = (s: string) => (s === "end" ? "Final board" : `At ${s}`);

function Contest({ lobby, advice }: { lobby: Lobby; advice?: boolean }) {
  const [stage, setStage] = useState(lobby.contest_stage ?? "end");
  const picked = lobby.contest_stages.find((s) => s.stage === stage)?.rows ?? lobby.contest;
  const rows = picked.filter((r) => r.games > 0 || r.baseline_avg_place != null);
  if (!rows.length) return null;
  const tabs = lobby.contest_stages.length > 1 && (
    <div className="chart-controls"><Tabs label="Counted at" value={stage} onChange={setStage}
      options={lobby.contest_stages.map((s) => ({ value: s.stage, label: stageLabel(s.stage) }))} /></div>
  );
  return (
    <ChartCard title="When others play your carry"
      sub={`Your average place by how many other players were seen with your carry${stage === "end" ? " on their final board" : ` at ${stage}`}, next to every lobby player in the same spot`}
      controls={tabs}
      legend={<Legend items={[{ label: "You", color: "var(--c1)" }, { label: "Lobby baseline", color: "var(--ink-2)", ring: true }]} />}
      table={{
        rowKey: (r) => String(r.contested),
        columns: [
          { key: "on", label: "On your carry", render: (r) => bucket(r.contested), sort: (r) => r.contested },
          { key: "games", label: "Games", numeric: true, sort: (r) => r.games, render: (r) => r.games },
          { key: "you", label: "Your avg", numeric: true, sort: (r) => r.avg_place, render: (r) => fmtPlace(r.avg_place) },
          { key: "base", label: "Lobby avg", numeric: true, sort: (r) => r.baseline_avg_place, render: (r) => fmtPlace(r.baseline_avg_place) },
        ],
        rows,
      }}>
      <PairDots ariaLabel="Your average place against the lobby baseline by number of other players on your carry"
        rows={rows.map((r) => ({
          key: String(r.contested),
          label: <>{bucket(r.contested)} <span className="muted">· {r.games}</span></>,
          name: `${bucket(r.contested)} on your carry`,
          a: r.avg_place, b: r.baseline_avg_place,
          tip: [
            { color: "var(--c1)", label: "You", value: `${fmtPlace(r.avg_place)} · ${r.games} games` },
            { label: "Lobby baseline", value: fmtPlace(r.baseline_avg_place) },
          ],
        }))} />
      {!advice ? null : lobby.rule ? <p className="lobby-rule"><strong>Rule:</strong> {lobby.rule}</p>
        : lobby.rule_counts?.[stage] ? <p className="lobby-rule muted"><strong>No rule yet:</strong> it needs 5 of your games in each group. {stage === "end" ? "On final boards" : `At ${stage}`}, your games: {BUCKET_KEYS.map(([k, n]) => `${lobby.rule_counts![stage][k] ?? 0} with ${bucket(n).toLowerCase()}`).join(", ")}.</p> : null}
    </ChartCard>
  );
}

const fmtSnap = (s: BoardSnap | null, k: keyof BoardSnap) => { const v = s?.[k]; return v == null ? "—" : Number.isInteger(v) ? String(v) : v.toFixed(1); };

function SnapTable({ rounds, who = "Winner" }: { rounds: SnapRound[]; who?: string }) {
  const cell = (r: SnapRound, k: keyof BoardSnap) => {
    const w = r.winner?.[k], y = r.you?.[k];
    const behind = w != null && y != null && y < w;
    return <><span>{fmtSnap(r.winner, k)}</span> <span className="muted">vs</span> <span className={behind ? "behind" : undefined} title={behind ? `Lower than ${who.toLowerCase()}` : undefined}>{behind && <span aria-hidden="true">▾</span>}{fmtSnap(r.you, k)}</span></>;
  };
  return (
    <table className="snap">
      <caption className="sr-only">{who} against you by round</caption>
      <thead><tr><th>Round</th><th className="num">Level</th><th className="num">2-stars</th><th className="num">Board cost</th></tr></thead>
      <tbody>
        {rounds.map((r) => (
          <tr key={r.round}>
            <th scope="row">{r.round}</th>
            <td className="num">{cell(r, "level")}</td>
            <td className="num">{cell(r, "two_stars")}</td>
            <td className="num">{cell(r, "board_cost")}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function BeatenByCard({ rows, all }: { rows: BeatenBy[]; all: SnapRound[] }) {
  const [open, setOpen] = useState(() => rows.findIndex((b) => b.rounds.length > 0));
  if (!rows.length && !all.length) return null;
  return (
    <Card title="Who beats you" sub="The boards that finished above you, then yours, by round (▾ where yours was lower)">
      {all.length > 0 && (
        <div className="beaten-all">
          <h3>Every board above yours</h3>
          <SnapTable rounds={all} who="Boards above you" />
        </div>
      )}
      {rows.length > 0 && <>
        <h3>Comps that finished above you most</h3>
        <ul className="beaten">
          {rows.map((b, i) => (
            <li key={b.comp.key}>
              <button type="button" className="beaten-head" aria-expanded={open === i} onClick={() => setOpen(open === i ? -1 : i)}>
                <UnitAvatar name={b.comp.carry.name} icon={b.comp.carry.icon} cost={b.comp.carry.cost} size={36} />
                <span className="unit-title">{b.comp.name}</span>
                <span className="small muted">above you {b.times} {b.times === 1 ? "time" : "times"} · {fmtPlace(b.avg_place)} avg</span>
              </button>
              {open === i && (b.rounds.length ? <SnapTable rounds={b.rounds} who={b.comp.name} /> : <p className="muted small">No mid-game boards for this comp in your games yet.</p>)}
            </li>
          ))}
        </ul>
      </>}
    </Card>
  );
}

function OpenMap({ comps }: { comps: LobbyComp[] }) {
  const pts = comps.filter((c) => c.lobby_play_rate != null && c.challenger_avg_place != null);
  if (pts.length < 3) return null;
  const median = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b); return s[Math.floor(s.length / 2)]; };
  const mx = median(pts.map((c) => c.lobby_play_rate!));
  const my = median(pts.map((c) => c.challenger_avg_place!));
  const color = (c: LobbyComp) => (c.status === "open" ? "var(--c1)" : c.status === "crowded" ? "var(--c2)" : "var(--ink-3)");
  const strongOpen = (c: LobbyComp) => c.status === "open" || (c.lobby_play_rate! <= mx && c.challenger_avg_place! <= my);
  return (
    <ChartCard title="Strong and open" sub="Each comp: how often the other players in your lobbies play it, against how challengers (or Diamond+) place with it. Bottom-left is strong and open."
      legend={<Legend items={[{ label: "Open", color: "var(--c1)" }, { label: "Crowded", color: "var(--c2)" }, { label: "Other", color: "var(--ink-3)" }]} />}
      table={{
        rowKey: (c) => c.key, initialSort: { key: "ch", dir: "asc" },
        columns: [
          { key: "comp", label: "Comp", render: (c) => c.name, sort: (c) => c.name },
          { key: "rate", label: "Lobby play rate", numeric: true, sort: (c) => c.lobby_play_rate, render: (c) => fmtPct(c.lobby_play_rate, 1) },
          { key: "ch", label: "High-rank avg", numeric: true, sort: (c) => c.challenger_avg_place, render: (c) => fmtPlace(c.challenger_avg_place) },
          { key: "lob", label: "Lobby avg", numeric: true, wide: true, sort: (c) => c.lobby_avg_place, render: (c) => fmtPlace(c.lobby_avg_place) },
          { key: "you", label: "You", numeric: true, wide: true, sort: (c) => c.yours?.avg_place ?? null, render: (c) => (c.yours?.games ? `${fmtPlace(c.yours.avg_place)} · ${c.yours.games}` : "—") },
          { key: "st", label: "Status", render: (c) => c.status ?? "—", sort: (c) => c.status ?? "" },
        ],
        rows: pts,
      }}>
      <Scatter ariaLabel="Lobby play rate against challenger or Diamond+ average place for each comp"
        xLabel="Share of the other boards in your lobbies" yLabel="High-rank avg place (lower is better)"
        fmtX={(v) => fmtPct(v)} fmtY={(v) => v.toFixed(1)} corner="strong and open" guides={{ x: mx, y: my }}
        points={pts.map((c) => ({
          key: c.key, name: c.name, x: c.lobby_play_rate!, y: c.challenger_avg_place!, color: color(c),
          label: strongOpen(c) ? c.carry.name : undefined,
          tip: [
            { label: "Lobby play rate", value: fmtPct(c.lobby_play_rate, 1) },
            { label: c.strength_from === "diamond" ? "Diamond+ avg" : "Challenger avg", value: fmtPlace(c.challenger_avg_place) },
            { label: "Lobby avg", value: fmtPlace(c.lobby_avg_place) },
            { label: "You", value: c.yours?.games ? `${fmtPlace(c.yours.avg_place)} in ${c.yours.games}` : "not played" },
          ],
        }))} />
    </ChartCard>
  );
}

export { SnapTable };
