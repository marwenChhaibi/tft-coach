# Shops, buys and the item bench in round pages

**What**
- MetaTFT rounds now carry every shop seen (`shops`, slot order) and the units bought (`bought`,
  from MetaTFT's `bought` flag). TFTAcademy rounds get the same fields: a slot turning "Sold" is a buy.
- MetaTFT rounds now read your own `item_bench`, so the "components left idle" finding works for the
  December (Set 19) games too. Pages with it went from 8 to 60.
- New finding "Skipped N copies of your own units": a 1-star unit you kept to the end of the game, a
  copy in the shop, not bought, and 5+ gold still in hand at the fight. Costed by HP lost in those rounds;
  dropped when it is one stray copy under 10 HP. 10 of 94 games show it.
- Round table has a "Bought" column; the header tiles show units bought; the index shows skipped copies
  a game (0.4) next to idle components a game (1.3).

**Why**
Shops, buys and the item bench were recorded in every December game but unused. Buys tell you how you
built your board, and skipping a copy of your own carry with gold to spare is a common reason boards stay weak.

**Tests**: 68 pass in Docker (9 new).
