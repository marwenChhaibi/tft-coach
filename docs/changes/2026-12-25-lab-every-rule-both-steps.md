# Lab: all five across-games rules tested from the count to the printed verdict

**What:** `madeup_spots.planted` makes games for each of the five rules with an exact answer, and the test class `EveryRule` takes each
rule through both steps with the same command a real run uses. The rules and `samespot.py` did not change.
- Planted: A better by 1 place, B better by 1 place, and no difference.
- Checked each time: the count, one opening of the locked games, the saved result, the printed text, and that a second try is refused.
- Also the last count of 5 January: 72 games a side are refused before it and accepted by it, and games that came later stay out.
- The made-up games include some that must stay out (reroll, missing gold, a free level, too little gold, exactly 3 rolls, a group
  with one side only). They ended the other way, so letting one kind in changes the answer.

**Why:** each rule has a single try on real games. Until now only rule 3 had been taken through step 2, so a fault in the path of another rule
could have wasted its try.

**Checked:** in Docker, with made-up games only. The tests were also run on 32 copies of the
tester with one fault each (a wrong side, round, group, limit or sign, old games let in, a second opening): all 32 were caught, and a
fault in one rule was caught by that rule's own tests.

**Limits:**
- The made-up games start as finished lab files; the step from a raw recording to a lab file is tested elsewhere.
- No rule has run on real games, and the locked games were not opened.
