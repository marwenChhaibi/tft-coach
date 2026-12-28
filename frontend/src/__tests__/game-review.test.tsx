import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import App from "../App";
import { resetMode } from "../api/client";
import type { GameReviewPage } from "../api/types";
import { GameReviewView } from "../components/GameReview";
import { route } from "../mocks/build";

const page = () => structuredClone(route("/api/games/x/review")) as GameReviewPage;

beforeEach(() => resetMode("mock"));

describe("the rule, and what you did", () => {
  it("shows the three kinds of line, the label, and what is not known", () => {
    render(<GameReviewView r={page()} />);
    for (const t of ["Augments", "Encounter", "Positioning"]) expect(screen.getByRole("heading", { name: t })).toBeInTheDocument();
    const line = screen.getByText("Sample augment").closest("li")!;
    expect(within(line).getByText(/7 of 17 fights/)).toBeInTheDocument();
    expect(within(line).getByText("Arithmetic · not checked in games")).toBeInTheDocument();
    const none = screen.getByText("No rule for this yet.");
    expect(none.previousElementSibling).toHaveTextContent("Rule");
    expect(screen.getByText("Not noted at 4-2.")).toBeInTheDocument();
    expect(screen.getByText("A unit or item without a line on this card has no rule for this yet.")).toBeInTheDocument();
    expect(screen.getByText(/Not yet seen on a real game/)).toBeInTheDocument();
    expect(screen.queryByText(/The rules are for patch/)).toBeNull();
  });

  it("says when nothing was noted, no cells were recorded, or the patch differs", () => {
    render(<GameReviewView r={{ ...page(), lines: [], cells: false, patch: null }} />);
    expect(screen.getAllByText(/Not noted for this game/)).toHaveLength(2);
    expect(screen.getByText(/positions are not in this recording/)).toBeInTheDocument();
    expect(screen.getByText(/a patch that is not certain/)).toBeInTheDocument();
  });

  it("never leaves positioning empty as if nothing were wrong", () => {
    render(<GameReviewView r={{ ...page(), lines: [], cells: true }} />);
    expect(screen.getByText(/^No rule for this yet/)).toBeInTheDocument();
  });

  it("is on the page of a recorded game", async () => {
    const id = (route("/api/games") as { match_id: string }[])[0].match_id;
    render(<MemoryRouter initialEntries={[`/games/${encodeURIComponent(id)}`]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><App /></MemoryRouter>);
    expect(await screen.findByText("The rule, and what you did", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText("AI debrief")).toBeInTheDocument();
  });
});
