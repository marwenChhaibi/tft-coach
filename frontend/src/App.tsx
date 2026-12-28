import { useEffect, useRef } from "react";
import { Link, NavLink, Route, Routes, useLocation, useNavigationType } from "react-router-dom";
import { useMode } from "./api/client";
import { Banner } from "./components/ui";
import { Moved, MovedStats } from "./state/routes";
import { ALL, SetsProvider, setParam, useCarry, useSet } from "./state/set";
import { ThemeToggle } from "./state/theme";
import { fmtDay } from "./format";
import { ProfilePage } from "./pages/Profile";
import { GamesPage } from "./pages/Games";
import { GamePage } from "./pages/Game";
import { MinePage } from "./pages/Mine";
import { ImprovePage, OldPages } from "./pages/Improve";
import { MetaPage } from "./pages/Meta";
import { MetaUnitsPage } from "./pages/MetaUnits";
import { MetaBoardsPage } from "./pages/MetaBoards";
import { LobbyPage } from "./pages/Lobby";

type Side = "you" | "meta";
/** Two sides: your own games, and what everybody plays. Each page answers one question. */
const NAV: Record<Side, { to: string; label: string; hint: string; end?: boolean }[]> = {
  you: [
    { to: "/", label: "Home", hint: "Where you stand, your two habits", end: true },
    { to: "/games", label: "Games", hint: "Every game and your trends" },
    { to: "/mine", label: "My comps & units", hint: "What works for you" },
    { to: "/improve", label: "Improve", hint: "The one page before you queue" },
  ],
  meta: [
    { to: "/meta", label: "Comps", hint: "What to play now", end: true },
    { to: "/meta/units", label: "Units & items", hint: "What is strong, and on whom" },
    { to: "/meta/boards", label: "Openers & boards", hint: "Best start, best board per level" },
    { to: "/meta/lobby", label: "Your lobbies", hint: "What the others in your games play" },
  ],
};

function SetPicker() {
  const { sets, value, choose, info } = useSet();
  if (!sets) return <div className="set-picker skeleton" />;
  return (
    <label className="set-picker">
      <span className="sr-only">Set</span>
      <select value={value ?? ""} onChange={(e) => choose(e.target.value)} aria-label="Set">
        {sets.map((s) => (
          <option key={setParam(s)} value={setParam(s)}>{s.label} · {s.games} games</option>
        ))}
        <option value={ALL}>All sets · {sets.reduce((a, s) => a + s.games, 0)} games</option>
      </select>
      {info && info.first != null && <span className="set-range">{fmtDay(info.first)} – {fmtDay(info.last, true)}</span>}
    </label>
  );
}

function Nav() {
  const carry = useCarry();
  const { pathname } = useLocation();
  const side: Side = /^\/meta(\/|$)/.test(pathname) ? "meta" : "you";
  return (
    <nav className="nav" aria-label="Screens">
      <div className="sides">
        {([["you", "/", "You"], ["meta", "/meta", "Meta"]] as const).map(([key, to, label]) => (
          <Link key={key} to={`${to}${carry}`} className={key === side ? "on" : undefined} aria-current={key === side ? "true" : undefined}>{label}</Link>
        ))}
      </div>
      <div className="nav-links">
        {NAV[side].map((n) => (
          <NavLink key={n.to} to={`${n.to}${carry}`} end={n.end} aria-label={n.label} aria-describedby={`hint-${n.to}`}
            className={({ isActive }) => (isActive ? "on" : undefined)}>
            {n.label}
            <small id={`hint-${n.to}`}>{n.hint}</small>
          </NavLink>
        ))}
      </div>
    </nav>
  );
}

/** A new page starts at its top. Going back, or a new choice on the same page, keeps the position. */
function ScrollTop() {
  const { pathname } = useLocation();
  const type = useNavigationType();
  const last = useRef(pathname);
  useEffect(() => {
    if (last.current === pathname) return;
    last.current = pathname;
    if (type !== "POP") document.documentElement.scrollTop = 0;
  }, [pathname, type]);
  return null;
}

export default function App() {
  const mode = useMode();
  return (
    <SetsProvider>
      <div className="shell">
        <aside className="side">
          <a className="brand" href="/" aria-label="TFT coach home">
            <img src="/favicon.svg" alt="" width={28} height={28} />
            <span>TFT coach</span>
          </a>
          <Nav />
          <p className="side-note">Before or after a game only. Nothing here runs while you play.</p>
        </aside>
        <div className="main">
          <header className="topbar">
            <SetPicker />
            <ThemeToggle />
          </header>
          {mode === "mock" && (
            <Banner>
              <strong>Sample data.</strong> The coach API is not running, so this shows bundled sample numbers
              (real games and places; boards, rounds and challenger stats are generated).
            </Banner>
          )}
          <main>
            <ScrollTop />
            <Routes>
              <Route path="/" element={<ProfilePage />} />
              <Route path="/games" element={<GamesPage />} />
              <Route path="/games/:id" element={<GamePage />} />
              <Route path="/mine" element={<MinePage />} />
              <Route path="/improve" element={<ImprovePage />} />
              <Route path="/improve/old" element={<OldPages />} />
              <Route path="/meta" element={<MetaPage />} />
              <Route path="/meta/units" element={<MetaUnitsPage />} />
              <Route path="/meta/boards" element={<MetaBoardsPage />} />
              <Route path="/meta/lobby" element={<LobbyPage />} />
              {/* addresses from before the two sides */}
              <Route path="/overview" element={<Moved to="/games" tab="trends" />} />
              <Route path="/units" element={<Moved to="/mine" tab="units" />} />
              <Route path="/items" element={<Moved to="/mine" tab="items" />} />
              <Route path="/comps" element={<Moved to="/mine" tab={(t) => t ?? "comps"} />} />
              <Route path="/challengers" element={<Moved to="/improve/old" tab="challengers" />} />
              <Route path="/prepare" element={<Moved to="/improve/old" tab={(t) => t ?? "plan"} />} />
              <Route path="/lobby" element={<Moved to="/meta/lobby" />} />
              <Route path="/stats" element={<MovedStats />} />
              <Route path="*" element={<Banner kind="warning">No such page.</Banner>} />
            </Routes>
          </main>
        </div>
      </div>
    </SetsProvider>
  );
}
