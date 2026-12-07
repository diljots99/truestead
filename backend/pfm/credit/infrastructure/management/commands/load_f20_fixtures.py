"""Write synthetic credit report text files for development and tests (T018).

Everything is invented: bureau names are real product names only as layout markers, and the person,
lender accounts and numbers are made up. The files go to tests/fixtures/anonymised/f20/.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand

OUT = Path(settings.BASE_DIR) / "tests/fixtures/anonymised/f20"

BUREAU_TITLES = {
    "cibil": "CIBIL TransUnion credit report",
    "experian": "Experian credit report",
    "equifax": "Equifax credit report",
    "crif": "CRIF High Mark credit report",
}

BODY = """
PERSONAL DETAILS
Name: A Synthetic Person
PAN: ZZZZZ9999Z
Mobile: 9000000000

SUMMARY
Accounts: 2
Active: 2
Closed: 0
Enquiries: 1
Total sanctioned: 5200000
Total balance: 4350000
Total overdue: 5000

ACCOUNTS
Account 1
Lender: HDFC Bank Ltd
Type: Housing Loan
Number: XXXX1234
Opened: 15-03-2021
Reported: 31-10-2026
Sanctioned: 5000000
Balance: 4200000
Overdue: 0
Status: Standard
Payments: 2026-09:0 2026-10:0
Account 2
Lender: ICICI Bank
Type: Credit Card
Number: XXXX5678
Opened: 10-01-2020
Reported: 05-11-2026
Sanctioned: 200000
Limit: 200000
Balance: 150000
Overdue: 5000
Status: Standard
Payments: 2026-09:0 2026-10:30

ENQUIRIES
Enquiry: 14-09-2026 | Bajaj Finance | Personal loan | 200000
"""


def report(bureau: str, ref: str, score: str = "742 (300-900)", body: str = BODY) -> str:
    head = f"{BUREAU_TITLES[bureau]}\nReport No: {ref}\nReport Date: 20-11-2026\nScore: {score}\n"
    return head + body


class Command(BaseCommand):
    help = "Write synthetic credit report text files to tests/fixtures/anonymised/f20/."

    def handle(self, *args: Any, **options: Any) -> None:
        OUT.mkdir(parents=True, exist_ok=True)
        files = {f"{b}.txt": report(b, f"SYN-{b.upper()}-1") for b in BUREAU_TITLES}
        files["no-score.txt"] = report("cibil", "SYN-NOSCORE-1", score="NA")
        files["count-mismatch.txt"] = report(
            "cibil", "SYN-MISMATCH-1", body=BODY.replace("Accounts: 2", "Accounts: 3")
        )
        files["changed-layout.txt"] = "Unknown Bureau\nsomething else entirely\n"
        for name, text in files.items():
            (OUT / name).write_text(text, encoding="utf-8", newline="\n")
        self.stdout.write(f"Wrote {len(files)} synthetic reports to {OUT}")
