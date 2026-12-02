"""Load synthetic documents into a household (quickstart Setup, SC-004 and SC-005 tests).

    manage.py load_f09_fixtures --sample           one file of each fixture format
    manage.py load_f09_fixtures --corpus 1000      N generated text documents, five languages

Everything is invented: no real data, ever. Corpus documents each hold a unique "known item" word
so search tests can ask for it and expect that document in the top results.
"""

from __future__ import annotations

import importlib.util
import random
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from pfm.audit.application.services import SYSTEM
from pfm.common.tenancy import tenant_context
from pfm.documents.application import services
from pfm.identity.application.membership import all_tenant_ids

SEED = 20260102
VOCAB = {
    "en": ["receipt", "tea", "policy", "statement", "payment", "invoice", "warranty", "rent"],
    "hi": ["रसीद", "चाय", "पॉलिसी", "विवरण", "भुगतान", "बीजक", "गारंटी", "किराया"],
    "pa": ["ਰਸੀਦ", "ਚਾਹ", "ਪਾਲਿਸੀ", "ਬਿਆਨ", "ਭੁਗਤਾਨ", "ਬਿੱਲ", "ਗਾਰੰਟੀ", "ਕਿਰਾਇਆ"],
    "ur": ["رسید", "چائے", "پالیسی", "گوشوارہ", "ادائیگی", "بل", "ضمانت", "کرایہ"],
    "ps": ["رسید", "چای", "پالیسي", "بیان", "تادیه", "بل", "تضمین", "کرایه"],
}
KNOWN = {  # one distinctive word per language and index, built from letters of that script
    "en": lambda i: "item" + "".join(chr(97 + int(d)) for d in f"{i:05d}"),
    "hi": lambda i: "आइटम" + "".join(chr(0x0915 + int(d)) for d in f"{i:05d}"),
    "pa": lambda i: "ਆਈਟਮ" + "".join(chr(0x0A15 + int(d)) for d in f"{i:05d}"),
    "ur": lambda i: "آئٹم" + "".join(chr(0x0628 + int(d)) for d in f"{i:05d}"),
    "ps": lambda i: "توکی" + "".join(chr(0x0628 + int(d)) for d in f"{i:05d}"),
}


def known_item(language: str, index: int) -> str:
    return KNOWN[language](index)


def corpus_document(index: int) -> tuple[str, str, bytes]:
    """(language, file name, content) for the index-th generated document."""
    language = list(VOCAB)[index % len(VOCAB)]
    rng = random.Random(SEED + index)  # noqa: S311 - synthetic data, not security
    words = [rng.choice(VOCAB[language]) for _ in range(40)]
    words.insert(rng.randrange(len(words)), known_item(language, index))
    return language, f"{language}-{index:05d}.txt", (" ".join(words) + "\n").encode("utf-8")


def _generator() -> Any:
    path = Path(__file__).resolve().parents[6] / "tests/fixtures/anonymised/f09/generate.py"
    spec = importlib.util.spec_from_file_location("f09_generate", path)
    if spec is None or spec.loader is None:  # pragma: no cover - the file ships with the repo
        raise CommandError("The F09 fixture generator was not found.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Command(BaseCommand):
    help = "Load synthetic F09 documents (sample files or a generated corpus)"

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--sample", action="store_true")
        parser.add_argument("--corpus", type=int, default=0)
        parser.add_argument("--household", help="household id; default: the first one")

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["sample"] and not options["corpus"]:
            raise CommandError("Pass --sample, --corpus N, or both.")
        ids = all_tenant_ids()
        if options["household"]:
            ids = [i for i in ids if str(i) == options["household"]]
        if not ids:
            raise CommandError("No such household.")
        stored = 0
        with tenant_context(ids[0]):
            if options["sample"]:
                skip = {"zip_bomb.zip", "macro.xlsm"}  # refusal fixtures are not stored
                for name, data in _generator().build_all().items():
                    if name in skip:
                        continue
                    services.store(data, name, SYSTEM, source="fixture")
                    stored += 1
            for i in range(options["corpus"]):
                _, name, data = corpus_document(i)
                services.store(data, name, SYSTEM, source="fixture")
                stored += 1
        self.stdout.write(f"Stored {stored} synthetic documents.")
