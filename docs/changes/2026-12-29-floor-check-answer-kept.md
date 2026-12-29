# The answer of the floor check is kept

**What:** after the second asking a check decides whether every pair of ranks can still reach its floor. If it says no, the
rank download is over. That now holds from the moment the answer is written down, also when the program dies right after it.
Before, only the last line of the run counted, and without that line the next run went on asking.

`count` shows two more numbers per rank: how many players of the second asking were given up after three failed pages, and how
many pages are exactly as long as the longest one. Many pages of the same length would point to a limit set by the site.

**Why:** KARIM found the first one while checking the code against the page of the rank comparison, and asked for the two numbers.

**Checked:** tests first, they failed. No request was sent.
