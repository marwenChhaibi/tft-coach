# The review after a game: "No rule for this yet"

**What.** A tapped augment or encounter without a row in the rules table now reads "Rule: No rule for this yet." It read
"You: No rule written." before. The empty places of the card say what is missing too:

- Positioning with no line: "No rule for this yet: none is written for the units and items you fielded."
- Under the positioning lines: a unit or item without a line on this card has no rule for this yet.
- When only some of the three augments were tapped, the card names the rounds that were not noted.

**Why.** An empty place must never look like "nothing wrong". Of the 343 augment names in the tap list, 176 have no rule yet,
so the player will meet this often. All 25 encounters have one.

**Checked.** Red first, in the backend and frontend tests. On one older recorded game with a made-up tap, kept in a temporary
folder, the three kinds of line appear together, and each one was checked by hand against the recording and the 19.2b rules.
