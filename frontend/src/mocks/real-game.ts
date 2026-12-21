// One real game, EUW1_8083363321 (21 Dec 2026, 3rd), from its report page: round, gold at the fight,
// level, rerolls, HP after the round. The final board is the real one; earlier boards are its first n units.
export const REAL_ID = "EUW1_8083363321";

export const REAL_ROUNDS: [string, number | null, number, number, number][] = [
  ["1-2", 3, 1, 0, 100], ["1-3", 0, 2, 0, 100], ["1-4", 3, 3, 0, 100],
  ["2-1", 10, 3, 0, 95], ["2-2", 13, 3, 0, 88], ["2-3", 19, 4, 0, 83], ["2-5", 26, 4, 0, 77],
  ["2-6", 30, 4, 0, 71], ["2-7", 40, 5, 0, 71], ["3-1", 50, 5, 0, 64], ["3-2", 44, 6, 0, 54],
  ["3-3", 51, 6, 1, 45], ["3-5", 49, 6, 11, 45], ["3-6", 51, 6, 1, 45], ["3-7", 52, 6, 0, 45],
  ["4-1", 46, 7, 8, 45], ["4-2", 81, 7, 0, 31], ["4-3", 82, 7, 0, 31], ["4-5", 62, 8, 6, 31],
  ["4-6", 65, 8, 6, 31], ["4-7", 86, 8, 0, 31], ["5-1", 80, 8, 2, 31], ["5-2", 83, 8, 0, 16],
  ["5-3", 35, 9, 18, 16], ["5-5", 41, 9, 0, 16], ["5-6", 52, 9, 0, 16], ["5-7", 65, 9, 0, 16],
  ["6-1", 4, 10, 6, 16], ["6-2", null, 10, 3, 0],
];

export const REAL_BOARD: [string, number, string[]][] = [
  ["Yuumi", 2, ["Adaptive Helm", "Blighting Jewel", "Manager Emblem"]],
  ["Garen", 2, ["Sterak's Gage", "Sterak's Gage", "Gargoyle Stoneplate"]],
  ["Ahri", 2, ["Nashor's Tooth", "Nashor's Tooth", "Jeweled Gauntlet"]],
  ["Leona", 2, ["Adaptive Helm", "Steadfast Heart"]],
  ["Dr Mundo", 2, ["Void Staff"]],
  ["Smeech", 2, []], ["KSante", 2, []], ["Galio", 2, []], ["Illaoi", 2, []], ["Lucian", 2, []],
];

export const REAL_FINDINGS = [
  { title: "Lost 8 fights in a row (2-1 to 3-3)", cost: "−55 HP",
    text: "You went from 100 to 45 HP while holding up to 51 gold. The lobby's top 4 averaged 79 HP at that point. A lose streak pays a little gold, but once health falls well behind the lobby, spend: roll or level to win fights before the HP is gone." },
  { title: "Lost fights while holding 60+ gold", cost: "−29 HP",
    text: "4-2 (81 gold), 5-2 (83 gold): you lost 29 HP in these fights. Interest stops at 50 gold, so the gold above it could have bought a level or rolls before the fight." },
  { title: "Levelled ahead but kept losing (6-2)", cost: "−16 HP",
    text: "You were level 10 in 1 lost fight (6-2) while the lobby's top 4 averaged 8.8, and lost 16 HP in them. By 6-2 you had 0 HP; the top 4 averaged 20. A level adds a slot, but when the board keeps losing, the same gold spent on rerolls for 2-star units usually holds health better." },
  { title: "Item components left unused on the bench", cost: null,
    text: "B.F. Sword from 1-4 to 3-2 (9 rounds); Sparring Gloves from 4-7 to 6-1 (8 rounds); Recurve Bow from 3-7 to 4-7 (7 rounds). A component on the bench does nothing: slam it into an item, or put it on a unit you are keeping." },
];

export const REAL_DEBRIEF = [
  "- Your biggest leak was losing 8 fights in a row from 2-1 to 3-3, which took you from 100 to 45 HP while you held up to 51 gold and the lobby's top 4 sat at 79 HP. Next game, once you fall that far behind the lobby, stop saving and roll or level to start winning fights.",
  "- At 4-2 (81 gold) and 5-2 (83 gold) you lost fights and 29 HP while sitting above the 50-gold interest cap. Spend anything over 50 on a level or rolls before the fight.",
  "- You were level 10 at 6-2 while the top 4 averaged 8.8, but you still lost 16 HP and went out at 0 HP while they had 20. When your board keeps losing, putting that gold into rerolls for 2-star upgrades usually holds HP better than another level.",
  "- You left components on the bench for long stretches: B.F. Sword for 9 rounds (1-4 to 3-2), Sparring Gloves for 8, and Recurve Bow for 7. Slam them into items or put them on a unit you're keeping, since they do nothing on the bench.",
].join("\n");
