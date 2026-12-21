// Sample unit, trait and augment pools for the mock boards. Unit names come from the real reports;
// costs and traits are stand-ins so the design can be tested before the backend lands.

export interface PoolUnit {
  name: string;
  cost: number;
  traits: string[];
}

export const SET19_UNITS: PoolUnit[] = [
  { name: "Jinx", cost: 4, traits: ["KDA", "Sniper"] },
  { name: "Aphelios", cost: 4, traits: ["Virtuoso", "Sniper"] },
  { name: "Ahri", cost: 3, traits: ["KDA", "Invoker"] },
  { name: "Xayah", cost: 4, traits: ["Superstar", "Duelist"] },
  { name: "Mel", cost: 4, traits: ["Manager", "Invoker"] },
  { name: "Nidalee", cost: 3, traits: ["Duelist", "Bastion"] },
  { name: "Mordekaiser", cost: 3, traits: ["Juggernaut", "Manager"] },
  { name: "Alune", cost: 2, traits: ["Virtuoso", "Invoker"] },
  { name: "Gwen", cost: 4, traits: ["Duelist", "Juggernaut"] },
  { name: "Ziggs", cost: 3, traits: ["Strategist", "Sniper"] },
  { name: "Zeri", cost: 2, traits: ["Superstar", "Sniper"] },
  { name: "Yuumi", cost: 3, traits: ["Manager", "Invoker"] },
  { name: "Garen", cost: 1, traits: ["Bastion", "Juggernaut"] },
  { name: "Leona", cost: 2, traits: ["Bastion", "KDA"] },
  { name: "Galio", cost: 2, traits: ["Bastion", "Strategist"] },
  { name: "KSante", cost: 1, traits: ["Juggernaut", "Virtuoso"] },
  { name: "Illaoi", cost: 1, traits: ["Juggernaut", "Bastion"] },
  { name: "Lucian", cost: 2, traits: ["Duelist", "Superstar"] },
  { name: "Dr Mundo", cost: 4, traits: ["Juggernaut"] },
  { name: "Smeech", cost: 5, traits: ["Duelist", "Manager"] },
  { name: "Kayle", cost: 5, traits: ["Superstar", "Invoker"] },
  { name: "Graves", cost: 1, traits: ["Sniper", "Bastion"] },
  { name: "Vayne", cost: 3, traits: ["Sniper", "Duelist"] },
  { name: "Kaisa", cost: 5, traits: ["Superstar", "Sniper"] },
  { name: "Viego", cost: 5, traits: ["Duelist", "Strategist"] },
  { name: "Senna", cost: 3, traits: ["Sniper", "Strategist"] },
  { name: "Yone", cost: 2, traits: ["Duelist", "Virtuoso"] },
  { name: "Lulu", cost: 2, traits: ["Invoker", "Strategist"] },
  { name: "Jax", cost: 3, traits: ["Duelist", "Juggernaut"] },
  { name: "Malzahar", cost: 3, traits: ["Invoker", "Manager"] },
  { name: "Renata Glasc", cost: 4, traits: ["Strategist", "Manager"] },
  { name: "Seraphine", cost: 2, traits: ["Superstar", "KDA"] },
  { name: "Jhin", cost: 4, traits: ["Sniper", "Virtuoso"] },
];

export const SET18_UNITS: PoolUnit[] = [
  { name: "Ashe", cost: 4, traits: ["Ranger", "Frost"] },
  { name: "Ahri", cost: 3, traits: ["Mystic", "Elderwood"] },
  { name: "Draven", cost: 3, traits: ["Ranger", "Brawler"] },
  { name: "Sivir", cost: 2, traits: ["Ranger", "Sentinel"] },
  { name: "Soraka", cost: 2, traits: ["Mystic", "Sentinel"] },
  { name: "Ezreal", cost: 4, traits: ["Mystic", "Ranger"] },
  { name: "Xayah", cost: 4, traits: ["Ranger", "Elderwood"] },
  { name: "Maokai", cost: 1, traits: ["Elderwood", "Brawler"] },
  { name: "Sett", cost: 3, traits: ["Brawler", "Sentinel"] },
  { name: "Hecarim", cost: 2, traits: ["Elderwood", "Brawler"] },
  { name: "Lux", cost: 3, traits: ["Elderwood", "Mystic"] },
  { name: "Ivern", cost: 5, traits: ["Elderwood", "Mystic"] },
  { name: "Yunara", cost: 5, traits: ["Ranger", "Frost"] },
  { name: "Rengar", cost: 3, traits: ["Brawler", "Cinderling"] },
  { name: "Veigar", cost: 2, traits: ["Mystic", "Cinderling"] },
  { name: "Cassiopeia", cost: 4, traits: ["Mystic", "Frost"] },
  { name: "Morgana", cost: 4, traits: ["Mystic", "Sentinel"] },
  { name: "Pebbles", cost: 1, traits: ["Cinderling", "Brawler"] },
  { name: "Scuttlecrab", cost: 1, traits: ["Frost", "Sentinel"] },
  { name: "Braum", cost: 1, traits: ["Frost", "Sentinel"] },
  { name: "Nasus", cost: 2, traits: ["Brawler", "Sentinel"] },
  { name: "Lulu", cost: 1, traits: ["Mystic", "Elderwood"] },
  { name: "Thresh", cost: 3, traits: ["Sentinel", "Frost"] },
];

export const ITEMS = [
  "Infinity Edge", "Guinsoo's Rageblade", "Spear of Shojin", "Jeweled Gauntlet", "Nashor's Tooth",
  "Rabadon's Deathcap", "Blue Buff", "Sterak's Gage", "Warmog's Armor", "Gargoyle Stoneplate",
  "Hand Of Justice", "Edge of Night", "Thief's Gloves", "Void Staff", "Archangel's Staff",
  "Adaptive Helm", "Bramble Vest", "Dragon's Claw", "Titan's Resolve", "Last Whisper",
];

export const AUGMENTS = [
  "Pandora's Items", "Combat Training", "Cybernetic Bulk", "Portable Forge", "Hedge Fund",
  "Spoils of War", "Tiny Titans", "Jeweled Lotus", "Rich Get Richer", "Level Up!",
  "Component Buffet", "Silver Spoon", "Patient Study", "Clear Mind", "Item Grab Bag",
];
