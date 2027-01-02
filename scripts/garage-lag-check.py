"""Says whether the garage lags more on this computer than it did in the
last release: PASS, NO SLOWER, FAIL or CAN'T TELL, with the numbers.

For Windows, where the garage has lagged when it didn't elsewhere. Needs
Python 3.11 or later, Microsoft Edge and internet, but no checkout. In
PowerShell, from any folder:
  Invoke-WebRequest https://raw.githubusercontent.com/riff-raff-17/ugot-simulator/main/scripts/garage-lag-check.py -OutFile garage-lag-check.py
  py garage-lag-check.py [BRANCH] [--against VERSION] [--rounds N]

Plug a laptop in, close other programs, and leave the computer alone
until it's done, with Edge's window in front: about 5 minutes, or 9 when
the branch looks slower in the first rounds. It uses the simulator's
ports, so stop any other simulator first.

It times three versions of the view: BRANCH (default: main), VERSION, a
tag (default: the last release on PyPI), and `KNOWN_LAG`, a release that
did lag. Each round opens each in an Edge of its own, in another order,
and works the garage from inside the page: every tab, every choice tried
on, and one kept. The simulator behind them is BRANCH's.

BRANCH fails, whatever the times, if it compiles a shader program or sends
a picture to the graphics card where it shouldn't, or if a trail tried on
sends more than any of VERSION's does. It also fails if, in the middle one
of its rounds, some step's frames are late by more, or its longest freeze
is longer, than in the worst of VERSION's, by more than `LOST_MARGIN_MS` or
`FREEZE_MARGIN_MS`. A choice VERSION doesn't have is held to the worst of
those it has, on the same tab.

A pass is for this computer alone: a slower one may still lag. When the
choices `KNOWN_LAG` stuttered at don't fail on their times too, as on a
fast computer, a branch that would pass is only no slower: its times
couldn't have shown lag here, though what it compiles and sends is right.
It can't tell when the window was covered, or Edge drew without a graphics
card.

It installs the simulator and Playwright into a throwaway environment,
which it deletes. It writes `RESULTS`, every round's numbers, and
`REPORT`, the table and verdict, in the folder it's run from. Exits 0
for PASS or NO SLOWER, 1 for FAIL, and 2 for CAN'T TELL or when it
couldn't run.

To try the script itself without Edge, --browser takes another browser's
program, run without a window, and each --browser-arg an argument for it.
"""

import argparse
import io
import json
import mimetypes
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import venv
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

REPOSITORY = "https://github.com/riff-raff-17/ugot-simulator"
RELEASES = "https://pypi.org/pypi/ugot-simulator/json"
VIEW = "src/ugot_simulator/view/"
VIEW_URL = "http://127.0.0.1:8050/"
# The simulator's: the fake robot's and the view's.
PORTS = (50051, 8050)
PLAYWRIGHT = "playwright==1.66.0"
RESULTS = "garage-lag-check.json"
REPORT = "garage-lag-check.txt"

# Stuttered on Windows at each choice pointed at on `KEPT_TABS` (#285).
KNOWN_LAG = "v0.19.0"

# How much worse than the last release's worst round is still a pass, in
# ms: for the longest freeze, one frame of an ordinary 60 Hz screen; for all
# the time lost in a step, two.
FREEZE_MARGIN_MS = 17
LOST_MARGIN_MS = 34
# The last release's worst counts as at least this, in ms: one frame
# missed on such a screen, which any computer does now and then.
HICCUP_MS = 34

# The tabs whose choices, once a tab's pictures are drawn, need nothing
# more sent to the graphics card to be tried on.
KEPT_TABS = ("rim", "decal", "topper")
# What `WORK_THE_GARAGE` calls the step that tries each on.
TRYING = "try each choice"

# Renderers that draw without a graphics card.
SOFTWARE = ("swiftshader", "llvmpipe", "basic render")

SIZE = {"width": 1280, "height": 720}

