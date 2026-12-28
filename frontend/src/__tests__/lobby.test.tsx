import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import App from "../App";
import { resetMode } from "../api/client";
import { lobbyStatus, normalizeGameLobby, normalizeLobby } from "../api/lobby";
import { gameLobby, lobby, route } from "../mocks/build";
import { LobbyView } from "../pages/Lobby";

const renderAt = (url: string) => render(
  <MemoryRouter initialEntries={[url]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><App /></MemoryRouter>,
);
const wrap = (ui: React.ReactElement) => render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>{ui}</MemoryRouter>);

beforeEach(() => resetMode("mock"));

const comp = (key: string, extra: Record<string, unknown> = {}) => ({
  comp: key, name: key, carry: key, carry_name: key, carry_icon: null, traits: [],
  lobby_games: 4, lobby_play_rate: 0.1, lobby_avg_place: 4.5, challenger_avg_place: 4.2, ...extra,
});

describe("lobby data", () => {
  it("the mock is routed for the lobby and a game's lobby", () => {
    expect(route("/api/lobby?set=19")).toEqual(lobby("19"));
    const g = route("/api/games/MOCK_097/lobby") as Record<string, any>;
    expect(g.players).toHaveLength(8);
  });

  it("reads the draft shape: open and crowded listed by key, percents as shares", () => {
    const l = normalizeLobby({
      games: 20,
      comps: [comp("a", { lobby_play_rate: 12 }), comp("b"), comp("c")],
      open: ["a"], crowded: ["b"],
      contest: [{ contested: 3, games: 2, avg_place: 6, baseline_avg_place: 5 }, { contested: 0, games: 9, avg_place: 4, baseline_avg_place: 4.4 }],
      rule: "  ",
    });
    expect(l.open.map((c) => c.key)).toEqual(["a"]);
    expect(l.comps.find((c) => c.key === "b")?.status).toBe("crowded");
    expect(l.comps.find((c) => c.key === "c")?.status).toBeNull();
    expect(l.comps[0].lobby_play_rate).toBeCloseTo(0.12);
    expect(l.contest.map((r) => r.contested)).toEqual([0, 2]);
    expect(l.rule).toBeNull();
    expect(lobbyStatus(l, "a")?.status).toBe("open");
    expect(lobbyStatus(l, "c")).toBeNull();
    expect(lobbyStatus(undefined, "a")).toBeNull();
  });

  it("merges a timeline given as winner/you lists and sorts players", () => {
    const g = normalizeGameLobby({
      players: [{ placement: 2, is_you: true, units: [] }, { placement: 1, units: [], contested_you: true }],
      timeline: { winner: [{ round: "3-2", level: 6 }], you: [{ round: "3-2", level: 5 }] },
    });
    expect(g.players.map((p) => p.placement)).toEqual([1, 2]);
    expect(g.timeline).toEqual([{ round: "3-2", winner: expect.objectContaining({ level: 6 }), you: expect.objectContaining({ level: 5 }) }]);
  });
});

