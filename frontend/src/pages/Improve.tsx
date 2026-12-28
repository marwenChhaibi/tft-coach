import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useApi } from "../api/client";
import { normalizeMeta, tryNext } from "../api/meta";
import type { Habit, Habits, Plan, Profile, QuizQuestion } from "../api/types";
import { LineChart } from "../charts/LineChart";
import { Legend, PlaceDots } from "../charts/RowCharts";
import { Async, Card, ChartCard, DataTable, Empty, Page, Tabs, UnitName } from "../components/ui";
import { fmtDay, fmtPct, fmtPlace } from "../format";
import { Moved, useTab } from "../state/routes";
import { QLink, useSet } from "../state/set";
import { ChallengersTab } from "./Challengers";
import { LobbyAdvice } from "./Lobby";
import { Pregame } from "./Pregame";
import { TryNext, WorkOnThis } from "./Profile";
import { OldStrategyTab } from "./Strategy";
import { TempoTab } from "./Tempo";

type Tab = "strategy" | "home" | "plan" | "tempo" | "habits" | "challengers" | "lobby" | "quiz";
const TABS: { value: Tab; label: string }[] = [
  { value: "strategy", label: "Strategy of 24 Dec" },
  { value: "home", label: "Work on this" },
  { value: "plan", label: "Plan" },
  { value: "tempo", label: "Levels & gold" },
  { value: "habits", label: "All habits" },
  { value: "challengers", label: "You vs challengers" },
  { value: "lobby", label: "Lobby advice" },
  { value: "quiz", label: "Quiz" },
];

/** One page. An address with a tab from before 28 December opens that tab among the old pages. */
export function ImprovePage() {
  const [params] = useSearchParams();
  const old = params.get("tab");
  if (old && old !== "strategy" && TABS.some((t) => t.value === old)) return <Moved to="/improve/old" tab={old} />;
  return (
    <Page title="Strategy" sub="Read it before you queue, never during a game.">
      <Pregame />
      <p><QLink className="more-link" to="/improve/old">Old pages, untested, replaced 28 Dec →</QLink></p>
    </Page>
  );
}

/** Everything the one page replaced. Kept as it was, so nothing is lost. */
export function OldPages() {
  const { tab, choose } = useTab(TABS);
  return (
    <Page title="Old pages" sub="Untested, replaced 28 Dec. They can disagree with the page to read before a game.">
      <p><QLink className="more-link" to="/improve">← The page to read before a game</QLink></p>
      <Tabs label="Section" value={tab} onChange={choose} options={TABS} />
      {tab === "strategy" && <OldStrategyTab />}
      {tab === "home" && <HomeTab />}
      {tab === "plan" && <PlanTab />}
      {tab === "tempo" && <TempoTab />}
      {tab === "habits" && <HabitsTab />}
      {tab === "challengers" && <ChallengersTab />}
      {tab === "lobby" && <LobbyAdvice />}
      {tab === "quiz" && <QuizTab />}
    </Page>
  );
}

/** The two advice cards that were on Home. */
function HomeTab() {
  const { path } = useSet();
  const p = useApi<Profile>(path("/api/profile"));
  const m = useApi<Record<string, unknown>>(path("/api/meta"));
  const next = useMemo(() => (m.data ? tryNext(normalizeMeta(m.data).comps) : null), [m.data]);
  return (
    <>
      <Async state={p}>{(x) => <WorkOnThis advice={x.advice} />}</Async>
      {next && <TryNext c={next} />}
    </>
  );
}

// --- Plan -----------------------------------------------------------------------------------------

/** Plan and quiz come from the whole history (the API takes no set), so say so next to the set picker's choice. */
function AllGamesNote({ games }: { games?: number | null }) {
  const { label } = useSet();
  return (
    <p className="scope-note" role="note">
      <span aria-hidden>ⓘ</span> All your games{games ? ` (${games})` : ""}, every set: this tab does not follow
      the set picker{label ? ` (${label})` : ""}.
    </p>
  );
}

