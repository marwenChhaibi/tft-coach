import { useApi } from "../api/client";
import type { GameReviewLine, GameReviewPage } from "../api/types";
import { Banner, Card, Empty } from "./ui";

const KINDS: [GameReviewLine["kind"], string][] = [["augment", "Augments"], ["encounter", "Encounter"], ["placement", "Positioning"]];
const ROUNDS = ["2-1", "3-2", "4-2"];

/** The rules next to what you did, for a finished game (backend/app/review.py). Hidden where there is nothing to show. */
export function GameReview({ id }: { id: string }) {
  const r = useApi<GameReviewPage>(`/api/games/${encodeURIComponent(id)}/review`);
  return r.data && !r.data.in_game ? <GameReviewView r={r.data} /> : null;
}

export function GameReviewView({ r }: { r: GameReviewPage }) {
  const none: Record<GameReviewLine["kind"], string> = {
    augment: "Not noted for this game. The recorder does not see your augments.",
    encounter: "Not noted for this game. The recorder does not see the encounter.",
    placement: r.cells ? "No rule for this yet: none is written for the units and items you fielded." : "Not seen: your positions are not in this recording.",
  };
  return (
    <Card title="The rule, and what you did" sub="Not yet seen on a real game. A match does not explain a win, and a miss does not explain a loss.">
      {r.patch !== r.rules_patch && <Banner kind="warning">The rules are for patch {r.rules_patch ?? "unknown"}; this game was played on {r.patch ?? "a patch that is not certain"}.</Banner>}
      {KINDS.map(([kind, title]) => {
        const lines = r.lines.filter((l) => l.kind === kind);
        const missing = ROUNDS.filter((at) => !lines.some((l) => l.at === at));
        return (
          <section key={kind} className="review">
            <h3>{title}</h3>
            {lines.length ? <ul>{lines.map((l, i) => <Line key={i} l={l} />)}</ul> : <Empty>{none[kind]}</Empty>}
            {kind === "augment" && lines.length > 0 && missing.length > 0 && <p className="muted small">Not noted at {missing.join(", ")}.</p>}
            {kind === "placement" && lines.length > 0 && <p className="muted small">A unit or item without a line on this card has no rule for this yet.</p>}
          </section>
        );
      })}
    </Card>
  );
}

function Line({ l }: { l: GameReviewLine }) {
  return (
    <li>
      <div><strong>{l.name}</strong>{l.at && <span className="muted"> at {l.at}</span>}</div>
      <dl>
        {l.rule && <><dt>Rule</dt><dd>{l.rule}{l.asks && <span className="muted"> Asks: {l.asks}</span>}</dd></>}
        {l.question && <><dt>Check</dt><dd>{l.question}</dd></>}
        {l.did && <><dt>{l.rule ? "You" : "Rule"}</dt><dd className={l.seen ? "did" : "muted"}>{l.did}</dd></>}
      </dl>
      {l.label && <p className="muted small">{l.label} · {/^(no|cannot)\b/i.test(l.checked ?? "") ? "not checked in games" : l.checked}</p>}
    </li>
  );
}