# Works the garage, and returns `{ renderer, usual, hidden, steps }`: the
# usual gap between frames in ms, whether the page was ever out of sight,
# and for each step what was drawn, compiled and sent, and the gaps between
# frames, in ms, that were late on any screen.
WORK_THE_GARAGE = """async () => {
  const find = (selector) => document.querySelector(selector);
  const wait = (ms) => new Promise((resolve) => { setTimeout(resolve, ms); });
  // A gap longer than this misses a frame of a 60 Hz screen.
  const LATE_MS = 25;
  // Frames with no picture drawn before a tab's are taken to be finished,
  // as the garage draws one a frame; and the longest to wait for that.
  const STILL_FRAMES = 5;
  const LONGEST_STEP_MS = 20000;

  let [pictures, programs, sent, still] = [0, 0, 0, 0];
  let gaps = [];
  let hidden = document.hidden;
  document.addEventListener('visibilitychange', () => { hidden ||= document.hidden; });
  const drawing = CanvasRenderingContext2D.prototype;
  const { drawImage } = drawing;
  drawing.drawImage = function (...args) {
    if (this.canvas.closest?.('#garage-tiles')) { pictures += 1; still = 0; }
    return drawImage.apply(this, args);
  };
  const gl = WebGL2RenderingContext.prototype;
  const { linkProgram } = gl;
  gl.linkProgram = function (...args) {
    programs += 1;
    return linkProgram.apply(this, args);
  };
  for (const name of ['texImage2D', 'texSubImage2D']) {
    const send = gl[name];
    gl[name] = function (...args) {
      const source = args.at(-1);
      if (source instanceof HTMLElement) sent += source.width * source.height;
      return send.apply(this, args);
    };
  }
  let last = performance.now();
  const tick = (time) => {
    gaps.push(time - last);
    last = time;
    still += 1;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);

  await wait(1000);
  const usual = gaps.sort((a, b) => a - b)[gaps.length >> 1];
  const steps = [];
  const measure = async (tab, kind, choice, ms, action, after) => {
    [pictures, programs, sent, still, gaps] = [0, 0, 0, 0, []];
    const start = performance.now();
    action();
    await wait(ms);
    if (after) { after(); await wait(100); }
    while (still < STILL_FRAMES && performance.now() - start < LONGEST_STEP_MS) await wait(30);
    const late = gaps.filter((gap) => gap > Math.max(LATE_MS, 1.5 * usual));
    steps.push({ tab, kind, choice, pictures, programs, sent, late });
  };
  const point = (element, at) => element.dispatchEvent(new PointerEvent(at ? 'pointerenter' : 'pointerleave'));
  const choices = (tab) => [...document.querySelectorAll(`#garage-tiles [data-part="${tab}"] [data-value]`)];
  const tryEach = async (tab, kind) => {
    for (const choice of choices(tab)) {
      if (choice.getAttribute('aria-pressed') === 'true') continue;
      await measure(tab, kind, choice.dataset.value, 250, () => point(choice, true), () => point(choice, false));
    }
  };
  const open = async (tab) => {
    const button = find(`#garage-parts [data-part="${tab}"]`);
    await measure(tab, 'point at the tab', null, 400, () => point(button, true));
    await measure(tab, 'open the tab', null, 250, () => { button.click(); point(button, false); });
  };

  await measure('garage', 'open it', null, 1500, () => find('#open-garage').click());
  // Kept from each tab: in every version, and among the costliest there.
  const KEEP = { scheme: 'midnight', rim: 'reactor', decal: 'flash', topper: 'wings', trail: 'fire' };
  for (const [tab, value] of Object.entries(KEEP)) {
    await open(tab);
    await tryEach(tab, 'try each choice');
    const kept = choices(tab).find((choice) => choice.dataset.value === value);
    await measure(tab, 'keep one', value, 800, () => { point(kept, true); kept.click(); point(kept, false); });
  }
  // Colours again, now that a rim, a decal and a topper are painted in them.
  await open('scheme');
  await tryEach('scheme', 'try each, all parts on');

  const debug = document.createElement('canvas').getContext('webgl');
  const info = debug?.getExtension('WEBGL_debug_renderer_info');
  const renderer = info ? debug.getParameter(info.UNMASKED_RENDERER_WEBGL) : 'unknown';
  return { renderer, usual, hidden, steps };
}"""


class CannotRun(Exception):
    """Why the check couldn't be made, for the person running it."""


# --- Judging. A round is what `WORK_THE_GARAGE` returns.


