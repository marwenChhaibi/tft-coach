import { useApi } from "../api/client";
import type { Tempo } from "../api/types";
import { Card, DataTable, ItemRow, StatTile, UnitAvatar } from "../components/ui";
import { fmtPct, fmtPlace } from "../format";
import { QLink, useSet } from "../state/set";

/*
 * Written by hand from the research of 24 Dec 2026 (docs/changes/2026-12-24-strategy-tab.md).
 * General advice for one patch: no player's own numbers here, those come from the API.
 */
const SET = 19;

type Named = [name: string, icon: string];
const u = (name: string, id = name): Named => [name, `/api/assets/unit/DA_${id}${SET}.png`];
const it = (name: string, id: string): Named => [name, `/api/assets/item/DA_${id}.png`];

const TANK = [it("Gargoyle Stoneplate", "GargoyleStoneplate"), it("Spirit Visage", "SpiritVisage"), it("Warmog's Armor", "WarmogsArmor")];
const GUINSOO = it("Guinsoo's Rageblade", "GuinsoosRageblade");
const FLAIL = it("Striker's Flail", "StrikersFlail");
const JUSTICE = it("Hand of Justice", "HandOfJustice");

interface Pick {
  key: string; role: string; name: string; icon: Named;
  places: [rank: string, place: number][];
  when: string; start: Named[]; board: Named[];
  stages: [stage: string, what: string][];
  items: [unit: string, items: Named[]][];
  watch: string;
}

const PICKS: Pick[] = [
  {
    key: "draven", role: "First choice", name: "Draven / Kai'Sa reroll", icon: u("Draven"),
    places: [["Platinum", 4.20], ["Emerald", 4.24], ["Diamond", 4.24]],
    when: "Draven and Braum come early and nobody else is on it. Average place: 3.85 alone, 4.30 with one rival, 4.68 with two or more.",
    start: [u("Draven"), u("Braum"), u("Gnar"), u("Olaf")],
    board: [u("Draven"), u("Kai'Sa", "Kaisa"), u("Braum"), u("Swain"), u("Illaoi"), u("Olaf"), u("Vayne"), u("Twisted Fate", "TwistedFate")],
    stages: [
      ["3-2", "Level 6. Commit now or change comp."],
      ["3-5 to 3-6", "Level 7. Roll only the gold above 50."],
      ["4-2", "Stay level 7. If you are losing, roll down to about 30."],
      ["After the 3-stars", "Level 8, then add Vayne and Twisted Fate."],
    ],
    items: [
      ["Draven", [it("Infinity Edge", "InfinityEdge"), it("Spear of Shojin", "SpearOfShojin"), FLAIL]],
      ["Kai'Sa", [GUINSOO, it("Kraken's Fury", "KrakensFury"), it("Last Whisper", "LastWhisper")]],
      ["Braum", TANK],
    ],
    watch: "About 1 game in 4 never gets Draven to 3 stars. Under 50 health at 4-2 and still missing two or more copies: stop rolling for him.",
  },
  {
    key: "kayle", role: "Second choice", name: "Kayle, level 8 then 9", icon: u("Kayle"),
    places: [["Platinum", 4.22], ["Emerald", 4.22], ["Diamond", 4.27]],
    when: "Draven does not come, or others are on him. Average place: 4.05 alone, 4.26 with one rival, 4.51 with two or more.",
    start: [u("Annie"), u("Gnar"), u("Karthus"), u("Olaf")],
    board: [u("Kayle"), u("Yorick"), u("Swain"), u("Galio"), u("Olaf"), u("Bard"), u("Locke"), u("Mel"), u("Smeech")],
    stages: [
      ["3-2", "Level 6. Commit now or change comp."],
      ["3-5", "Level 7. Field four different Pentakill or Swiftstriker champions to unlock Kayle."],
      ["4-2", "Level 8. Roll for 2-star Kayle and Yorick."],
      ["Around 5-5", "Level 9 for Mel and Smeech."],
    ],
    items: [
      ["Kayle", [GUINSOO, it("Jeweled Gauntlet", "JeweledGauntlet"), FLAIL]],
      ["Yorick", TANK],
    ],
    watch: "It needs level 9: final boards at 9 average 3.70, at 8 they average 5.81. Part of that is simply living longer.",
  },
  {
    key: "qiyana", role: "Learn in normals", name: "Qiyana reroll", icon: u("Qiyana"),
    places: [["Platinum", 4.24], ["Emerald", 4.18], ["Diamond", 4.10]],
    when: "Its own units come early and nobody else is on it. One rival costs about 0.7 places. It does better at higher ranks.",
    start: [u("Qiyana"), u("Gragas"), u("Kennen"), u("Ekko")],
    board: [u("Qiyana"), u("Evelynn"), u("Gragas"), u("Ekko"), u("Kennen"), u("Aurora"), u("Graves"), u("Leona")],
    stages: [
      ["3-2", "Level 6. Add Evelynn and K'Sante. Roll only the gold above 50 for 3-star Qiyana and Gragas."],
      ["Around 4-5", "Level 7. Roll for 3-star Evelynn."],
      ["Around 5-6", "Level 8. Aurora, Graves and Leona come in, K'Sante goes out."],
    ],
    items: [
      ["Qiyana", [it("Edge of Night", "EdgeOfNight"), JUSTICE, JUSTICE]],
      ["Evelynn", [it("Nashor's Tooth", "NashorsTooth"), it("Rabadon's Deathcap", "RabadonsDeathcap"), FLAIL]],
    ],
    watch: "Its start leads to this comp only, so do not force it.",
  },
];