function PlanTab() {
  const s = useApi<Plan>("/api/plan");
  return <Async state={s}>{(p) => <PlanView p={p} />}</Async>;
}

function PlanView({ p }: { p: Plan }) {
  const levels = p.levels.filter((l) => l[1] != null || l[2] != null);
  return (
    <>
      <AllGamesNote games={p.games} />
      <h2 className="section">Three things for the next game</h2>
      {p.habits.length ? (
        <div className="habit-cards">
          {p.habits.map((h, i) => <HabitCard key={h.key} h={h} n={i + 1} />)}
        </div>
      ) : <Card><Empty>No costly habit found in your games. Keep playing the way you do.</Empty></Card>}
      <div className="grid-2">
        <ChartCard title="Level pace" sub="Average level at each stage: you vs the lobby's top 4"
          legend={<Legend items={[{ label: "You", color: "var(--c1)" }, { label: "Lobby top 4", color: "var(--c2)" }]} />}
          table={{
            rowKey: (l) => l[0], caption: "Level pace", rows: levels,
            columns: [
              { key: "s", label: "Stage", render: (l) => l[0] },
              { key: "m", label: "You", numeric: true, render: (l) => l[1]?.toFixed(1) ?? "—" },
              { key: "r", label: "Lobby top 4", numeric: true, render: (l) => l[2]?.toFixed(1) ?? "—" },
              { key: "n", label: "Boards", numeric: true, render: (l) => l[3] },
            ],
          }}>
          {levels.length ? (
            <LineChart ariaLabel="Level pace, you vs lobby top 4" labels={levels.map((l) => l[0])} height={220} markers
              fmt={(v) => v.toFixed(1)} include={[3]} tipTitle={(i) => `Stage ${levels[i][0]}`}
              series={[
                { key: "you", label: "You", color: "var(--c1)", values: levels.map((l) => l[1]) },
                { key: "top", label: "Lobby top 4", color: "var(--c2)", values: levels.map((l) => l[2]) },
              ]} />
          ) : <Empty>No level data yet.</Empty>}
        </ChartCard>
        <Card title="Your comps" sub="Keep at 4.0 or better over 3+ games; drop at 5.0 or worse">
          <DataTable dense rowKey={(r) => r.comp} rows={p.yours} caption="Your comps"
            initialSort={{ key: "games", dir: "desc" }}
            columns={[
              { key: "comp", label: "Comp", sort: (r) => r.comp, render: (r) => r.comp },
              { key: "games", label: "Games", numeric: true, sort: (r) => r.games, render: (r) => r.games },
              { key: "place", label: "You", title: "Your average place", numeric: true, sort: (r) => r.place, render: (r) => fmtPlace(r.place) },
              { key: "top", label: "Top players", title: "Top players' average place on it", numeric: true, sort: (r) => r.top,
                render: (r) => (r.top == null ? "—" : <span title={`${r.top_n} boards`}>{fmtPlace(r.top)}</span>) },
              { key: "verdict", label: "Verdict", sort: (r) => r.verdict, render: (r) => <Verdict v={r.verdict} /> },
            ]} />
        </Card>
      </div>
      <p><QLink className="more-link" to="/meta">What wins right now is on the Meta side →</QLink></p>
    </>
  );
}

