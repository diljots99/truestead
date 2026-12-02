# Usability check: find a known document (SC-003)

**Target:** an owner finds a document they know exists within 30 seconds, at least 90% of the time,
in a vault of 1,000 documents.

## Setup

1. `python manage.py load_f09_fixtures --corpus 1000` in a fresh household (synthetic documents in
   five languages, each with a unique known word).
2. Five participants who have not seen the app. No coaching.

## Script (read each task aloud, start the timer when they touch the screen)

1. "Find the document that mentions *item* followed by the code your moderator gives you."
2. "Find a receipt from this year."
3. "Find the document with the word you see here" (a word in Hindi, then one in Urdu).
4. "Open it and tell me which page the word is on."

## Record

| Participant | Task 1 (s) | Task 2 (s) | Task 3 (s) | Task 4 (s) | Found within 30 s? | Notes |
|---|---|---|---|---|---|---|
| 1 | | | | | | |
| 2 | | | | | | |
| 3 | | | | | | |
| 4 | | | | | | |
| 5 | | | | | | |

**Pass:** at least 9 of 10 attempts at tasks 1 and 3 (the search tasks) finish within 30 seconds.

Status: **not yet run** (needs five people and the finished UI).