def by_step(round_: dict) -> dict[tuple[str, str], list[dict]]:
    """Returns the round's steps, by tab and kind."""
    steps: dict[tuple[str, str], list[dict]] = {}
    for step in round_["steps"]:
        steps.setdefault((step["tab"], step["kind"]), []).append(step)
    return steps


def lost_ms(step: dict, usual: float) -> float:
    """Returns the time lost to late frames in `step`: for a step that
    draws pictures, a picture's share, as versions have different numbers
    of them.
    """
    lost = sum(gap - usual for gap in step["late"])
    return lost / max(1, step["pictures"])


def times(round_: dict, choices: set[str | None]) -> dict[tuple[str, str], tuple]:
    """Returns for each step of `round_`, by tab and kind, the time lost in
    it and its longest freeze, in ms, over those of its choices in `choices`.
    """
    usual = round_["usual"]
    result = {}
    for name, steps in by_step(round_).items():
        chosen = [step for step in steps if step["choice"] in choices]
        result[name] = (
            sum(lost_ms(step, usual) for step in chosen),
            max((gap for step in chosen for gap in step["late"]), default=0.0),
        )
    return result


def slower(rounds: list[dict], baseline: list[dict]) -> list[str]:
    """Returns how `rounds`' times are worse than `baseline`'s, a line for
    each: the median round against the worst of the baseline's.
    """
    known = {step["choice"] for step in baseline[0]["steps"]}
    mine = [times(round_, known) for round_ in rounds]
    theirs = [times(round_, known) for round_ in baseline]
    found = []

    def compare(name: str, ours: list[tuple], worst: tuple) -> None:
        for what, i, margin in (
            ("late by", 0, LOST_MARGIN_MS),
            ("frozen for", 1, FREEZE_MARGIN_MS),
        ):
            middle = statistics.median(each[i] for each in ours)
            if middle > max(worst[i], HICCUP_MS) + margin:
                found.append(f"{name}: {what} {middle:.0f} ms, not {worst[i]:.0f}")

    for name in theirs[0]:
        worst = tuple(max(each[name][i] for each in theirs) for i in (0, 1))
        compare(": ".join(name), [each[name] for each in mine], worst)

    # New choices, each against the worst one there was on its tab.
    for name, steps in by_step(rounds[0]).items():
        for choice in [s["choice"] for s in steps if s["choice"] not in known]:
            each_known = [
                times(round_, {step["choice"]})[name]
                for round_ in baseline
                for step in by_step(round_)[name]
            ]
            worst = tuple(max(each[i] for each in each_known) for i in (0, 1))
            ours = [times(round_, {choice})[name] for round_ in rounds]
            compare(f"{': '.join(name)}: {choice} (new)", ours, worst)
    return found


def miscounted(rounds: list[dict], baseline: list[dict]) -> list[str]:
    """Returns what `rounds` compile or send that they shouldn't, a line
    for each. The counts are the same in every round.

    A choice outside `KEPT_TABS` may send as much as the most any of
    `baseline`'s on its tab does, rather than as much as it did itself, so
    that one drawn anew can have a larger picture.
    """
    before = by_step(baseline[0])
    found = []
    for step in rounds[0]["steps"]:
        name = ": ".join(filter(None, (step["tab"], step["kind"], step["choice"])))
        if step["programs"]:
            found.append(f"{name}: {step['programs']} shader programs compiled")
        if step["kind"] != TRYING:
            continue
        allowed = 0
        if step["tab"] not in KEPT_TABS:
            allowed = max(each["sent"] for each in before[step["tab"], TRYING])
        if step["sent"] > allowed:
            found.append(
                f"{name}: {step['sent'] / 1000:.0f} thousand pixels sent, "
                f"not {allowed / 1000:.0f}"
            )
    return found


