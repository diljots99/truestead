# Net worth dashboard: 10-second usability check (SC-001)

A manual test, run by people, not by the test suite.

**Goal.** A first-time reader can answer the five questions from the home screen in 10 seconds:
what do we own, what do we owe, what is net worth, how much can we spend now, and how much did we
save this month.

**Setup.** The anonymised seed household (never real data), light mode, desktop width, signed in as
the owner, on the home screen.

**Script.** Five participants who have not seen the screen. For each:
1. Say "I'll show you a screen for a few seconds. Then I'll ask five questions."
2. Show the home screen for 10 seconds with a timer, then hide it.
3. Ask the five questions above, one at a time. Record each answer and whether it was right.
4. Ask: "Was anything on the screen you weren't sure about?" Record the answer.

**Pass.** At least 4 of 5 participants answer all five questions correctly. Record the answers, the
count and anything that confused them (especially the "Not counted yet" and "Estimate" parts) in the
PR or feature notes. A failed question names the card to rework.
