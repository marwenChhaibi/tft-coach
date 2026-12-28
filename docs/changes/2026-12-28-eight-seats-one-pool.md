# Lobbies of eight simulated seats on one shared pool

**What:** `season.lobbies` and `copybot.lobbies`. Eight seats start from eight spots of the same round, draw units from one pool and fight each other. A seat that goes out gives its units back and gets its place. An odd seat out meets a copy. No recorded rival is met or counted, and the correction for recorded rivals is not used. Seats shop one after the other, in a new random order every round. It needs a world made with `hurt`, and refuses anything but eight starts at one round. The bot versions are unchanged.

**Why:** until now seven rivals were recordings. They never reacted, and the units they held were fixed. Comparing two ways to play needs a table where everyone plays by the same rules.

**Checked:** 11 new tests on made-up games: places 1 to 8 once each, never more copies held than the pool has, units of a seat that is out are free again, equal seats get equal places on average, a stronger board finishes higher in the first and the last chair. Three faults put in on purpose are each caught. On real 2-1 spots of teaching players 20 lobbies take 7.4 seconds on one processor. Version 1 games (458 of 458) and version 2 games (574 of 574) are identical to before. Full lab suite green.

**Limits:** no average place is quoted, and the test with eight equal bots over ten thousand lobbies has not been run. Bots still finish almost no three-star units (0.05 a board at 5-1, recorded players 0.76), also when rivals hold nothing: they refuse the fourth copy and level where players roll. Simulator, not proven, partial games: augments are only extra income, positions are the usual cells, encounters are missing.
