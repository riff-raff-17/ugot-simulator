"""The simulation's clock, on the system the tests run on."""

import sys
import time
from itertools import pairwise

from ugot_simulator.clock import time_sleep_clock


def test_clock_is_windows_own_on_windows_alone():
    # Without it there, the simulator would run on `time.perf_counter`
    # and nothing would say so.
    assert (time_sleep_clock() is time.perf_counter) == (sys.platform != "win32")


def test_clock_keeps_time_with_perf_counter():
    clock = time_sleep_clock()
    before_s = time.perf_counter()
    start_s = clock()
    started_s = time.perf_counter()
    time.sleep(0.2)
    ending_s = time.perf_counter()
    end_s = clock()
    after_s = time.perf_counter()

    # The two needn't tick at quite the same rate.
    assert ending_s - started_s - 0.005 <= end_s - start_s
    assert end_s - start_s <= after_s - before_s + 0.005


def test_clock_moves_in_fine_steps():
    # Windows' other clocks can move in steps of up to 15.6 ms, which
    # would end moves that much late.
    clock = time_sleep_clock()
    readings = [clock()]
    until_s = time.perf_counter() + 0.05
    while len(readings) < 20 or time.perf_counter() < until_s:
        readings.append(clock())

    steps = [later - earlier for earlier, later in pairwise(readings)]
    assert min(steps) >= 0
    assert min(step for step in steps if step > 0) < 0.0005
