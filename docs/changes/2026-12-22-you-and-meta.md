# The app has two sides: You and Meta

**What:**
- The menu went from 11 equal entries to a You / Meta switch with four pages on each side, each with one line on what
  it answers. You: Home, Games, My comps & units, Improve. Meta: Comps, Units & items, Openers & boards, Your lobbies.
- Home shows the rank, four numbers, the last games, one thing to work on and one comp to try. The other advice is
  behind a labelled fold. What works and what costs you moved to My comps & units.
- A comp in Meta is one line (average, top 4, your average, whether it is open in your lobbies). A click opens its
  board, items and level plan. The link from Home opens the comp it names.
- Strong players' comps and everybody's comps are two tabs of one page. They come from different sources and are never
  added together.
- Starters and exact openers show the best six first, with a button for the rest.
- Old addresses open their new page and keep the chosen set, rank and comp.

**Why:** the menu mixed your own results with everybody's, comps were in four places, units and items in two, advice in
three, and Meta opened 23 full cards at once. All the data was useful, but it was hard to know where to look.

**Checked:** 77 frontend tests pass and the build passes in Docker. On the real data, every page was opened at 1280 and
375 px: none is wider than the screen and there are no console errors. Seventeen old addresses are covered by a test.
At 1280 px, Home went from 1543 to 1053 px high, and Meta comps from 11122 to 2164 px and from 3756 to 458 words.

**Not changed:** the API, the numbers and their sources. No statistic was removed.
