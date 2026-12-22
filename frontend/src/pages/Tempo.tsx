import { useApi } from "../api/client";
import type { GameTempo, Tempo } from "../api/types";
import { Async, Card, DataTable, Empty, StatTile } from "../components/ui";
import { fmtCost, fmtNum, fmtPct, fmtPlace } from "../format";
import { useSet } from "../state/set";

/** One game: was the level affordable, was gold kept while losing, were pairs left without a roll. */
export function TempoCard({ t }: { t: GameTempo }) {
  return (
    <Card title="What you could have done better" sub="From what you could see at the time: gold, XP, board, bench and the fights already lost">
      {t.reroll ? <p className="muted small">Your carry costs 3 or less, so this is a reroll comp: staying low is the plan and the level rules are left out.</p>
        : t.steps.length > 0 && (
          <ul className="steps">
            {t.steps.map((s) => (
              <li key={s.round}>
                <span className={`status ${s.ok ? "good" : "critical"}`}><span aria-hidden="true">{s.ok ? "✓" : "✕"}</span> Level {s.want} at {s.round}</span>
                <span className="muted small">{s.ok ? `you were ${s.level}`
                  : `you were ${s.level}${s.need != null && s.gold != null ? `: it cost ${s.need} gold, you had ${s.gold}` : ""}`}</span>
              </li>
            ))}
          </ul>
        )}
      {t.checks.length ? (
        <ol className="findings">
          {t.checks.map((c) => (
            <li key={c.key}>
              <div className="finding-head">
                <strong>{c.title}</strong>
                {fmtCost(c.hp) && <span className="cost">{fmtCost(c.hp)}</span>}
              </div>
              <p>{c.detail}</p>
              <p className="better"><strong>Better:</strong> {c.better}</p>
            </li>
          ))}
        </ol>
      ) : <Empty>No clear levelling or gold mistake in this game.</Empty>}
    </Card>
  );
}

const RULES: [string, string][] = [
  ["Do not sit on gold in stage 2 and 3", "Be level 5 at 2-5 or 2-7 and level 6 at 3-2. Level 6 at 3-2 usually leaves you 30 gold."],
  ["Stage 3: go level 7 at 3-5", "Do it if you keep 10 gold, or if you just lost, even if it empties you."],
  ["4-2: spend", "Go level 8 at 4-2, or at 4-3 if you are short. Then roll until your carry and your tank are both 2-star."],
  ["From 4-2: never hold 40 gold while losing", "Two losses in a row, or one loss with a 1-star carry, means stop saving."],
  ["From 3-3: count your pairs", "Just lost, two useful pairs and gold to spare: roll about 5 times. Winning: save."],
  ["Level 9 comes after two 2-stars", "Carry and tank both 2-star: save and go 9. At 30 HP or less and losing: spend now."],
  ["Reroll comps are different", "With a 1 to 3-cost carry, stay at 6 or 7 and roll only the gold above 50."],
];

export function TempoTab() {
  const { path } = useSet();
  const s = useApi<Tempo>(path("/api/tempo"));
  return <Async state={s}>{(t) => (t.games ? <TempoView t={t} /> : <Card><Empty>No recorded games in this set yet.</Empty></Card>)}</Async>;
}

function TempoView({ t }: { t: Tempo }) {
  const { you, challengers: them } = t.eight_at_42;
  return (
    <>
      <Card title="Rules for the next game" sub="For comps with a 4 or 5-cost carry, except the last one">
        <ol className="rules">{RULES.map(([k, v]) => <li key={k}><strong>{k}.</strong> {v}</li>)}</ol>
      </Card>
      <div className="tiles">
        <StatTile hero label="You, level 8 at 4-2" value={fmtPlace(you.yes.place)} sub={`average place, ${you.yes.n} games`} />
        <StatTile label="You, below 8 at 4-2" value={fmtPlace(you.no.place)} sub={`average place, ${you.no.n} games`} />
        <StatTile label="Challengers, level 8 at 4-2" value={fmtPlace(them.yes.place)} sub={`${them.yes.n} games`} />
        <StatTile label="Challengers, below 8" value={fmtPlace(them.no.place)} sub={`${them.no.n} games`} />
      </div>
      <div className="grid-2">
        <Card title="Level on time" sub="Share of games at that level, or higher, by the round">
          <DataTable dense rowKey={(r) => `${r.level}${r.round}`} rows={t.steps} caption="Level on time"
            columns={[
              { key: "step", label: "Step", render: (r) => `Level ${r.level} by ${r.round}` },
              { key: "you", label: "You", numeric: true, render: (r) => fmtPct(r.you) },
              { key: "them", label: "Challengers", numeric: true, render: (r) => fmtPct(r.challengers) },
            ]} />
        </Card>
        <Card title="Gold left after spending" sub={`Rolls before stage 4: you ${fmtNum(t.rolls.you, 1)}, challengers ${fmtNum(t.rolls.challengers, 1)}`}>
          <DataTable dense rowKey={(r) => r.round} rows={t.gold} caption="Gold left after spending"
            columns={[
              { key: "round", label: "Round", render: (r) => r.round },
              { key: "you", label: "You", numeric: true, render: (r) => fmtNum(r.you) },
              { key: "them", label: "Challengers", numeric: true, render: (r) => fmtNum(r.challengers) },
            ]} />
        </Card>
      </div>
      <Card title="Your mistakes, by how often" sub={`${t.games} games. Open a game to see where it happened`}>
        <DataTable rowKey={(c) => c.key} rows={t.checks} caption="Your mistakes"
          columns={[
            { key: "label", label: "Mistake", render: (c) => c.label },
            { key: "hit", label: "Games", numeric: true, render: (c) => `${c.hit} of ${c.games}` },
            { key: "with", label: "Place with", numeric: true, render: (c) => fmtPlace(c.place_with) },
            { key: "without", label: "Without", numeric: true, render: (c) => fmtPlace(c.place_without) },
          ]} />
      </Card>
      <p className="muted small">
        Levels and gold compare {t.you} of your games with {t.challengers} from {t.players} challengers, only comps with a 4 or
        5-cost carry. Better players also level earlier for other reasons, so read this as a habit to copy, not proof. Some of
        your games may have no recording. The rules on level 9 and on pairs are general advice, not measured here.
      </p>
    </>
  );
}