describe("backend lobby shape (tftcoach/lobby.py)", () => {
  const meta = (carry: string, extra: Record<string, unknown> = {}) => ({
    carry, carry_name: carry, icon: null, play_rate: 0.1, games: 5, avg_place: 4.5, top4_rate: 0.5,
    challenger: { games: 30, avg_place: 4.1, top4_rate: 0.55 }, diamond: null, yours: null, ...extra,
  });
  const raw = {
    games: 10, players: 82,
    lobby_meta: [meta("a"), meta("b"), meta("c", { challenger: null, diamond: { games: 900, avg_place: 4.3, top4_rate: 0.5 } })],
    open_comps: [
      { carry: "z", carry_name: "Zyra", icon: "z.png", score: 0.4, strength: 0.6, strength_from: "diamond", lobby_play_rate: 0, lobby_games: 0,
        yours: { games: 0, avg_place: null, top4_rate: null }, challenger: null, diamond: { games: 500, avg_place: 4.2, top4_rate: 0.6 } },
      { carry: "a", carry_name: "a", icon: null, score: 0.3, strength: 0.55, strength_from: "challenger", lobby_play_rate: 0.1, lobby_games: 5,
        yours: { games: 2, avg_place: 3, top4_rate: 1 }, challenger: { games: 30, avg_place: 4.1, top4_rate: 0.55 }, diamond: null },
    ],
    crowded_comps: [{ carry: "b", carry_name: "b", icon: null, lobby_play_rate: 0.1, lobby_games: 5, challenger: { games: 30, avg_place: 4.1 } }],
    contest: {
      buckets: {
        end: { you: { "0": { games: 6, avg_place: 4 }, "1": { games: 3, avg_place: 5 }, "2+": { games: 1, avg_place: 7 } },
          everyone: { "0": { games: 50, avg_place: 4.4 }, "1": { games: 20, avg_place: 4.6 }, "2+": { games: 5, avg_place: 5 } } },
        "3-2": { you: { "0": { games: 4, avg_place: 4.2 } }, everyone: { "0": { games: 40, avg_place: 4.4 } } },
        "4-1": { you: { "0": { games: 4, avg_place: 3.9 }, "2+": { games: 2, avg_place: 6 } }, everyone: {} },
      },
      rule: { stage: "4-1", text: "Pivot at 4-1 when two others hold your carry." },
    },
    beat_you: {
      games: 10,
      comps: [{ carry: "b", carry_name: "b", icon: null, times_above_you: 4, share_of_your_games: 0.4, avg_place: 2.25,
        stages: { "4-1": { games: 3, level: 7.67, two_stars: 5, units: 7, board_value: 40 }, "3-2": { games: 3, level: 6, two_stars: 3, units: 6, board_value: 22 }, "4-5": { games: 0, level: null, two_stars: null, units: null, board_value: null } } }],
      stages: { "3-2": { you: { games: 8, level: 5.5, two_stars: 2, units: 5, board_value: 15 }, above_you: { games: 0, level: null } }, "4-1": { you: { games: 8, level: 7, two_stars: 3, units: 7, board_value: 28 }, above_you: { games: 20, level: 7.2, two_stars: 3.5, units: 7, board_value: 30.25 } } },
    },
  };

  it("maps lobby_meta, open_comps and crowded_comps, and plots an open comp nobody played", () => {
    const l = normalizeLobby(raw);
    expect(l.others).toBe(72);
    expect(l.open.map((c) => c.key)).toEqual(["z", "a"]);
    expect(l.open[0]).toMatchObject({ strength_from: "diamond", challenger_avg_place: 4.2, lobby_play_rate: 0 });
    expect(l.open[0].carry.icon).toBe("z.png");
    expect(l.open[1].yours?.games).toBe(2);
    expect(l.comps.map((c) => c.key)).toEqual(["a", "b", "c", "z"]);
    expect(l.comps.find((c) => c.key === "c")).toMatchObject({ strength_from: "diamond", challenger_avg_place: 4.3, status: null });
    expect(lobbyStatus(l, "b")?.status).toBe("crowded");
  });

  it("turns contest buckets into stages and opens on the rule's stage", () => {
    const l = normalizeLobby(raw);
    expect(l.contest_stages.map((s) => s.stage)).toEqual(["3-2", "4-1", "end"]);
    expect(l.contest_stage).toBe("4-1");
    expect(l.contest).toEqual([
      { contested: 0, games: 4, avg_place: 3.9, baseline_avg_place: null },
      { contested: 1, games: 0, avg_place: null, baseline_avg_place: null },
      { contested: 2, games: 2, avg_place: 6, baseline_avg_place: null },
    ]);
    expect(l.rule).toBe("Pivot at 4-1 when two others hold your carry.");
    expect(normalizeLobby({ ...raw, contest: { ...raw.contest, rule: { stage: "end", text: null } } }).rule).toBeNull();
  });

  it("builds who-beats-you rounds from beat_you stages against his own", () => {
    const [b] = normalizeLobby(raw).beaten_by;
    expect(b.comp.key).toBe("b");
    expect(b.times).toBe(4);
    expect(b.avg_place).toBe(2.25);
    expect(b.rounds).toEqual([
      { round: "3-2", winner: { level: 6, two_stars: 3, board_cost: 22 }, you: { level: 5.5, two_stars: 2, board_cost: 15 } },
      { round: "4-1", winner: { level: 7.67, two_stars: 5, board_cost: 40 }, you: { level: 7, two_stars: 3, board_cost: 28 } },
    ]);
  });

  it("drops per-comp stages with no boards, and keeps every board above him by round", () => {
    const l = normalizeLobby(raw);
    expect(l.beaten_by[0].rounds.map((r) => r.round)).toEqual(["3-2", "4-1"]);
    expect(l.beaten_all).toEqual([{ round: "4-1", winner: { level: 7.2, two_stars: 3.5, board_cost: 30.25 }, you: { level: 7, two_stars: 3, board_cost: 28 } }]);
  });

  it("with too few games there is no rule, only counts, and the card says so", () => {
    const counts = { "3-2": { "0": 7, "1": 3, "2+": 0 }, end: { "0": 6, "1": 4, "2+": 0 } };
    const l = normalizeLobby({ ...raw, contest: { ...raw.contest, rule: { stage: null, text: null, counts } } });
    expect(l.rule).toBeNull();
    expect(l.rule_counts).toEqual(counts);
    expect(l.contest_stage).toBe("end");
    wrap(<><LobbyView lobby={l} advice /><LobbyView lobby={l} /></>);
    expect(screen.getByText(/On final boards, your games: 6 with none seen, 4 with 1 other seen, 0 with 2\+ others seen/)).toBeInTheDocument();
    expect(screen.getByText("Every board above yours")).toBeInTheDocument();
  });

  it("reads a game lobby: you, contested_with_you, units by id, timeline them", () => {
    const g = normalizeGameLobby({
      compared_with: "P2", compared_with_placement: 2, your_units: 8,
      players: [
        { placement: 1, you: true, name: "Me", carry: "a", carry_name: "a", icon: null, level: 9, traits: [],
          units: [{ id: "TFT19_A", name: "A", icon: null, cost: 4, stars: 2, items: [{ id: "i", name: "I", icon: null }] }], contested_with_you: false },
        { placement: 2, you: false, name: "P2", carry: "a", carry_name: "a", icon: null, level: 8, traits: [], units: [], contested_with_you: true,
          contested_by: ["units"], shared_units: [{ id: "TFT19_A", name: "A" }, { id: "TFT19_B" }] },
      ],
      timeline: [{ round: "4-1", you: { level: 7, two_stars: 3, units: 7, board_value: 30 }, them: { level: 8, two_stars: 4, units: 8, board_value: 41 } }],
    });
    expect(g.players[0]).toMatchObject({ is_you: true, contested_you: false });
    expect(g.players[0].units[0]).toMatchObject({ unit: "TFT19_A", stars: 2 });
    expect(g.players[1].contested_you).toBe(true);
    expect([g.players[0].shared_units, g.players[1].shared_units, g.your_units]).toEqual([[], ["A", "TFT19_B"], 8]);
    expect(g.compared_place).toBe(2);
    expect(g.timeline[0]).toEqual({ round: "4-1", winner: { level: 8, two_stars: 4, board_cost: 41 }, you: { level: 7, two_stars: 3, board_cost: 30 } });
  });
});

