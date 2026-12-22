import { NavLink, Route, Routes } from "react-router-dom";
import { useMode } from "./api/client";
import { Banner } from "./components/ui";
import { ALL, SetsProvider, setParam, useCarry, useSet } from "./state/set";
import { ThemeToggle } from "./state/theme";
import { fmtDay } from "./format";
import { Overview } from "./pages/Overview";
import { GamesPage } from "./pages/Games";
import { GamePage } from "./pages/Game";
import { UnitsPage } from "./pages/Units";
import { ItemsPage } from "./pages/Items";
import { ProfilePage } from "./pages/Profile";
import { MetaPage } from "./pages/Meta";
import { StatsPage } from "./pages/Stats";
import { LobbyPage } from "./pages/Lobby";
import { CompsPage } from "./pages/Comps";
import { ChallengersPage } from "./pages/Challengers";
import { PreparePage } from "./pages/Prepare";

const NAV = [
  { to: "/", label: "Profile", end: true },
  { to: "/meta", label: "Meta" },
  { to: "/stats", label: "Stats" },
  { to: "/lobby", label: "Lobby" },
  { to: "/overview", label: "Overview" },
  { to: "/games", label: "Games" },
  { to: "/units", label: "Units" },
  { to: "/items", label: "Items" },
  { to: "/comps", label: "Comps & traits" },
  { to: "/challengers", label: "You vs challengers" },
  { to: "/prepare", label: "Plan & practice" },
];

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
  return (
    <nav className="nav" aria-label="Screens">
      {NAV.map((n) => (
        <NavLink key={n.to} to={`${n.to}${carry}`} end={n.end} className={({ isActive }) => (isActive ? "on" : undefined)}>
          {n.label}
        </NavLink>
      ))}
    </nav>
  );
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
            <Routes>
              <Route path="/" element={<ProfilePage />} />
              <Route path="/meta" element={<MetaPage />} />
              <Route path="/stats" element={<StatsPage />} />
              <Route path="/lobby" element={<LobbyPage />} />
              <Route path="/overview" element={<Overview />} />
              <Route path="/games" element={<GamesPage />} />
              <Route path="/games/:id" element={<GamePage />} />
              <Route path="/units" element={<UnitsPage />} />
              <Route path="/items" element={<ItemsPage />} />
              <Route path="/comps" element={<CompsPage />} />
              <Route path="/challengers" element={<ChallengersPage />} />
              <Route path="/prepare" element={<PreparePage />} />
              <Route path="*" element={<Banner kind="warning">No such page.</Banner>} />
            </Routes>
          </main>
        </div>
      </div>
    </SetsProvider>
  );
}
