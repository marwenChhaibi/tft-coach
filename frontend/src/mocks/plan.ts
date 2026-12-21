// The real plan page of 21 Dec 2026 (data/reports/plan.html), as plan.build() returns it.
import type { Plan } from "../api/types";
import habits from "./habits.json";

const c = (label: string, place: number, top4: number, boards: number, share: number, level: number,
  two: number, items: [string, number][], units: string[], wide: number) => ({
  carry: "TFT19_" + label.replace(/\W/g, ""), label: `${label} carry`, place, top4, boards, share, level,
  two_star: two, items, units, wide,
});

// The rule text plan.py writes per habit (the API sends it as `rule`).
const RULES: Record<string, string> = {
  streak: "Decide now: after 3 lost fights in a row with your health below the lobby's, the next gold goes into rolls or a level, not the bank.",
  levels: "Keep the lobby's level pace: 3 at 2-1, 6 at 3-2, 7 at 4-1, 7 at 4-2, 8 at 5-1.",
  ahead: "Levelling ahead only pays when the board wins. If you are ahead and still losing, roll for upgrades instead of the next level.",
  bank: "Interest stops at 50 gold. Going into a fight above 60 while losing is gold doing nothing.",
  empty: "Before each fight, count your units against your level: every slot filled.",
  held: "Slam components into items early; a component on the bench does nothing.",
  passed: "Buy copies of units you are keeping whenever you have 5+ gold.",
};

export const PLAN: Plan = {
  set: 19,
  end: 1797860543717,
  boards: 2240,
  matches: 707,
  games: 97,
  habits: habits.habits.filter((h) => (h.per_game ?? 0) > 0).slice(0, 3).map((h) => ({ ...h, rule: RULES[h.key] ?? "" })),
  levels: [["2-1", 3.45, 3.48, 331], ["3-2", 5.7, 5.63, 331], ["4-1", 6.94, 6.8, 331], ["4-2", 7.27, 7.1, 331],
    ["5-1", 8.11, 7.79, 319]],
  pace: { "2-1": 3.48, "3-2": 5.63, "4-1": 6.8, "4-2": 7.1, "5-1": 7.79 },
  comps: [
    c("Smeech", 2.05, 0.92, 76, 0.03, 9.4, 1, [["Sterak's Gage", 0.41], ["Hand Of Justice", 0.21], ["Edge of Night", 0.21]],
      ["Galio", "Mel", "Lucian", "Swain", "Yuumi", "Bard"], 3.07),
    c("Pyke", 2.78, 0.9, 98, 0.04, 9.2, 1, [["Thief's Gloves", 0.39], ["Edge of Night", 0.29], ["Hand Of Justice", 0.23]],
      ["Vayne", "Graves", "Zac", "Yorick", "Olaf", "Taric"], 4.18),
    c("Vladimir", 2.69, 0.85, 39, 0.02, 9.3, 0.97, [["Blue Buff", 0.49], ["Spear of Shojin", 0.49], ["Morellonomicon", 0.36]],
      ["Galio", "Thresh", "Jhin", "Lucian", "KSante", "Nasus"], 4.25),
    c("Nidalee", 2.89, 0.84, 55, 0.02, 9.2, 1, [["Jeweled Gauntlet", 0.55], ["Spear of Shojin", 0.27], ["Rabadon's Deathcap", 0.24]],
      ["Garen", "Leona", "KSante", "Ahri", "Galio", "Lucian"], 3.74),
    c("Evelynn", 3.18, 0.76, 131, 0.06, 8.0, 1, [["Nashor's Tooth", 0.47], ["Rabadon's Deathcap", 0.38], ["Hand Of Justice", 0.37]],
      ["Gragas", "Ekko", "Qiyana", "Kennen", "Graves", "KSante"], 4.23),
    c("Draven", 3.11, 0.7, 54, 0.02, 8.0, 1, [["Infinity Edge", 0.91], ["Spear of Shojin", 0.56], ["Striker's Flail", 0.31]],
      ["Braum", "Kaisa", "Illaoi", "Vayne", "Olaf", "Swain"], 4.34),
    c("Aphelios", 3.0, 0.8, 40, 0.02, 9.2, 0.98, [["Guinsoo's Rageblade", 0.92], ["Infinity Edge", 0.55], ["Kraken's Fury", 0.3]],
      ["KSante", "Alune", "Leona", "Yone", "Kayn", "Sett"], 4.69),
    c("Gwen", 3.0, 0.77, 31, 0.01, 9.2, 0.97, [["Void Staff", 0.35], ["Jeweled Gauntlet", 0.29], ["Morellonomicon", 0.26]],
      ["Shyvana", "Jinx", "Tibbers", "Annie", "Elise", "Miss Fortune"], 4.26),
  ],
  yours: [
    { comp: "Jinx carry", games: 5, place: 3.6, top: 4.9, top_n: 41, verdict: "keep" },
    { comp: "Aphelios carry", games: 3, place: 2.67, top: 3.0, top_n: 40, verdict: "keep" },
    { comp: "Ahri carry", games: 3, place: 4.0, top: 4.6, top_n: 33, verdict: "keep" },
    { comp: "Xayah carry", games: 3, place: 5.67, top: 5.7, top_n: 22, verdict: "drop" },
    { comp: "Mel carry", games: 3, place: 5.67, top: 4.6, top_n: 27, verdict: "drop" },
    { comp: "Nidalee carry", games: 2, place: 1.5, top: 2.9, top_n: 55, verdict: "" },
    { comp: "Mordekaiser carry", games: 2, place: 2.0, top: 3.1, top_n: 18, verdict: "" },
    { comp: "Alune carry", games: 2, place: 2.5, top: 6.0, top_n: 11, verdict: "" },
    { comp: "Gwen carry", games: 2, place: 2.5, top: 3.0, top_n: 31, verdict: "" },
    { comp: "Ziggs carry", games: 2, place: 3.0, top: null, top_n: 0, verdict: "" },
    { comp: "Zeri carry", games: 2, place: 4.0, top: 3.8, top_n: 14, verdict: "" },
  ],
};