def report(rounds: dict[str, list[dict]]) -> str:
    """Returns a table of each step's times, the median round's, for each
    version in `rounds`, the branch first: over the choices that all of them
    have, then for each other choice of the branch's. Those it lacks aren't
    in it.
    """
    known = set.intersection(
        *({step["choice"] for step in each[0]["steps"]} for each in rounds.values())
    )

    def cell(version: list[dict], step: tuple[str, str], choices: set) -> str:
        """Returns `-` for a version with none of `choices` at `step`."""
        if not any(each["choice"] in choices for each in by_step(version[0])[step]):
            return "-"
        each_round = [times(round_, choices)[step] for round_ in version]
        return " / ".join(
            f"{statistics.median(each[i] for each in each_round):.0f}" for i in (0, 1)
        )

    branch = by_step(next(iter(rounds.values()))[0])
    rows = [(": ".join(step), step, known) for step in branch]
    rows += [
        (": ".join((*step, each["choice"])), step, {each["choice"]})
        for step, steps in branch.items()
        for each in steps
        if each["choice"] not in known
    ]
    width = max(len(name) for name, *_ in rows) + 2
    lines = [
        "Time lost to late frames / longest freeze, in ms:",
        " " * width + "".join(version[:16].rjust(18) for version in rounds),
    ]
    for name, step, choices in rows:
        cells = [cell(version, step, choices) for version in rounds.values()]
        lines.append(name.ljust(width) + "".join(c.rjust(18) for c in cells))
    return "\n".join(lines)


def verdict(rounds: dict[str, list[dict]]) -> tuple[str, list[str]]:
    """Returns PASS, NO SLOWER, FAIL or CAN'T TELL and why, a line for each
    reason. `rounds` has the branch's rounds first, then the last release's,
    then `KNOWN_LAG`'s.
    """
    branch, baseline, known_lag = rounds.values()
    wrong = miscounted(branch, baseline)
    every = [round_ for each in rounds.values() for round_ in each]
    renderer = every[0]["renderer"]
    # Why the times say nothing.
    unfit = []
    if any(round_["hidden"] for round_ in every):
        unfit.append("the browser's window was hidden or covered")
    if any(name in renderer.lower() for name in SOFTWARE):
        unfit.append(f"the browser drew without a graphics card: {renderer}")
    if unfit:
        return "FAIL" if wrong else "CAN'T TELL", wrong + unfit
    if found := wrong + slower(branch, baseline):
        return "FAIL", found
    stutters = tuple(f"{tab}: {TRYING}" for tab in KEPT_TABS)
    if not any(line.startswith(stutters) for line in slower(known_lag, baseline)):
        return "NO SLOWER", [
            "no slower than the last release, and its shaders and pixels were right",
            (
                f"{KNOWN_LAG}, which stuttered on Windows, hardly did here: on a "
                "slower computer, there could be lag this one can't show"
            ),
        ]
    return "PASS", [f"no slower than the last release, where {KNOWN_LAG} was"]


# --- Running.


def fetched(url: str) -> bytes:
    """Returns what's at `url`. Raises `CannotRun` if it can't be had."""
    try:
        with urllib.request.urlopen(url, timeout=60) as response:
            return response.read()
    except urllib.error.URLError as error:
        raise CannotRun(f"couldn't download {url}: {error}") from error


def view_files(version: str) -> dict[str, bytes]:
    """Returns the view's files in `version`, a branch or a tag, by their
    path in the view's folder.
    """
    archive = zipfile.ZipFile(
        io.BytesIO(fetched(f"{REPOSITORY}/archive/{version}.zip"))
    )
    files = {}
    for name in archive.namelist():
        # In a folder named for the repository and the version.
        path = name.partition("/")[2]
        if path.startswith(VIEW) and not path.endswith("/"):
            files[path.removeprefix(VIEW)] = archive.read(name)
    return files


