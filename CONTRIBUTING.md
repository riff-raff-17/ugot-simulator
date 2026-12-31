# Contributing

Thanks for helping. Read the [README](README.md) first, then
[ARCHITECTURE.md](ARCHITECTURE.md): its
[Design goals](ARCHITECTURE.md#design-goals),
[Invariants](ARCHITECTURE.md#invariants),
[Glossary](ARCHITECTURE.md#glossary) and
[Decisions](ARCHITECTURE.md#decisions), then the sections for the area
you're working in. Coding agents: [AGENTS.md](AGENTS.md) too.

## Picking up work

Open work is in GitHub Issues, and its label says what it's waiting on:

- `ready`: says what done looks like, and needs nothing more from the
  maintainers.
- `needs-robot`: waits on a test on a real robot. Anyone with a UGOT
  can take it: see [Robot tests](#robot-tests).
- `needs-decision`: waits on a decision. Take it with a proposal: see
  [Decisions](#decisions).
- `help wanted`: not planned for now; a pull request is welcome.

Take an issue nobody is assigned to:

```
gh issue list --search "no:assignee"
```

Work without an issue of its own gets one first, written as below,
including one part of a wider issue, such as one model of several.

If you have write access, assign yourself before starting; otherwise
comment on the issue to claim it, and a maintainer assigns you. Link
the pull request to the issue (`Closes #N` in its description). If an
issue turns out to need a robot test or a decision it doesn't mention,
say so in a comment on it.

## Writing an issue

Search the open issues first. For a bug, use the Bug report form.
Otherwise, say:

- the goal or the problem;
- what it's waiting on, if anything: a robot test, or a decision
  between alternatives. A maintainer labels it from that;
- when it's done, where that isn't obvious.

Write each paragraph and list item on one line: GitHub shows every line
break in an issue.

## Building and testing

With [uv](https://docs.astral.sh/uv/):

```
uv run --locked ruff format --check
uv run --locked ruff check
uv run --locked pytest
uv run ugot-sim        # the view is at the address it prints
```

Run the three `--locked` commands before opening a pull request: CI
runs them, on Linux, macOS and Windows.

- The tests use the simulator's ports, 50051, 7000 and 8050: stop any
  running `ugot-sim` first, or most of them fail.
- `-m "not slow"` leaves out the example programs, which run in real
  time.
- To run the tests in parallel, as CI does, in about the time of the
  longest: `uv run pytest -n auto`, then `uv run pytest -m serial` for
  the tests it leaves out, which can't run beside others. On macOS,
  each worker needs a loopback address of its own first, which the
  tests name if it's missing: CI's `test` job, in
  [`tests.yml`](.github/workflows/tests.yml), adds them.
- The view's browser tests, in `tests/test_view_page.py`, skip until
  `uv run playwright install chromium` has downloaded a browser for
  them.
- In a container or on a remote machine,
  `uv run ugot-sim --host 0.0.0.0` makes the simulator reachable from
  outside.

In the pull request, say what you checked by hand, and on which system,
of what CI can't check: the view, for any change to it, and stopping
with Ctrl+C on Windows, for a change to startup or shutdown. To try a
branch on Windows without a checkout, use
[`scripts/try-branch.ps1`](scripts/try-branch.ps1) (usage in its
header). For a change to the garage or a look, which have lagged there,
[`scripts/garage-lag-check.py`](scripts/garage-lag-check.py) says whether
it's slower than the last release (how to run it is at its top).

### The view

Don't edit `src/ugot_simulator/view/three/`: it's three.js copied
unchanged, and [its README](src/ugot_simulator/view/three/README.md)
says how to upgrade it. Nor `src/ugot_simulator/view/blockly/`, which is
Blockly's, [likewise](src/ugot_simulator/view/blockly/README.md). The
rest of the view
(`src/ugot_simulator/view/`) is plain ES modules served as they are,
with no npm, bundler or `package.json`
([decision 0006](docs/decisions/0006-three-js-in-the-package-no-js-build.md)).
To check a change by hand, run `uv run ugot-sim`, open the address it
prints, and run a program that moves the robot, such as
`uv run python examples/drive_square.py`.

## Robot tests

The simulator copies the real robot. What the robot does that the
SDK's code doesn't show is in [Robot behaviour](docs/robot-behaviour.md),
and nothing is built on a guess: anything else is tested on a robot
first.

Anyone with a UGOT can run a test, for a `needs-robot` issue or a pull
request that needs one. Post on it the exact code you ran, its output,
and which robot it ran on: its model, its firmware version and the
`ugot` version (`pip show ugot`). A pull request that rests on new
readings adds them to [Robot behaviour](docs/robot-behaviour.md), and a
maintainer confirms them on their own robot before it merges.

Code written for someone else to run on their robot is short and slow,
ends with a stop, and changes nothing stored on it. Without a robot,
comment on the issue with the exact code to run and what to look for,
and leave out what depends on the answer meanwhile.

## Dependencies

- Change them only with uv (`uv add`, `uv remove`), never by editing
  `pyproject.toml` or `uv.lock` by hand, and commit the lockfile.
- Before adding a runtime dependency, ask in the issue: students
  install it with pip.

## Decisions

- Record a decision that reaches past one file, is expensive to
  reverse or is likely to be proposed again in
  `docs/decisions/NNNN-kebab-case-title.md`, laid out like the latest
  record. A choice inside one file goes in a comment there, naming the
  alternative it rules out.
- A record states the choice at the level it was made: what was
  chosen, why, and what was rejected. Details that change with the
  code, such as the names of controls, files and functions, stay in
  the code and the design docs, which the record points to.
- A new record has Status `Proposed`, the next free number on `main`
  (renumber if `main` takes it first), and a line in
  [ARCHITECTURE.md's Decisions](ARCHITECTURE.md#decisions), in the same
  pull request. A maintainer sets it to `Accepted` before merging.
- To take a `needs-decision` issue, open a pull request with the record
  for the choice you propose. The code can wait until it's accepted.
- Edit an accepted record only where what it decided, why, and what
  it rejected stay as they were, such as a renamed control or file, a
  pointer, or wording; do it in the pull request that makes it untrue.
  If someone who read the old version would decide differently,
  supersede the record instead: write a new one, and change only the
  old one's Status to `Superseded by NNNN` and its Decisions line to
  `(superseded by NNNN)`. A record that changes part of another
  supersedes all of it and restates the part that still holds. A
  record's Context isn't brought up to date: it says how things stood
  when the decision was made, in that tense, with pointers to the
  records that stood then.
- To disagree with a record, cite it and say which Revisit if condition
  or new fact applies.
- A pull request that changes what the README, ARCHITECTURE.md or
  [Robot behaviour](docs/robot-behaviour.md) says updates them itself.

## Comments

A comment goes wrong when the code it talks about changes, most often
code in another file, which that change's diff doesn't show. So a
comment says what's true of the code it sits on, and names or points to
anything else rather than restating it.

- Write a comment only for what the code can't say: its contract
  (units, what `None` or an exception means, which thread may call it),
  why it's done this way, and limits that aren't obvious. Where a name,
  a type, a named constant or an assertion could say it, change the
  code instead. Not what the code does step by step, and not what
  changed: that goes in the pull request's description.
- Each file's main type gets a doc comment saying what it's for; other
  declarations only when their name and type leave out a unit, what a
  failure does or a rule for calling them.
- Name other code in backticks, as it's spelled, rather than describing
  it or what it does, so `git grep -w` finds the comment when that code
  changes. Name another function's contract; don't restate it.
- Say what a declaration requires, not who calls it: "for an unlocked
  vault" goes wrong at the next caller, "requires an unlocked vault"
  doesn't.
- Point to where a fact is recorded rather than repeating it: a
  [decision record](#decisions) as `ADR-NNNN`, an
  [invariant](ARCHITECTURE.md#invariants) as `invariant: <name>`, and,
  only when neither fits, a doc's section as `<file>.md › <heading>`,
  with the path from the repo root and the heading written whole
  (`docs/robot-behaviour.md › Camera`). Don't paraphrase what's at the
  other end.
- Don't restate a value defined elsewhere or worked out from others (a
  size, a timeout, how long a run takes): name the constant, or have
  the code compute it.
- A claim the code could check ("only", "always", "never", "off the
  main thread") is a precondition or a test, and the comment names it,
  as `invariant: <name>` above the assertion that checks it. Leave out
  how often something happens ("often", "rarely"): it changes with
  callers and nothing checks it.
- One meaning per word: [Glossary](ARCHITECTURE.md#glossary) terms as
  ARCHITECTURE.md defines them, and not one name for both a parameter
  and a local.

## Git and pull requests

- Never commit to `main`: each task gets its own branch off an
  up-to-date `main`, named for it in kebab-case (`arena-loader`).
- Never rebase or force-push a branch that's been pushed. When `main`
  moves on, merge it into your branch.
- No personal information (names, email addresses, home-folder paths)
  and no secrets in commits or pull requests. When a tool writes one
  into a file, such as an absolute path in an IDE project file, remove
  it or keep the file out of git.
- Changes reach `main` through pull requests, squash-merged once CI
  passes, so the pull request's title and description become the
  commit on `main`.
- Pull request title: imperative, under about 70 characters, no full
  stop. Description: bullets on what changed and why, as in merged pull
  requests, and what you checked by hand. GitHub takes the title from
  the branch's commit when it has only one, so write that message as
  the title; later commits are squashed, so their messages don't
  matter.
