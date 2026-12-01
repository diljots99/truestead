"""Largest-remainder allocation now lives in the shared kernel (`pfm.common.allocation`).

Re-exported here so F01 code and tests keep working unchanged (F02 T014, research R3).
"""

from pfm.common.allocation import Allocation, allocate

__all__ = ["Allocation", "allocate"]
