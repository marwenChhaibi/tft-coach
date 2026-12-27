import { useCallback, useEffect, useState } from "react";
import { getJson, putJson } from "../api/client";
import type { AfterGame, AfterGameAnswer, AfterGameRow } from "../api/types";
import { fmtDateTime, ordinal } from "../format";
import { Card } from "./ui";

const LOOK_EVERY = 60_000;

/** Home: the encounter and augments of a finished ranked game, noted by hand. Every field is optional.
 *  Names only: no win rate and no grade. Left out during a game, before the first game, and away from this PC. */
export function AfterGameBlock() {
  const [d, setD] = useState<AfterGame>();
  const [open, setOpen] = useState<string>();
  const look = useCallback(() => {
    getJson<AfterGame>("/api/after-game").then(setD, () => undefined);      // keeps what is on screen when a look fails
  }, []);
  useEffect(() => {
    look();
    const t = window.setInterval(look, LOOK_EVERY);                         // a page left open goes quiet when a game starts
    return () => window.clearInterval(t);
  }, [look]);
  if (!d || d.in_game || !d.games.length) return null;

  const newest = d.games[0];
  const game = d.games.find((g) => g.match_id === open) ?? newest;
  const asking = open != null || !newest.answer;
  const saved = (answer: AfterGameAnswer) => {
    setD((x) => x && { ...x, games: x.games.map((g) => (g.match_id === game.match_id ? { ...g, answer } : g)) });
    setOpen(undefined);
  };
  return (
    <Card title="After the game" sub="Optional. Kept only on this PC.">
      <h3>{when(game)}</h3>
      {asking ? <NoteForm key={game.match_id} d={d} game={game} onSaved={saved} /> : (
        <p>{said(newest.answer)} <button type="button" className="btn" onClick={() => setOpen(newest.match_id)}>Change</button></p>
      )}
      {d.games.length > 1 && (
        <details className="two-habits-list">
          <summary>{d.games.length} ranked games since the start</summary>
          <ul>{d.games.filter((g) => g !== game).map((g) => (
            <li key={g.match_id}>
              {when(g)}{g.answer ? ` · ${said(g.answer)}` : ""}{" "}
              <button type="button" className="btn" aria-label={`${g.answer ? "Change" : "Note"} ${when(g)}`}
                onClick={() => setOpen(g.match_id)}>{g.answer ? "Change" : "Note"}</button>
            </li>
          ))}</ul>
        </details>
      )}
    </Card>
  );
}

function NoteForm({ d, game, onSaved }: { d: AfterGame; game: AfterGameRow; onSaved: (a: AfterGameAnswer) => void }) {
  const [encounter, setEncounter] = useState(game.answer?.encounter ?? null);
  const [typed, setTyped] = useState<Record<string, string>>(
    () => Object.fromEntries(d.rounds.map((r) => [r, game.answer?.augments[r] ?? ""])));
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const listed = (text: string) => d.augments.find((a) => a.toLowerCase() === text.trim().toLowerCase()) ?? null;
  const unknown = (r: string) => typed[r].trim() !== "" && !listed(typed[r]);

  const send = async (answer: AfterGameAnswer) => {
    setBusy(true);
    setFailed(false);
    try {
      await putJson(`/api/after-game/${encodeURIComponent(game.match_id)}`, answer);
      onSaved(answer);
    } catch {
      setFailed(true);
      setBusy(false);
    }
  };
  const answer = (): AfterGameAnswer =>
    ({ encounter, augments: Object.fromEntries(d.rounds.map((r) => [r, listed(typed[r])])) });
  const nothing: AfterGameAnswer = { encounter: null, augments: Object.fromEntries(d.rounds.map((r) => [r, null])) };

  return (
    <div className="after-game">
      <p className="small">Augments you took</p>
      <datalist id="after-game-augments">{d.augments.map((a) => <option key={a} value={a} />)}</datalist>
      {d.rounds.map((r) => (
        <label key={r} className="after-game-augment">
          <span>{r}</span>
          <input type="text" list="after-game-augments" aria-label={`Augment at ${r}`} placeholder="type a few letters" autoComplete="off"
            aria-invalid={unknown(r)} value={typed[r]} onChange={(e) => setTyped({ ...typed, [r]: e.target.value })} />
        </label>
      ))}
      {d.rounds.some(unknown) && <p className="small">Pick a name from the list, or leave it empty.</p>}
      <p className="small">Opening encounter</p>
      {d.encounters.map((g) => (
        <div key={g.group} role="group" aria-label={g.group}>
          <div className="muted small">{g.group}</div>
          <div className="after-game-names">{g.names.map((n) => (
            <button key={n} type="button" className="btn" aria-pressed={encounter === n}
              onClick={() => setEncounter(encounter === n ? null : n)}>{n}</button>
          ))}</div>
        </div>
      ))}
      {failed && <p role="alert">Not saved. Try again in a minute.</p>}
      <div className="after-game-names">
        <button type="button" className="btn after-game-save" disabled={busy || d.rounds.some(unknown)} onClick={() => send(answer())}>Save</button>
        {!game.answer && <button type="button" className="btn" disabled={busy} onClick={() => send(nothing)}>Skip</button>}
      </div>
    </div>
  );
}

const when = (g: AfterGameRow) => `${g.placement ? `${ordinal(g.placement)} · ` : ""}${fmtDateTime(g.ended_at)}`;

function said(a: AfterGameAnswer | null) {
  const parts = a ? [a.encounter, ...Object.entries(a.augments).map(([r, n]) => n && `${r} ${n}`)].filter(Boolean) : [];
  return parts.length ? parts.join(" · ") : "Skipped.";
}
