# The bot's exam: questions, marking, and a trial of the exam itself

**What:** three programs in `lab/tftlab/`.
- `exam.py` writes the questions, with only what was known before the choice, and a closed file with the answers.
- `marking.py` marks five kinds of question: the usual choice, two similar spots, the next round, the ending, and when to say "I don't know".
- `trial.py` tests the exam on practice games: fake bots, shuffled answers, made-up rules, and a good bot planted on purpose.

**Why:** a bot can look clever by repeating averages. The exam must tell the two apart, and we must know that it can before it is used once.

**How a pass is protected:** simple rivals learn from the same games, ranges redraw whole players, and too few spots give "no answer", never a pass.
Before the answers are opened, the program checks the form, the fingerprint, and that each question was asked alone.

**A second person's check found holes, now closed:**
- A bot could spoil the answers it refused and look honest. A refused spot now counts as at least as knowable as the simple models find it.
- The small rival was too weak. It is now half straight lines, half small trees.
- Several deliberate mistakes in the marking went unnoticed. Tests were added, and all of them are caught now.

**Limits:** practice games only, never a result about the game. "Which fact is the reason" is shown, not judged: the older games are too few.
The trap questions and made-up rules stay outside this repo, so that whoever builds the bot can't see them.
The exam is not frozen, and no newer game was opened.
