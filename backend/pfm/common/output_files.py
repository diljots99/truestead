"""Where commands write their untracked credential files."""

from __future__ import annotations

import os
from pathlib import Path

from django.conf import settings


def output_file(name: str) -> Path:
    """Beside the code folder (the repository root). A container's code is read-only to the app,
    so its image sets PFM_OUTPUT_DIR to a folder it can write to."""
    folder = os.environ.get("PFM_OUTPUT_DIR")
    return Path(folder) / name if folder else Path(settings.BASE_DIR).parent / name


def shown(path: Path) -> str:
    """The bare name at the usual place, the whole path anywhere else."""
    return str(path) if os.environ.get("PFM_OUTPUT_DIR") else path.name
