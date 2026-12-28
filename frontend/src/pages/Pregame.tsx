import { Fragment, type ReactNode } from "react";
import { NotFound, useApi } from "../api/client";
import type { PregameBlock, PregamePage } from "../api/types";
import { Async, Banner, Card } from "../components/ui";

/** The page to read before a game. Built by the backend from the text file (backend/app/pregame.py), never typed here. */
export function Pregame() {
  const page = useApi<PregamePage>("/api/pregame");
  if (page.error instanceof NotFound) return <Banner>The page is not here. It is copied from the reports folder by the task that runs every 30 minutes, and it only opens on this PC.</Banner>;
  return <Async state={page}>{(p) => <PregameView p={p} />}</Async>;
}

export function PregameView({ p }: { p: PregamePage }) {
  return (
    <>
      {p.old_patch && <Banner kind="warning"><strong>Written for {p.patch ? `patch ${p.patch}` : "an unknown patch"}.</strong> That is not surely the patch in play now, so read every number again.</Banner>}
      <Card title="How this page handles three things" sub="Augments, positioning, encounters">
        <dl className="handled">
          {p.handled.map((h) => <div key={h.topic}><dt>{h.topic}</dt><dd>{marks(h.says)}</dd></div>)}
        </dl>
      </Card>
      {p.sections.map((s) => (
        <Card key={s.title} title={s.title}>
          <div className="pregame">{s.blocks.map((b, i) => <Block key={i} b={b} caption={s.title} />)}</div>
        </Card>
      ))}
      <Card title="About this page"><div className="pregame">{p.intro.map((b, i) => <Block key={i} b={b} caption="About this page" />)}</div></Card>
    </>
  );
}

function Block({ b, caption }: { b: PregameBlock; caption: string }) {
  if ("text" in b) return <p>{marks(b.text)}</p>;
  return (
    <div>
      <div className="table-wrap">
        <table className="table dense">
          <caption className="sr-only">{caption}</caption>
          <thead><tr>{b.columns.map((c, i) => <th key={i} scope="col">{marks(c)}</th>)}</tr></thead>
          <tbody>{b.rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}>{marks(c)}</td>)}</tr>)}</tbody>
        </table>
      </div>
      {!b.labelled && <p className="muted small">This table carries no label of its own: see the lines around it.</p>}
    </div>
  );
}

/** **bold**, *italic* and `code` inside one line. */
function marks(text: string): ReactNode {
  return text.split(/(\*\*.+?\*\*|\*[^*]+\*|`[^`]+`)/).map((t, i) => {
    if (i % 2 === 0) return <Fragment key={i}>{t}</Fragment>;
    if (t.startsWith("**")) return <strong key={i}>{marks(t.slice(2, -2))}</strong>;
    return t.startsWith("`") ? <code key={i}>{t.slice(1, -1)}</code> : <em key={i}>{t.slice(1, -1)}</em>;
  });
}
