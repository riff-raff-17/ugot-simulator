"""The clock the simulation runs on (invariant: real-time)."""

import ctypes
import sys
import time
from collections.abc import Callable


def time_sleep_clock() -> Callable[[], float]:
    """Returns a clock, in seconds, that counts the time `time.sleep`
    does, which other clocks may not once the computer has slept.

    On Windows that's its precise unbiased clock. Measured there
    over sleeps of 2 and 15 minutes, `time.sleep` counted 11 s of each, as
    that clock did; `time.perf_counter` counted all of them, and
    `QueryUnbiasedInterruptTime` none. Leaving out long gaps between
    readings of `time.perf_counter` wouldn't do either: programs were
    stopped for those 11 s too.

    Elsewhere it's `time.perf_counter`, and on a Windows without that
    clock, which came with Windows 10.
    """
    if sys.platform != "win32":
        return time.perf_counter
    try:
        query = ctypes.WinDLL("kernelbase").QueryUnbiasedInterruptTimePrecise
    except (AttributeError, OSError):
        return time.perf_counter
    query.argtypes = [ctypes.POINTER(ctypes.c_ulonglong)]
    query.restype = None

    def now_s() -> float:
        ticks = ctypes.c_ulonglong()  # Of 100 ns each.
        query(ctypes.byref(ticks))
        return ticks.value / 1e7

    return now_s