const RULES: [string, string][] = [
  ["Play two comps only", "Draven/Kai'Sa or Kayle, for the next 10 ranked games."],
  ["Level 6 at 3-2, level 7 by 3-7", "If you can afford the level, buy it, even if that takes you below 50 gold."],
  ["Commit at 3-2", "By level 6 most boards lead to one comp only."],
  ["Kayle: level 8 at 4-2", "Buy it when you can afford it, then roll. Draven stays level 7."],
  ["Losing with a 1-star carry: spend", "Interest stops growing at 50 gold, so gold above that earns nothing."],
  ["Place your units", "Tanks in front, carries in a back corner."],
];

const Units = ({ list }: { list: Named[] }) => (
  <>
    <span className="item-row">{list.map(([n, icon]) => <UnitAvatar key={n} name={n} icon={icon} size={30} />)}</span>
    <p className="units">{list.map(([n]) => n).join(" · ")}</p>
  </>
);

export function StrategyTab() {
  const { path } = useSet();
  const t = useApi<Tempo>(path("/api/tempo")).data;
  const seven = t?.steps.find((s) => s.level === 7 && s.round === "3-7");
  const late = t?.checks.find((c) => c.key === "level7");
  return (
    <div className="page">
      <p className="scope-note" role="note">
        <span aria-hidden>ⓘ</span> Written for Set {SET}, patch 19.2b, on 24 Dec 2026. Check it again after the next patch, planned for 6 January.
      </p>
      <Card title="The strategy" sub="Two comps, and levels on time">
        <ol className="rules">{RULES.map(([k, v]) => <li key={k}><strong>{k}.</strong> {v}</li>)}</ol>
      </Card>
      {(seven || late) && (
        <>
          <h2 className="section">Your levels so far</h2>
          <div className="tiles">
            {seven && <StatTile hero label="Level 7 by 3-7" value={fmtPct(seven.you)} sub={`of your games; challengers ${fmtPct(seven.challengers)}`} />}
            {late && <StatTile label="Level 7 bought late" value={fmtPlace(late.place_with)} sub={`average place, ${late.hit} games`} />}
            {late && <StatTile label="Other games" value={fmtPlace(late.place_without)} sub={`average place, ${late.games - late.hit} games`} />}
          </div>
          <p><QLink className="more-link" to="/improve?tab=tempo">All your levels and gold →</QLink></p>
        </>
      )}
      <h2 className="section">What to play</h2>
      <div className="comp-cards">
        {PICKS.map((p) => (
          <Card key={p.key} className="comp-card" sub={p.role}
            title={<span className="unit-name"><UnitAvatar name={p.icon[0]} icon={p.icon[1]} size={26} /><span>{p.name}</span></span>}>
            <dl className="kv">
              {p.places.map(([rank, v]) => <div key={rank}><dt>{rank}</dt><dd title="Average place, MetaTFT">{fmtPlace(v)}</dd></div>)}
            </dl>
            <h3>Play it when</h3>
            <p>{p.when}</p>
            <h3>Start with</h3>
            <Units list={p.start} />
            <h3>Stage by stage</h3>
            <DataTable dense caption={`${p.name}, stage by stage`} rows={p.stages} rowKey={(r) => r[0]}
              columns={[
                { key: "stage", label: "Stage", render: (r) => r[0] },
                { key: "what", label: "What to do", render: (r) => r[1] },
              ]} />
            <h3>Items</h3>
            <DataTable dense caption={`${p.name}, items`} rows={p.items} rowKey={(r) => r[0]}
              columns={[
                { key: "unit", label: "Unit", render: (r) => r[0] },
                { key: "items", label: "Items", render: (r) => (
                  <>
                    <ItemRow size={24} items={r[1].map(([name, icon]) => ({ id: name, name, icon }))} />
                    <div className="muted small">{r[1].map(([n]) => n).join(" + ")}</div>
                  </>
                ) },
              ]} />
            <h3>Final board</h3>
            <Units list={p.board} />
            <h3>Watch out</h3>
            <p>{p.watch}</p>
          </Card>
        ))}
      </div>
      <Card title="If your start is taken" sub="Trickshot Vayne, a backup only: 4.25 in Platinum, worse higher up">
        <p>
          Same start as Kayle or Draven, for when others took those units. Level 8 at 4-2 and roll, then level 9; it is weak until
          then. Vayne takes Guinsoo's Rageblade, Kraken's Fury and Last Whisper.
        </p>
      </Card>
      <p className="muted small">
        Average places by rank come from MetaTFT, places against rivals from tftcodex. A lower place is better. Items, level timing and
        places against rivals are from Emerald and above. Stop points and gold floors are guide opinion, not measured. Averages do not
        prove that switching comp gains as much, and your own level numbers are a pattern, not proof.
      </p>
    </div>
  );
}
