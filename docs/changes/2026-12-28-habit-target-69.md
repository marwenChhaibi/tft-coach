# Both habits aim for 69%

**Why.** The app showed two targets, 80% for "level on time" and 60% for "items built". The plan has one: 69%.

**What changed.** `TARGET` in `backend/app/habit.py` is 0.69 and `two_habits.py` reads the same constant. The app takes
the number from the API, so only its made-up data and tests changed with it. What counts as a chance or a miss is the
same as before, and no habit was added.
