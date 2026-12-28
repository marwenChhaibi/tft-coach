import { Fragment, useState, type ReactNode } from "react";
import { NotFound, useApi } from "../api/client";
import type { PregameBlock, PregamePage } from "../api/types";
import { Async, Banner, Card } from "../components/ui";

/** The page to read before a game. Built by the backend from the text file (backend/app/pregame.py), never typed here. */
export function Pregame() {
  const page = useApi<PregamePage>("/api/pregame");
  if (page.error instanceof NotFound) return <Banner>The page is not here. It is copied from the reports folder by the task that runs every 30 minutes, and it only opens on this PC.</Banner>;
  return <Async state={page}>{(p) => <PregameView p={p} />}</Async>;
}

/** The short form first, how the three things are handled right under it, everything else folded. */
export function PregameView({ p }: { p: PregamePage }) {
  const short = p.sections.find((s) => /short form/i.test(s.title)) ?? p.sections[0];
  return (
    <>
      {p.old_patch && <Banner kind="warning"><strong>Written for {p.patch ? `patch ${p.patch}` : "an unknown patch"}.</strong> That is not surely the patch in play now, so read every number again.</Banner>}
      {short && <Card title={short.title}><Blocks blocks={short.blocks} caption={short.title} /></Card>}
      <Card title="How this page handles three things" sub="Augments, positioning, encounters">
        <dl className="handled">
          {p.handled.map((h) => <div key={h.topic}><dt>{h.topic}</dt><dd>{marks(h.says)}</dd></div>)}
        </dl>
      </Card>
      {[...p.sections.filter((s) => s !== short), { title: "About this page", blocks: p.intro }].map((s) => (
        <details key={s.title} className="card fold">
          <summary>{s.title}</summary>
          <Blocks blocks={s.blocks} caption={s.title} />
        </details>
      ))}
    </>
  );
}

function Blocks({ blocks, caption }: { blocks: PregameBlock[]; caption: string }) {
  return <div className="pregame">{blocks.map((b, i) => <Block key={i} b={b} caption={caption} />)}</div>;
}

function Block({ b, caption }: { b: PregameBlock; caption: string }) {
  const [from, setFrom] = useState(false);
  if ("text" in b) return <p>{marks(b.text)}</p>;
  const source = b.columns.indexOf("Source");
  const shown = (_: string, i: number) => from || i !== source;
  return (
    <div>
      <div className="table-wrap">
        <table className="table dense">
          <caption className="sr-only">{caption}</caption>
          <thead><tr>{b.columns.filter(shown).map((c, i) => <th key={i} scope="col">{marks(c)}</th>)}</tr></thead>
          <tbody>{b.rows.map((r, i) => <tr key={i}>{r.filter(shown).map((c, j) => <td key={j}>{marks(c)}</td>)}</tr>)}</tbody>
        </table>
      </div>
      {source >= 0 && <button type="button" className="linklike small" aria-expanded={from} onClick={() => setFrom(!from)}>{from ? "hide where from" : "where from"}</button>}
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
