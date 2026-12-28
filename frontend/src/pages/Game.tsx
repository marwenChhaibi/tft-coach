import { useMemo, useState } from "react";
import { useParams } from "react-router-dom";
import { NotFound, useApi } from "../api/client";
import type { GameDetail, Round } from "../api/types";
import { normalizeGameLobby } from "../api/lobby";
import { BOARDS_NOTE } from "../components/boardsNote";
import { SnapTable } from "./Lobby";
import { TempoCard } from "./Tempo";
import { GameReview } from "../components/GameReview";
import { ColumnChart } from "../charts/ColumnChart";
import { LineChart } from "../charts/LineChart";
import { Banner, Card, DataTable, Empty, IconName, ItemRow, Loading, PlaceBadge, StatTile, TraitChips, UnitAvatar, ErrorBox } from "../components/ui";
import { asRef, debriefLines, fmtCost, fmtDateTime, ordinal, prettyId } from "../format";
import { QLink } from "../state/set";

export function GamePage() {
  const { id = "" } = useParams();
  const g = useApi<GameDetail>(`/api/games/${encodeURIComponent(id)}`);
  return (
    <div className="page">
      <QLink to="/games" className="back">← Games</QLink>
      {g.error instanceof NotFound ? <Banner kind="warning">No game with id {id}.</Banner>
        : g.error ? <ErrorBox error={g.error} />
        : !g.data ? <Loading />
        : <GameView g={g.data} />}
    </div>
  );
}