def in_use(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def played(playwright, files: dict[str, bytes], args: argparse.Namespace) -> dict:
    """Returns a round of the view made of `files` (`view_files`), in a
    browser of its own.
    """
    how = {"executable_path": args.browser} if args.browser else {"channel": "msedge"}
    browser = playwright.chromium.launch(
        headless=bool(args.browser), args=args.browser_arg, **how
    )
    try:
        page = browser.new_page(viewport=SIZE)

        def answer(route) -> None:
            path = urlsplit(route.request.url).path.lstrip("/") or "index.html"
            if path not in files:
                route.continue_()
                return
            kind = "text/javascript" if path.endswith(".js") else None
            kind = kind or mimetypes.guess_type(path)[0] or "application/octet-stream"
            route.fulfill(body=files[path], content_type=kind)

        page.route("**/*", answer)
        page.goto(VIEW_URL)
        page.wait_for_selector("#connection.connected", timeout=60_000)
        # The arena's own first frames aren't the garage's.
        page.wait_for_timeout(1500)
        return page.evaluate(WORK_THE_GARAGE)
    finally:
        browser.close()


def check(args: argparse.Namespace) -> int:
    """Runs the check in the environment `main` made. Returns its exit code."""
    # Only there.
    from playwright.sync_api import Error, sync_playwright

    against = args.against or "v" + json.loads(fetched(RELEASES))["info"]["version"]
    versions = list(dict.fromkeys([args.branch, against, KNOWN_LAG]))
    if len(versions) < 3:
        raise CannotRun(f"BRANCH and VERSION must differ, and neither be {KNOWN_LAG}")
    print(f"Comparing {versions[0]} with {against}, and with {KNOWN_LAG}, which lagged")
    files = {version: view_files(version) for version in versions}
    rounds: dict[str, list[dict]] = {version: [] for version in versions}

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as arenas:
        simulator = subprocess.Popen(
            [sys.executable, "-m", "ugot_simulator"],
            cwd=arenas,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            deadline = time.monotonic() + 60
            while not in_use(PORTS[1]):
                if simulator.poll() is not None or time.monotonic() > deadline:
                    raise CannotRun("the simulator didn't start")
                time.sleep(0.2)
            with sync_playwright() as playwright:
                for again in (False, True):
                    if again:
                        print("Slower so far: as many rounds again, to be sure")
                    for _ in range(args.rounds):
                        done = len(rounds[against])
                        turn = done % len(versions)
                        for version in versions[turn:] + versions[:turn]:
                            print(f"  round {done + 1}: {version}", flush=True)
                            rounds[version].append(
                                played(playwright, files[version], args)
                            )
                    answer, reasons = verdict(rounds)
                    branch, baseline, _ = rounds.values()
                    # The counts are the same in every round.
                    if answer != "FAIL" or miscounted(branch, baseline):
                        break
        except Error as error:
            raise CannotRun(f"the browser failed: {error}") from error
        finally:
            simulator.terminate()
            simulator.wait()
            Path(args.results).write_text(json.dumps(rounds), encoding="utf-8")

    first = rounds[against][0]
    summary = "\n".join(
        [
            f"{first['renderer']}, {first['usual']:.1f} ms between frames",
            "",
            report(rounds),
            "",
            answer,
            *(f"  {reason}" for reason in reasons),
        ]
    )
    Path(args.results).with_name(REPORT).write_text(summary + "\n", encoding="utf-8")
    print(f"\n{summary}")
    print(f"\nSummary: {REPORT}, in this folder")
    return {"PASS": 0, "NO SLOWER": 0, "FAIL": 1}.get(answer, 2)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("branch", nargs="?", default="main", metavar="BRANCH")
    parser.add_argument(
        "--against", metavar="VERSION", help="default: the last release"
    )
    parser.add_argument("--rounds", type=int, default=3, metavar="N")
    parser.add_argument("--browser", metavar="PROGRAM", help="instead of Edge")
    parser.add_argument("--browser-arg", action="append", default=[], metavar="ARG")
    # Set by the script itself, on running in the environment it made.
    parser.add_argument("--results", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be at least 1")
    try:
        if args.results:
            return check(args)
        if used := [port for port in PORTS if in_use(port)]:
            raise CannotRun(f"port {used[0]} is in use: stop the other simulator")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            print("Making a throwaway Python environment, about a minute", flush=True)
            venv.create(folder, with_pip=True)
            python = Path(
                folder,
                *(("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")),
            )
            archive = f"{REPOSITORY}/archive/{args.branch}.zip"
            pip = [python, "-m", "pip", "install", "--quiet", "--no-cache-dir"]
            if subprocess.run(
                [*pip, "--disable-pip-version-check", archive, PLAYWRIGHT], check=False
            ).returncode:
                raise CannotRun(f"installing failed: is {args.branch} on GitHub?")
            results = Path(RESULTS).resolve()
            code = subprocess.run(
                [python, __file__, *sys.argv[1:], "--results", results], check=False
            ).returncode
            if results.exists():
                # Not its path, which can hold the person's name.
                print(f"Every round's numbers: {RESULTS}, in this folder")
            return code
    except CannotRun as error:
        print(f"Couldn't run: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