/** What top players win with, one card per carry (the plan's own count of their final boards). */
export function CarryCards() {
  const s = useApi<Plan>("/api/plan");
  return (
    <Async state={s}>{(p) => (
      <>
        <p className="muted small">
          Set {p.set ?? "?"}, from {p.boards.toLocaleString("en")} top-player boards in {p.matches.toLocaleString("en")} matches
          {p.end ? `, up to ${fmtDay(p.end, true)}` : ""}.
        </p>
        <div className="comp-cards">
          {p.comps.map((c) => (
            <Card key={c.carry} className="comp-card"
              title={<UnitName id={c.carry} name={c.label} icon={c.carry_icon} />}
              sub={`${c.boards} boards · ${fmtPct(c.share, 0)} of the lobby`}>
              <dl className="kv">
                <div><dt>Avg place</dt><dd>{fmtPlace(c.place)}</dd></div>
                <div><dt>Top 4</dt><dd>{fmtPct(c.top4)}</dd></div>
                <div><dt>Level</dt><dd>{c.level?.toFixed(1) ?? "—"}</dd></div>
                <div><dt>Wider ladder</dt><dd title="tactics.tools average place, Diamond and up">{fmtPlace(c.wide)}</dd></div>
              </dl>
              <h3>Carry items</h3>
              <ul className="item-bars">
                {c.items.map(([name, share]) => (
                  <li key={name}>
                    <span>{name}</span>
                    <span className="bar-track"><span className="bar" style={{ width: `${share * 100}%` }} /></span>
                    <span className="num">{fmtPct(share)}</span>
                  </li>
                ))}
              </ul>
              <h3>Played with</h3>
              <p className="units">{c.units.join(" · ")}</p>
            </Card>
          ))}
        </div>
      </>
    )}</Async>
  );
}

function Verdict({ v }: { v: string }) {
  if (v === "keep") return <span className="status good"><span aria-hidden="true">✓</span> Keep</span>;
  if (v === "drop") return <span className="status critical"><span aria-hidden="true">✕</span> Drop</span>;
  return <span className="muted">too few games</span>;
}

function HabitCard({ h, n }: { h: Habit; n: number }) {
  return (
    <Card className="habit-card" title={<><span className="num-badge">{n}</span>{h.label}</>}
      sub={`In ${h.hit} of ${h.games} games (${fmtPct(h.share)}) · costs about ${h.per_game?.toFixed(2) ?? "—"} places a game`}>
      <p className="rule">{h.rule}</p>
      <PlaceDots ariaLabel={`Average place with and without: ${h.label}`} rows={[
        { key: "with", name: "With the habit", label: "With it", value: h.place_with, tip: [{ label: "Avg place", value: fmtPlace(h.place_with) }, { label: "Games", value: String(h.hit) }] },
        { key: "without", name: "Without the habit", label: "Without", value: h.place_without, tip: [{ label: "Avg place", value: fmtPlace(h.place_without) }, { label: "Games", value: String(h.games - h.hit) }] },
      ]} />
    </Card>
  );
}

// --- Quiz -----------------------------------------------------------------------------------------

function QuizTab() {
  const s = useApi<QuizQuestion[]>("/api/quiz");
  return (
    <>
      <AllGamesNote />
      <Async state={s}>{(q) => (q.length ? <Quiz questions={q} /> : <Card><Empty>No questions yet: play a few games first.</Empty></Card>)}</Async>
    </>
  );
}