export function GameView({ g }: { g: GameDetail }) {
  const name = g.carry_name || prettyId(g.carry);
  const augs = g.augment_list ?? g.augments.map(asRef);
  const rolls = g.rounds.reduce((a, r) => a + (r.rolls ?? 0), 0);
  const last = g.rounds[g.rounds.length - 1];
  const lines = debriefLines(g.debrief);
  const finalBoard = g.board?.length ? g.board : last?.board ?? [];
  return (
    <>
      <div className="page-head game-head">
        <PlaceBadge place={g.placement} />
        {g.carry && <UnitAvatar name={name} icon={g.carry_icon} size={40} />}
        <div>
          <h1>{ordinal(g.placement)} with {name}</h1>
          <p className="sub">{fmtDateTime(g.ended_at)} · {g.match_id}</p>
        </div>
      </div>
      <div className="tiles">
        <StatTile hero label="Place" value={ordinal(g.placement)} sub={g.placement <= 4 ? "Top 4" : "Bottom 4"} />
        <StatTile label="Final level" value={g.level_end ?? "—"} />
        <StatTile label="Rerolls" value={rolls} sub="whole game" />
        <StatTile label="Out at" value={last?.round ?? "—"} sub={g.placement === 1 ? "won the lobby" : "last round played"} />
      </div>
      {g.rounds.length ? <Timeline rounds={g.rounds} /> : <Card title="Round by round"><Empty>No round data for this game.</Empty></Card>}
      {g.tempo && <TempoCard t={g.tempo} />}
      <div className="grid-2">
        <Card title="What cost you the most" sub="Findings from this game, biggest first">
          {g.findings.length ? (
            <ol className="findings">
              {g.findings.map((f, i) => (
                <li key={i}>
                  <div className="finding-head">
                    <strong>{f.title}</strong>
                    {fmtCost(f.cost) && <span className="cost">{fmtCost(f.cost)}</span>}
                  </div>
                  <p>{f.text}</p>
                </li>
              ))}
            </ol>
          ) : <Empty>Nothing stood out in this game.</Empty>}
        </Card>
        <Card title="AI debrief" sub="Written after the game from the findings">
          {lines.length ? <ul className="debrief">{lines.map((l, i) => <li key={i}>{l.map((p, j) => p.bold ? <strong key={j}>{p.text}</strong> : <span key={j}>{p.text}</span>)}</li>)}</ul>
            : <Empty>No debrief for this game. Run the coach's debrief to add one.</Empty>}
        </Card>
      </div>
      <GameReview id={g.match_id} />
      <Card title="Final board" sub={`${finalBoard.length} units at ${last?.round ?? "the end"}`}>
        {finalBoard.length ? (
          <ul className="board">
            {finalBoard.map((u, i) => (
              <li key={`${u.unit}${i}`}>
                <UnitAvatar name={u.name || prettyId(u.unit)} icon={u.icon} cost={u.cost} stars={u.stars} size={48} />
                <div>
                  <div className="unit-title">{u.name || prettyId(u.unit)}</div>
                  <div className="muted small">{[u.cost ? `${u.cost}-cost` : "", u.stars ? `${u.stars}★` : ""].filter(Boolean).join(" · ")}</div>
                  <ItemRow items={u.item_list ?? u.items} size={20} />
                </div>
              </li>
            ))}
          </ul>
        ) : <Empty>No board recorded.</Empty>}
        <div className="board-meta">
          <div><h3>Traits</h3><TraitChips traits={g.traits} max={12} /></div>
          <div><h3>Augments</h3>{augs.length ? (
            <ul className="aug-list">
              {augs.map((a) => <li key={a.id}><IconName kind="augment" name={a.name} icon={a.icon} /></li>)}
            </ul>
          ) : <span className="muted">None recorded for this game.</span>}</div>
        </div>
      </Card>
      <LobbySection id={g.match_id} />
    </>
  );
}

function Timeline({ rounds }: { rounds: Round[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const [asTable, setAsTable] = useState(false);
  const labels = rounds.map((r) => r.round);
  const common = { labels, hover, onHover: setHover, height: 170 };
  const tip = (i: number) => `Round ${rounds[i].round}`;
  return (
    <Card title="Round by round" sub="Hover any chart: all four follow the same round"
      actions={
        <div className="seg" role="group" aria-label="View">
          <button type="button" aria-pressed={!asTable} onClick={() => setAsTable(false)}>Chart</button>
          <button type="button" aria-pressed={asTable} onClick={() => setAsTable(true)}>Table</button>
        </div>
      }>
      {asTable ? (
        <DataTable dense rowKey={(r) => r.round} rows={rounds} caption="Rounds"
          columns={[
            { key: "round", label: "Round", render: (r) => r.round },
            { key: "hp", label: "HP after", numeric: true, render: (r) => r.hp ?? "—" },
            { key: "level", label: "Level", numeric: true, render: (r) => r.level ?? "—" },
            { key: "gold", label: "Gold", numeric: true, render: (r) => r.gold ?? "—" },
            { key: "rolls", label: "Rerolls", numeric: true, render: (r) => r.rolls ?? 0 },
            { key: "board", label: "Units", numeric: true, render: (r) => r.board.length },
          ]} />
      ) : (
        <div className="multiples">
          <figure>
            <figcaption>Health after the round</figcaption>
            <LineChart {...common} ariaLabel="Health by round" domain={[0, 100]} tipTitle={tip}
              series={[{ key: "hp", label: "HP", color: "var(--c1)", values: rounds.map((r) => r.hp) }]} />
          </figure>
          <figure>
            <figcaption>Level</figcaption>
            <LineChart {...common} ariaLabel="Level by round" domain={[1, 10]} tipTitle={tip}
              series={[{ key: "level", label: "Level", color: "var(--c1)", values: rounds.map((r) => r.level) }]} />
          </figure>
          <figure>
            <figcaption>Gold going into the fight</figcaption>
            <LineChart {...common} ariaLabel="Gold by round" include={[0]} tipTitle={tip}
              refs={[{ value: 50, label: "50 · interest cap" }]}
              series={[{ key: "gold", label: "Gold", color: "var(--c1)", values: rounds.map((r) => r.gold) }]} />
          </figure>
          <figure>
            <figcaption>Rerolls in the round</figcaption>
            <ColumnChart {...common} pointAligned maxBar={10} ariaLabel="Rerolls by round" tipTitle={tip}
              columns={rounds.map((r) => ({ label: r.round, value: r.rolls ?? 0, color: "var(--c1)",
                tip: [{ color: "var(--c1)", label: "Rerolls", value: String(r.rolls ?? 0) }] }))} />
          </figure>
        </div>
      )}
    </Card>
  );
}

/** The 8 players of this game by placement, with who sat on his carry, and the winner's board against his. */
/** The rounds that decide a game; the full timeline is one click away. */
const KEY_ROUNDS = ["2-1", "3-2", "4-1", "4-5", "5-1"];

function LobbySection({ id }: { id: string }) {
  const raw = useApi<Record<string, unknown>>(`/api/games/${encodeURIComponent(id)}/lobby`);
  const lobby = useMemo(() => (raw.data ? normalizeGameLobby(raw.data) : undefined), [raw.data]);
  const [allRounds, setAllRounds] = useState(false);
  const title = "Lobby";
  if (raw.error instanceof NotFound || (lobby && !lobby.players.length)) {
    return <Card title={title}><Empty>No lobby data for this game.</Empty></Card>;
  }
  if (raw.error) return <Card title={title}><ErrorBox error={raw.error} /></Card>;
  if (!lobby) return <Card title={title}><Loading /></Card>;
  const contested = lobby.players.filter((p) => p.contested_you).length;
  const winner = lobby.players.find((p) => p.placement === 1);
  const last = lobby.timeline[lobby.timeline.length - 1];
  const key = lobby.timeline.filter((r) => KEY_ROUNDS.includes(r.round) || r === last);
  const rounds = allRounds || key.length < 2 ? lobby.timeline : key;
  return (
    <Card title={title} sub={`The 8 players by place${contested ? ` · ${contested} seen with your units` : ""}`}>
      <p className="muted small">{BOARDS_NOTE}</p>
      <ol className="lobby-players">
        {lobby.players.map((p) => (
          <li key={p.placement} className={p.is_you ? "you" : undefined}>
            <PlaceBadge place={p.placement} />
            {p.carry ? <UnitAvatar name={p.carry.name} icon={p.carry.icon} cost={p.carry.cost} size={40} /> : <span className="avatar-gap" />}
            <div className="lobby-player-body">
              <div className="lobby-player-head">
                <strong>{p.is_you ? "You" : p.name ?? `Player in ${ordinal(p.placement)}`}</strong>
                {p.carry && <span className="muted small">{p.carry.name}{p.level != null && <> · level {p.level}</>}</span>}
                {p.contested_you && <span className="badge contested">seen with your units</span>}
                {!p.is_you && !p.units.length && <span className="muted small">board not seen</span>}
                {p.contested_you && p.shared_units.length > 0 && (
                  <span className="muted small" title={p.shared_units.join(", ")}>
                    shares {p.shared_units.length}{lobby.your_units ? ` of your ${lobby.your_units}` : ""} units
                  </span>
                )}
              </div>
              <ul className="lobby-units">
                {p.units.map((u, i) => (
                  <li key={`${u.unit}${i}`} title={u.name || prettyId(u.unit)}>
                    <UnitAvatar name={u.name || prettyId(u.unit)} icon={u.icon} cost={u.cost} stars={u.stars} size={30} />
                    {!!(u.item_list ?? u.items)?.length && <ItemRow items={u.item_list ?? u.items} size={12} />}
                  </li>
                ))}
              </ul>
            </div>
          </li>
        ))}
      </ol>
      {lobby.timeline.length ? (
        <>
          <h3>{winner?.is_you ? `You won. ${ordinal(lobby.compared_place ?? 2)} place's board against yours` : "Winner's board against yours"}</h3>
          <SnapTable rounds={rounds} who={winner?.is_you ? `${ordinal(lobby.compared_place ?? 2)} place` : "Winner"} />
        </>
      ) : winner?.is_you ? <p className="muted small">You won this lobby.</p> : null}
      {key.length >= 2 && key.length < lobby.timeline.length && (
        <button type="button" className="btn snap-more" onClick={() => setAllRounds(!allRounds)}>{allRounds ? "Key rounds only" : `All ${lobby.timeline.length} rounds`}</button>
      )}
    </Card>
  );
}
