import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import pytest

# Both ways a student can start the simulator.
COMMANDS = [
    [shutil.which("ugot-sim", path=Path(sys.executable).parent)],
    [sys.executable, "-m", "ugot_simulator"],
]


@pytest.mark.parametrize("command", COMMANDS, ids=["ugot-sim", "python -m"])
def test_start_command_reports_version(command):
    assert command[0] is not None, "ugot-sim isn't installed next to this Python"
    result = subprocess.run(
        [*command, "--version"], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == f"ugot-sim {version('ugot-simulator')}"
