"""The built wheel, which students install. The other tests import the
package from `src/`, so they'd pass with the view's files missing from
it (ADR-0006).
"""

import os
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
PACKAGE = ROOT / "src" / "ugot_simulator"


def test_wheel_holds_every_view_file(tmp_path):
    # `uv run` sets `UV` to the uv that runs the tests.
    uv = os.environ.get("UV") or shutil.which("uv")
    assert uv, "uv isn't installed: it builds the wheel"
    subprocess.run(
        [uv, "build", "--wheel", "--out-dir", str(tmp_path), str(ROOT)],
        check=True,
        capture_output=True,
    )
    [wheel] = tmp_path.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        in_wheel = set(archive.namelist())

    view_files = {
        f"ugot_simulator/{path.relative_to(PACKAGE).as_posix()}"
        for path in (PACKAGE / "view").rglob("*")
        if path.is_file() and not path.name.startswith(".")
    }
    assert view_files
    assert view_files - in_wheel == set()