export function Quiz({ questions }: { questions: QuizQuestion[] }) {
  const [picked, setPicked] = useState<Record<number, number>>({});
  const answered = Object.keys(picked).length;
  const right = Object.entries(picked).filter(([i, c]) => questions[Number(i)].answer === c).length;
  return (
    <>
      <div className="quiz-score card" role="status">
        <span className="score-big">{right}<span className="muted">/{questions.length}</span></span>
        <span>{answered === questions.length ? "All done." : `${answered} of ${questions.length} answered`}</span>
        {answered > 0 && <button type="button" className="btn" onClick={() => setPicked({})}>Start again</button>}
      </div>
      <ol className="quiz">
        {questions.map((q, i) => {
          const choice = picked[i];
          const done = choice !== undefined;
          return (
            <li key={i} className="card quiz-q">
              <div className="quiz-kind">{q.kind === "moment" ? "From your games" : "Game knowledge"}</div>
              <h3>{q.title}</h3>
              <p>{q.prompt}</p>
              <div className="choices" role="group" aria-label={`Answers to question ${i + 1}`}>
                {q.choices.map((c, k) => {
                  const state = !done ? "" : k === q.answer ? "right" : k === choice ? "wrong" : "dim";
                  return (
                    <button key={k} type="button" className={`choice ${state}`} disabled={done}
                      onClick={() => setPicked((p) => ({ ...p, [i]: k }))}>
                      {state === "right" && <span aria-hidden="true">✓ </span>}
                      {state === "wrong" && <span aria-hidden="true">✕ </span>}
                      {c}
                    </button>
                  );
                })}
              </div>
              {done && (
                <div className={choice === q.answer ? "why good" : "why critical"}>
                  <strong>{choice === q.answer ? "Right." : "Not quite."}</strong> {q.why}
                  {q.match_id && <> <QLink to={`/games/${encodeURIComponent(q.match_id)}`}>Open the game{q.round ? ` at ${q.round}` : ""} →</QLink></>}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </>
  );
}

// --- Habits ---------------------------------------------------------------------------------------

function HabitsTab() {
  const { path } = useSet();
  const s = useApi<Habits>(path("/api/habits"));
  return <Async state={s}>{(h) => (h.habits.length ? <HabitsView h={h} /> : <Card><Empty>No habit data yet.</Empty></Card>)}</Async>;
}

function HabitsView({ h }: { h: Habits }) {
  const [hover, setHover] = useState<number | null>(null);
  const weeks = h.weeks;
  const habits = [...h.habits].sort((a, b) => (b.per_game ?? 0) - (a.per_game ?? 0));
  return (
    <>
      <Card title="Your habits" sub="Places lost per game = how much worse you place with the habit, times how often it happens">
        <DataTable rowKey={(x) => x.key} rows={habits} caption="Habits" initialSort={{ key: "cost", dir: "desc" }}
          columns={[
            { key: "label", label: "Habit", sort: (x) => x.label, render: (x) => x.label },
            { key: "share", label: "How often", numeric: true, sort: (x) => x.share, render: (x) => `${fmtPct(x.share)} (${x.hit})` },
            { key: "with", label: "Place with", numeric: true, sort: (x) => x.place_with, render: (x) => fmtPlace(x.place_with) },
            { key: "without", label: "Without", numeric: true, sort: (x) => x.place_without, render: (x) => fmtPlace(x.place_without) },
            { key: "cost", label: "Places lost / game", numeric: true, sort: (x) => x.per_game,
              render: (x) => <span className={(x.per_game ?? 0) > 0 ? "" : "muted"}>{x.per_game?.toFixed(2) ?? "—"}</span> },
          ]} />
      </Card>
      {weeks.length >= 2 ? (
        <Card title="Week by week" sub="Share of games with each habit (lower is better). Hover one chart: all follow the same week">
          <div className="multiples four">
            <figure>
              <figcaption>Average place</figcaption>
              <LineChart labels={weeks.map((w) => w.monday)} height={150} hover={hover} onHover={setHover} markers
                ariaLabel="Average place by week" invert domain={[1, 8]} refs={[{ value: 4.5, label: "4.5" }]}
                fmt={(v) => v.toFixed(v % 1 ? 2 : 0)} tipTitle={(i) => `Week of ${weeks[i].monday} · ${weeks[i].games} games`}
                series={[{ key: "p", label: "Avg place", color: "var(--c1)", values: weeks.map((w) => w.avg_place) }]} />
            </figure>
            {habits.map((x) => (
              <figure key={x.key}>
                <figcaption>{x.label}</figcaption>
                <LineChart labels={weeks.map((w) => w.monday)} height={150} hover={hover} onHover={setHover} markers
                  ariaLabel={`${x.label}, share of games by week`} domain={[0, 1]}
                  fmt={(v) => fmtPct(v)} tipTitle={(i) => `Week of ${weeks[i].monday} · ${weeks[i].games} games`}
                  series={[{ key: x.key, label: "Share of games", color: "var(--c1)", values: weeks.map((w) => w.share[x.key] ?? null) }]} />
              </figure>
            ))}
          </div>
        </Card>
      ) : null}
    </>
  );
}
