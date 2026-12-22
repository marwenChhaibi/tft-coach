import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { ItemRow, TraitChips, UnitAvatar, initials } from "../components/ui";
import { game, profile } from "../mocks/build";
import { REAL_ID } from "../mocks/real-game";
import { GameView } from "../pages/Game";
import { BestAndWorst, ProfileView } from "../pages/Profile";

describe("game pictures", () => {
  it("shows letters, never an image, when there is no icon", () => {
    const { container } = render(<UnitAvatar name="Miss Fortune" cost={4} stars={2} />);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText("MF")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Miss Fortune · 4-cost · 2 stars" })).toHaveClass("cost-4");
  });

  it("swaps a picture that fails to load for its letters", () => {
    const { container } = render(<UnitAvatar name="Jinx" icon="/api/assets/unit/TFT19_Jinx.png" cost={2} />);
    const img = container.querySelector("img")!;
    expect(img.getAttribute("src")).toBe("/api/assets/unit/TFT19_Jinx.png");
    fireEvent.error(img);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText("JI")).toBeInTheDocument();
  });

  it("takes item names or item refs", () => {
    render(<ItemRow items={["Infinity Edge", { id: "TFT_Item_BlueBuff", name: "Blue Buff", icon: null }]} />);
    expect(screen.getByRole("img", { name: "Infinity Edge" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Blue Buff" })).toBeInTheDocument();
    render(<ItemRow items={[]} />);
    expect(screen.getByText("no items")).toBeInTheDocument();
  });

  it("takes trait refs (comps trait_list) with their icons", () => {
    const { container } = render(<TraitChips traits={[{ id: "DA_Jazz19", name: "Jazz", icon: "/api/assets/trait/DA_Jazz19.png" }]} />);
    expect(container.querySelector("img")?.getAttribute("src")).toBe("/api/assets/trait/DA_Jazz19.png");
    expect(screen.getByText("Jazz")).toBeInTheDocument();
  });

  it("colours trait icons by tier", () => {
    render(<TraitChips traits={[{ name: "Sniper", tier: 2, style: 3 }]} />);
    expect(screen.getByRole("img", { name: "Sniper (gold)" })).toHaveClass("trait-pic", "gold");
  });

  it("makes two-letter badges", () => {
    expect(initials("Infinity Edge")).toBe("IE");
    expect(initials("Jinx")).toBe("JI");
    expect(initials("Hand Of Justice")).toBe("HJ");
    expect(initials("Guinsoo's Rageblade")).toBe("GR");
    expect(initials("")).toBe("?");
  });
});

describe("profile and game on the API's Round 2 shapes", () => {
  const wrap = (ui: React.ReactElement) =>
    render(<MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>{ui}</MemoryRouter>);

  it("says when the rank was never synced, and the job's error", () => {
    const p = { ...profile("19"), riot_id: null, region: null, rank: null, rank_at: null, rank_error: "Riot key expired" };
    wrap(<><ProfileView p={p} /><BestAndWorst p={p} label="Set 19" /></>);
    expect(screen.getByText("Your profile")).toBeInTheDocument();
    expect(screen.getByText("Rank not synced yet")).toBeInTheDocument();
    expect(screen.getByText("Riot key expired")).toBeInTheDocument();
  });

  it("flags a stale rank and keeps showing it", () => {
    const p = { ...profile("19"), rank_at: "2026-12-20T09:00:00+01:00", rank_stale: true, rank_checked_at: "2026-12-21T09:00:00+01:00" };
    wrap(<><ProfileView p={p} /><BestAndWorst p={p} label="Set 19" /></>);
    expect(screen.getByText("Gold II")).toBeInTheDocument();
    expect(screen.getByText(/failed: this rank may be out of date/)).toBeInTheDocument();
  });

  it("prefers item_list and augment_list refs over raw ids", () => {
    const g = game(REAL_ID)!;
    const board = g.rounds[g.rounds.length - 1].board.map((u, i) => i ? u : { ...u, items: ["TFT_Item_Raw"], item_list: [{ id: "TFT_Item_Raw", name: "Pretty Item", icon: null }] });
    wrap(<GameView g={{ ...g, board, augments: ["raw"], augment_list: [{ id: "A1", name: "Pretty Augment", icon: null }] }} />);
    expect(screen.getAllByRole("img", { name: "Pretty Item" }).length).toBeGreaterThan(0);
    expect(screen.queryByRole("img", { name: "TFT_Item_Raw" })).toBeNull();
    expect(screen.getByText("Pretty Augment")).toBeInTheDocument();
  });
});
