"""How much memory is free, so that extra processes never crowd out the computer."""

from __future__ import annotations

import ctypes
import os
import sys


def use_one_maths_thread() -> None:
    """Run first in every extra process, before it loads numpy.

    The maths library otherwise reserves memory for each processor thread, about
    1.6 GB per process on a 32-thread laptop, of which almost nothing is used.
    This module must stay free of numpy for that reason.
    """
    os.environ["OPENBLAS_NUM_THREADS"] = "1"


def free_memory_bytes() -> int | None:
    """Memory that new processes can use now, or None when the system does not say."""
    if sys.platform == "win32":
        return _windows_free_memory()
    try:
        return os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
    except (AttributeError, OSError, ValueError):
        return None


class _MemoryStatus(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_ulong),
        ("load", ctypes.c_ulong),
        ("total_physical", ctypes.c_ulonglong),
        ("free_physical", ctypes.c_ulonglong),
        ("total_commit", ctypes.c_ulonglong),
        ("free_commit", ctypes.c_ulonglong),
        ("total_virtual", ctypes.c_ulonglong),
        ("free_virtual", ctypes.c_ulonglong),
        ("free_extended", ctypes.c_ulonglong),
    ]


def _windows_free_memory() -> int | None:
    status = _MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    # Windows refuses new memory once its commit limit is reached, even with RAM free.
    return min(status.free_physical, status.free_commit)
