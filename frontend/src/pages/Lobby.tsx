import { useMemo, useState } from "react";
import { NotFound, useApi } from "../api/client";
import { normalizeLobby } from "../api/lobby";
import type { BeatenBy, BoardSnap, Lobby, LobbyComp, SnapRound } from "../api/types";
import { Legend, PairDots } from "../charts/RowCharts";
import { Scatter } from "../charts/Scatter";
import { Async, Banner, Card, ChartCard, Empty, Tabs, TraitChips, UnitAvatar } from "../components/ui";
import { fmtPct, fmtPlace } from "../format";
import { useSet } from "../state/set";

/** What the other 7 players in his games played: what is open, what is crowded, and who beats him. */
export function LobbyPage() {
  const { path, label } = useSet();
  const raw = useApi<Record<string, unknown>>(path("/api/lobby"));
  const lobby = useMemo(() => (raw.data ? normalizeLobby(raw.data) : undefined), [raw.data]);
  return (
    <div className="page">
      <div className="page-head">
        <h1>Lobby</h1>
        <p className="sub">{label}: what the other 7 players in your games played, and how to use it.</p>
      </div>
      {raw.error instanceof NotFound ? <Banner kind="info">No lobby data yet. It appears once the backend has read the other players' boards.</Banner>
        : <Async state={{ ...raw, data: lobby }}>{(l) => <LobbyView lobby={l} />}</Async>}
    </div>
  );
}

export function LobbyView({ lobby }: { lobby: Lobby }) {
  if (!lobby.games || !lobby.comps.length) return <Card><Empty>No lobby data for this set yet.</Empty></Card>;
  return (
    <>
      <p className="muted small">From {lobby.games} of your games, {lobby.others} other players.</p>
      <div className="grid-2">
        <CompList title="Open in your lobbies" sub="Strong at high rank, few players on it at your rank" comps={lobby.open}
          empty="Nothing stands out as open yet." />
        <CompList title="Crowded in your lobbies" sub="Many players on it at your rank, and they place badly" comps={lobby.crowded}
          empty="Nothing stands out as crowded yet." />
      </div>
      <Contest lobby={lobby} />
      <BeatenByCard rows={lobby.beaten_by} />
      <OpenMap comps={lobby.comps} />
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
                  <div><dt>{c.strength_from === "diamond" ? "Diamond+" : "Challengers"}</dt><dd><span>{fmtPlace(c.challenger_avg_place)} avg{c.challenger_games ? <span className="muted"> · {c.challenger_games} games</span> : null}</span></dd></div>
                  <div><dt>At your rank</dt><dd><span>{c.lobby_games} {c.lobby_games === 1 ? "player" : "players"}{c.lobby_play_rate != null && <span className="muted"> · {fmtPct(c.lobby_play_rate)} of the lobby</span>}</span></dd></div>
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

const bucket = (n: number) => (n >= 2 ? "2+ others" : n === 1 ? "1 other" : "No one else");

const stageLabel = (s: string) => (s === "end" ? "Final board" : `At ${s}`);

function Contest({ lobby }: { lobby: Lobby }) {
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
      sub={`Your average place by how many other players held your carry${stage === "end" ? " on their final board" : ` at ${stage}`}, next to every lobby player in the same spot`}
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
      {lobby.rule && <p className="lobby-rule"><strong>Rule:</strong> {lobby.rule}</p>}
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

function BeatenByCard({ rows }: { rows: BeatenBy[] }) {
  const [open, setOpen] = useState(0);
  if (!rows.length) return null;
  return (
    <Card title="Who beats you" sub="Comps that finished above you most often. Each round: their average board in those games, then yours (▾ where yours was lower)">
      <ul className="beaten">
        {rows.map((b, i) => (
          <li key={b.comp.key}>
            <button type="button" className="beaten-head" aria-expanded={open === i} onClick={() => setOpen(open === i ? -1 : i)}>
              <UnitAvatar name={b.comp.carry.name} icon={b.comp.carry.icon} cost={b.comp.carry.cost} size={36} />
              <span className="unit-title">{b.comp.name}</span>
              <span className="small muted">above you {b.times} {b.times === 1 ? "time" : "times"} · {fmtPlace(b.avg_place)} avg</span>
            </button>
            {open === i && (b.rounds.length ? <SnapTable rounds={b.rounds} who="Them" /> : <p className="muted small">No board snapshots for this comp.</p>)}
          </li>
        ))}
      </ul>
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
    <ChartCard title="Strong and open" sub="Each comp: how often players at your rank play it, against how challengers place with it. Bottom-left is strong and open."
      legend={<Legend items={[{ label: "Open", color: "var(--c1)" }, { label: "Crowded", color: "var(--c2)" }, { label: "Other", color: "var(--ink-3)" }]} />}
      table={{
        rowKey: (c) => c.key, initialSort: { key: "ch", dir: "asc" },
        columns: [
          { key: "comp", label: "Comp", render: (c) => c.name, sort: (c) => c.name },
          { key: "rate", label: "Lobby play rate", numeric: true, sort: (c) => c.lobby_play_rate, render: (c) => fmtPct(c.lobby_play_rate, 1) },
          { key: "ch", label: "Challenger avg", numeric: true, sort: (c) => c.challenger_avg_place, render: (c) => fmtPlace(c.challenger_avg_place) },
          { key: "lob", label: "Lobby avg", numeric: true, wide: true, sort: (c) => c.lobby_avg_place, render: (c) => fmtPlace(c.lobby_avg_place) },
          { key: "you", label: "You", numeric: true, wide: true, sort: (c) => c.yours?.avg_place ?? null, render: (c) => (c.yours?.games ? `${fmtPlace(c.yours.avg_place)} · ${c.yours.games}` : "—") },
          { key: "st", label: "Status", render: (c) => c.status ?? "—", sort: (c) => c.status ?? "" },
        ],
        rows: pts,
      }}>
      <Scatter ariaLabel="Lobby play rate against challenger average place for each comp"
        xLabel="Played by lobby players at your rank" yLabel="Challenger avg place (lower is better)"
        fmtX={(v) => fmtPct(v)} fmtY={(v) => v.toFixed(1)} corner="strong and open" guides={{ x: mx, y: my }}
        points={pts.map((c) => ({
          key: c.key, name: c.name, x: c.lobby_play_rate!, y: c.challenger_avg_place!, color: color(c),
          label: strongOpen(c) ? c.carry.name : undefined,
          tip: [
            { label: "Lobby play rate", value: fmtPct(c.lobby_play_rate, 1) },
            { label: "Challenger avg", value: fmtPlace(c.challenger_avg_place) },
            { label: "Lobby avg", value: fmtPlace(c.lobby_avg_place) },
            { label: "You", value: c.yours?.games ? `${fmtPlace(c.yours.avg_place)} in ${c.yours.games}` : "not played" },
          ],
        }))} />
    </ChartCard>
  );
}

export { SnapTable };