describe("lobby screen", () => {
  it("shows the cards, the contest chart with its rule, and a labelled scatter with a table", () => {
    const l = normalizeLobby(lobby("19"));
    wrap(<><LobbyView lobby={l} advice /><LobbyView lobby={l} /></>);
    expect(screen.getByText("Open in your lobbies")).toBeInTheDocument();
    expect(screen.getByText("Crowded in your lobbies")).toBeInTheDocument();
    if (l.rule) expect(screen.getByText(l.rule)).toBeInTheDocument();
    expect(screen.getByText("Who beats you")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Lobby play rate against challenger/ })).toBeInTheDocument();
    const card = screen.getByText("Strong and open").closest(".card") as HTMLElement;
    fireEvent.click(within(card).getByRole("button", { name: /table/i }));
    expect(within(card).getByRole("table")).toBeInTheDocument();
    expect(within(card).getAllByRole("row").length).toBe(l.comps.length + 1);
  });

  it("the contest chart opens on the rule's stage and switches stage", () => {
    const l = normalizeLobby(lobby("19"));
    wrap(<LobbyView lobby={l} />);
    const card = screen.getByText("When others play your carry").closest(".card") as HTMLElement;
    expect(within(card).getByRole("tab", { name: "At 4-1" })).toHaveAttribute("aria-selected", "true");
    fireEvent.click(within(card).getByRole("tab", { name: "Final board" }));
    expect(within(card).getByRole("tab", { name: "Final board" })).toHaveAttribute("aria-selected", "true");
    expect(within(card).getByText(/on their final board/)).toBeInTheDocument();
  });

  it("is in the nav and loads from the mock", async () => {
    const old = renderAt("/improve/old?tab=lobby");
    expect(await screen.findByText("Open in your lobbies", {}, { timeout: 5000 })).toBeInTheDocument();
    old.unmount();
    renderAt("/lobby");
    expect(await screen.findByText("Who beats you", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByText("Open in your lobbies")).toBeNull();
    expect(screen.getByRole("link", { name: "Your lobbies" })).toBeInTheDocument();
  });

  it("the game page lists the 8 players and who contested him", async () => {
    renderAt("/games/MOCK_097");
    expect(await screen.findByText("You", { selector: "strong" }, { timeout: 5000 })).toBeInTheDocument();
    const raw = gameLobby("MOCK_097")!;
    const contested = raw.players.filter((p: { contested_with_you?: boolean }) => p.contested_with_you).length;
    expect(screen.queryAllByText("seen with your units")).toHaveLength(contested);
    expect(screen.getAllByText(/Boards can be incomplete/)).toHaveLength(1);
    expect(document.body.textContent).not.toMatch(/uncontested|contested you/i);
  });

  it("meta comp cards carry an open or crowded chip", async () => {
    renderAt("/meta");
    const chips = await screen.findAllByText(/(Open|Crowded) in your lobbies/, {}, { timeout: 5000 });
    expect(chips.length).toBeGreaterThan(0);
  });
});
