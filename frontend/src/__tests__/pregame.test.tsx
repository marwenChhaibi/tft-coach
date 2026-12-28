import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import App from "../App";
import { resetMode } from "../api/client";
import type { PregamePage } from "../api/types";
import { route } from "../mocks/build";
import { PregameView } from "../pages/Pregame";

const renderAt = (url: string) => render(
  <MemoryRouter initialEntries={[url]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><App /></MemoryRouter>,
);
const page = () => structuredClone(route("/api/pregame")) as PregamePage;

beforeEach(() => resetMode("mock"));

describe("the page to read before a game", () => {
  it("shows each line with its label, the source behind a link, and how the three things are handled", () => {
    render(<PregameView p={page()} />);
    const at = (t: RegExp) => screen.getByText(t).compareDocumentPosition(screen.getByText("How this page handles three things"));
    expect(at(/Sample line one/) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText("Sample line one").closest("details")).toBeNull();
    expect(screen.getByText("Augments", { selector: "dt" }).closest("details")).toBeNull();
    expect(screen.getByText("About this page", { selector: "summary" }).closest("details")).not.toHaveAttribute("open");
    const row = screen.getByText("Sample line one").closest("tr")!;
    expect(within(row).getAllByRole("cell").map((c) => c.textContent)).toEqual(["Sample line one", "Opinion"]);
    fireEvent.click(screen.getAllByRole("button", { name: "where from" })[0]);
    expect(within(row).getAllByRole("cell").map((c) => c.textContent)).toEqual(["Sample line one", "Opinion", "sample.md"]);
    for (const t of ["Augments", "Positioning", "Encounters"]) expect(screen.getByText(t, { selector: "dt" })).toBeInTheDocument();
    expect(screen.getAllByText(/no label of its own/)).toHaveLength(1);
    expect(screen.queryByText(/read every number again/)).toBeNull();
  });

  it("warns when the page was written for another patch", () => {
    render(<PregameView p={{ ...page(), old_patch: true }} />);
    expect(screen.getByText(/read every number again/)).toBeInTheDocument();
  });

  it("Home has one habit system and one page; the rest is behind one link", async () => {
    const { unmount } = renderAt("/");
    expect(await screen.findByRole("link", { name: /Read it/ }, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByText("Work on this")).toBeNull();
    expect(screen.queryByRole("link", { name: /See the comp/ })).toBeNull();
    unmount();
    renderAt("/improve");
    expect(await screen.findByText("Sample line one", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.queryByRole("tab")).toBeNull();
    expect(screen.getByRole("link", { name: /Old pages, untested, replaced 28 Dec/ })).toBeInTheDocument();
  });
});
