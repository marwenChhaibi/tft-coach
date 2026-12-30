# The lab

Trial models on recorded games. Everything runs in Docker, from the repository root (PowerShell):

```
docker build -f lab/Dockerfile -t tft-lab .
docker run --rm --memory 2g --network none tft-lab python -m unittest discover -s tests -t .
docker run --rm --memory 2g --network none -v "${PWD}:/repo:ro" -v "${PWD}/data:/data:ro" tft-lab python -m unittest tests.test_names -v
docker run --rm --memory 2g --network none -v "${PWD}/data:/data" tft-lab python -m tftlab.table
```

Every container gets `--memory`: 2g for tests and scripts, 4g at most for a training, and no more than two run at a time.

| Module | Job |
|---|---|
| `fights.py` | One line per recorded game with both boards of each fight. `fetch` downloads, slowly, and stops when told no. If nothing answers, it asks once more for a recording we already have: an answer means the failures count, silence means we were offline |
| `line2.py` | A second line for every stored game, in a file of its own: the cell of each of your units, every shop with what was bought, and the encounter flag. `run` adds what is missing, your new games included, once a day from `scripts/refresh.vbs`, without network; `count` shows numbers. Read it through `line2.games`: open games only |
| `names.py` | Player names become keyed hashes |
| `patches.py` | The dated patch table, and the stamp: patch, period, or uncertain |
| `stamps.py` | A stamp for every stored game, in `data/lab/stamps.db` |
| `lock.py` | The newest 20% of games. **Read games through `lock.games`, `lock.matches`**, never the files |
| `samespot.py` | Tests a rule across games. `count` shows the games per side, `run` runs a rule **once** |
| `rules.py` | Tests a rule inside one game: same spot, same lobby, choice A against choice B. Opens no file: give it rows from `lock.games`, one patch period. Print `say(result)`, which puts the warning about better players under the verdict |
| `madeup.py` | Made-up games with a known effect, to prove `rules.py` finds it and nothing else |
| `madeup_spots.py` | Made-up games with a known effect, to prove `samespot.py` finds it and nothing else |
| `strength.py` | Board strength from fights: which board wins, and why |
| `stage1.py` | Learns the fight explainer and the place model on older open games, judges both on later ones against marks fixed beforehand, and leaves a trace of every run in `data/lab/stage1/runs.jsonl` |
| `stage1b.py` | Version 2 of the fight explainer: whole boards only, "not known" for the rest. `freeze`, `count`, `list`, then one `judge`, ever. Its pass marks and the number of fights to wait for stand at the top |
| `daily.py` | One `fights fetch` after each list of games (one a day) from 26 December, ends by itself on 10 January 2027. Needs a written `go`; `status` says why it is off. There are two goes, `go --for challenger` (this download, the list, the statistics) and `go --for ranks` (only `ranks.py`); a stop by MetaTFT closes both. All jobs together ask MetaTFT at most twice a minute, so 120 times in any hour and 2880 in any 24 hours (`tftcoach/gate.py`; step 2, since 30 December 2026, 07:28 UTC). `status` shows the step in force: it can change by one step at a time and is never above 4 a minute. `speed --step <n> --who ... --why ...` goes one step faster, only after a finished run of 300 answered requests without a refusal; after "too many requests" the speed goes down by itself and the step is blocked, and at step 1 everything stops until `speed --step 1 --who ... --why ...` and a new go |
| `ranks.py` | Recordings of Challenger, Grandmaster, Master and Diamond players, for the comparison of the ranks. A store of its own: `list`, `plan`, `run` (first asking, from 5 January the second asking (6 January if the machine lost that day), then new players if a check says the floors can be reached), `count` (counts only), `files` (the same games without names, for the judging script). `list` a second time, before the big download, gives everybody the new rank and keeps the old list. Stands back for the daily Challenger download |
| `shop.py` | Shop and gold calculator: the chance to find the copies you want, rolling now, levelling first or saving. A unit you unlocked (`--players`) gets a range, as Riot leaves some numbers out. Knows nothing about fights |
| `shop_check.py` | Compares `shop.py` with recorded open games. Run it again after a patch |
| `comp.py` | Does a comp work? Asked of real games, with how sure it is, or "can't say yet". `ask` answers, `grade` shows how often its own ranges held |
| `lobbies.py` | Which recordings come from one lobby: six shared names within 25 minutes, or the same fight within an hour. Used by the gate 2 replay and the comp leads |
| `leads.py` | Comps worth a second look: a list fixed on 25 December 2026, judged once on games nobody had seen. `scan` finds candidates, `count` shows only how many games there are |
| `fightmix.py` | Who wins a fight between two boards: a fight simulator and version 2 together. The simulators stay outside this repo. Not proven until its judging |
| `mixjudge.py` | The single judging of `fightmix.py`, in the same opening as version 2: run this one, not `stage1b judge`, or the only opening is used up without the mix |
| `season.py` | Plays a game forward from a real spot: gold, shops, units, items, fights, health. `World(hurt=...)`, off by default: the fights decide the health lost, for the rivals too. `lobbies` plays eight simulated seats on one shared pool, no recorded rivals. `check` compares it with real games of the older half, on the spots still in on both sides (`--plan start`: without knowing the last board). Not proven. No ranking of comps from 3-2: it cannot tell a good plan from a random one there. From 4-2 only a trial |
| `copybot.py` | A simulated player that copies, at every round, what players in the most similar recorded spots did: experience, rolls, gold kept, units. Versions are frozen in `VERSIONS`; make the world with `copybot.world`. `lobbies` plays whole tables of eight copy bots. `swap` hands one of four decisions back to it. Not proven, partial games: no augments chosen, no encounters, no positions |
| `repairs.py` | Repairs of the full game (`season.py` and `copybot.py`, which stay as they are). Each is a switch, off by default; off is the old game to the last digit. `late`: health lost in a stage without a table of its own. `gloves`: missed its marks, do not use. `keys`: units behind a condition come when it is met; needs an object that knows the conditions |
| `plans.py` | Three simple plans (levels on time, reroll, saves for 8) that follow a table instead of copying money choices. They play against copy bots to find mistakes in the simulator (`judging/simple.py`); not advice. The first run (seeds 231 and 232, commit `a26982b`) is void: the plans wrote into what the copy bots learn from, repaired on 28 December |
| `choice.py` | What challengers do at round 4-2 (level, roll, both, save): a small model against a simple table. `count`, then `freeze` and one `judge`, ever. Rules in `docs/tests/choice-at-4-2.md`. Says what is usual, never what is better |
| `choices.py` | The 4-2 test, unchanged, at 3-2, 3-5, 4-1, 4-5 and 5-1. `count`, then `freeze` and one `judge` for all five, ever. Rules in `docs/tests/choice-at-five-rounds.md` |
| `holders.py` | A new finished item is on the board: which unit wears it? A small model against the unit that most often holds it. `count`, `examples`, then `freeze` and one `judge`, ever. Rules in `docs/tests/who-holds-the-item.md`, with why "build or wait" cannot be asked |
| `join.py` | The tested parts joined into one plan for one round that the gold in hand can pay, against the simple tables joined by the same rules. `count`, `cost` (shuffled answers), then `freeze` and one `judge`, ever. Six rounds, one round ahead: not a full-game brain. Rules in `docs/tests/one-brain.md` |
| `walk.py` | One finished game of your own, round by round, for after the game only: the start, what challengers did there, the plan of `join.py` with its average miss, what was done. Says usual, unusual or can't say, never better. Output is private |
| `places.py` | Where units stand at 2-5, 3-2, 4-2 and 5-1: row and side of the main carry and tank, corners, spacing. Challengers by round and by player, next to your own open games. Usual, never better. Output is private |
| `encounters.py` | Which of seven encounters a recorded game had, or "not known". For leaving games out or showing a result with and without them, never for ranking. Output is private |
| `value.py` | How good a spot is: from the spot before the choice, the chance of each final place, for players the model never saw. `count`, `sample` (for a second reader), then `freeze` and one `judge`, ever. Links seen in recorded games, never "do this and gain places". Rules in `docs/tests/value-of-a-spot.md` |
| `papers.py` | Which exam paper a newer challenger game belongs to, A or B, from its id alone. Fixed before those games were opened for the exam: never change it |
| `pairs.py` | For the exam: pairs of similar spots from two players, picked from the facts alone, with the choices closed. `count` says how many there are |
| `exam.py` | Writes the bot's exam: questions that hold only what was known before the choice, and a closed file with the answers. The trap questions and made-up rules live outside the repo |
| `marking.py` | Marks the five kinds of exam question against simple rivals, with redraws of whole players. "No answer" is never a pass |
| `trial.py` | Tests the exam itself on practice games: fake bots must fail, shuffled answers must almost never pass, a planted good bot must pass |
| `blocks.py` | Long work in small saved blocks: stopped at any moment, it goes on later with the same result. `scripts/idle.ps1` runs such work only while the PC is free |
| `table.py` | Counts all of it, for the plan's data table |

`lab/judging/` holds the scripts around the copy bot. They run inside the lab image and read `data/`, which is not in this repo.
`judge.py` compares one bot version with 20 set-aside players: `rehearse`, `announce`, then one `run` per try, three tries at
most, and it refuses anything that is not what was announced. `tune.py` is the practice on the other 30 players; the short ones
(`xp`, `leak`, `spread`, `sure`, `edge`, `rival`, `out`, `out2`, `out3`, `places`, `base`) each answered one question before
version 2, and `same.py` checks that version 1 still plays as before. `judge-version1.py` is the first judging script, never run:
kept as it was announced, except for one line of its description.

In rounds it did not judge, MetaTFT leaves the win chance and the traits of an earlier fight standing. `fights.py` drops
them (`mt` empty, `tr` and `op_tr` empty), as `tftcoach/metatft.py` does for the card. So an empty trait list next to a full
board means "not known", not "no traits".

Recorded opponent boards miss about one unit in five. `seen` holds how many units MetaTFT's damage list names on each side.
Read it through `fights.boards`: `complete`, `short`, `no tracker` or `not read`. Never give a model the `no tracker` state:
the recording player lost most of those fights.

Run the names test after `git add` and before every commit: it reads the files git knows about.
