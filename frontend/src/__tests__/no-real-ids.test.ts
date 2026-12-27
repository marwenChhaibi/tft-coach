/// <reference types="vite/client" />
// The repo is public: a real match ID in the sample data lets anyone look up the game and its players.
import { RAW_GAMES } from "../mocks/raw";
import { REAL_ID } from "../mocks/real-game";
import moments from "../mocks/moments.json";

const FILES: Record<string, string> = {
  ...import.meta.glob("../mocks/**/*", { query: "?raw", import: "default", eager: true }),
  ...import.meta.glob("./**/*", { query: "?raw", import: "default", eager: true }),
} as Record<string, string>;

const REAL_LOOKING = [
  /[A-Z]{2,4}\d?_\d{6,}/g, // Riot match id: server, underscore, long number
  /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/gi, // recorder id for games without a Riot one
  /\b[78]\d{9}\b/g, // the number alone
  /[\w-]{78}/g, // puuid
];
const realLooking = (text: string) => REAL_LOOKING.flatMap((re) => text.match(re) ?? []);

describe("sample data holds no real match IDs", () => {
  it("spots each kind of real-looking ID", () => {
    // Built from pieces, so this file passes its own check.
    const n = "7".repeat(10);
    const uuid = ["a".repeat(8), "b".repeat(4), "c".repeat(4), "d".repeat(4), "e".repeat(12)].join("-");
    for (const id of [`EUW1_${n}`, `KR_${n}`, uuid, n, "x".repeat(78)]) expect(realLooking(id)).not.toEqual([]);
    expect(realLooking("MOCK_097")).toEqual([]);
  });
  it("finds none in the mocks or the tests", () => {
    expect(Object.keys(FILES)).toEqual(expect.arrayContaining(["../mocks/raw.ts", "../mocks/moments.json"]));
    // File and count only: a failure must not print the ID into a public log.
    const bad = Object.entries(FILES).map(([f, text]) => [f, realLooking(text).length]).filter(([, n]) => n);
    expect(bad).toEqual([]);
  });
  it("made-up IDs are unique and every link points at a listed game", () => {
    const ids = RAW_GAMES.map((g) => g[0]);
    for (const id of ids) expect(id).toMatch(/^MOCK_\d{3}$/);
    expect(new Set(ids).size).toBe(ids.length);
    for (const id of [REAL_ID, ...moments.map((m) => m.match_id)]) expect(ids).toContain(id);
  });
});
