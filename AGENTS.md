# Agent guide

## The project

Read the [README](README.md) first, then
[ARCHITECTURE.md](ARCHITECTURE.md): its
[Design goals](ARCHITECTURE.md#design-goals),
[Invariants](ARCHITECTURE.md#invariants),
[Glossary](ARCHITECTURE.md#glossary) and
[Decisions](ARCHITECTURE.md#decisions), then the sections for the area
you're working in.

Claude Code users: put `@AGENTS.md` in a `CLAUDE.md` in your checkout;
git ignores it.

Don't guess what the real robot does. Where the SDK's code doesn't
show it, it's in [Robot behaviour](docs/robot-behaviour.md). If what
you need isn't there, only the maintainers can test it on a robot:
post a comment on the issue with the exact code to run and what to
look for, and keep it safe: short and slow, ending with a stop, and
nothing that changes the robot's settings, firmware or the files on
it. Don't build on a guess meanwhile: leave that part out of the pull
request, or stop.

## Picking up work

Open work is in GitHub Issues. Issues labelled `ready` say what done
looks like and need nothing more from the maintainers. Take one that
nobody is assigned to:

```
gh issue list --label ready --search "no:assignee"
```

or search Issues for `is:open label:ready no:assignee`. If you have
write access, assign yourself before starting; otherwise comment on
the issue to claim it, and a maintainer assigns you. Link the pull
request to the issue (`Closes #N` in its description).

Issues labelled `needs-robot` or `needs-decision` are waiting on the
maintainers: leave them. If a `ready` issue turns out to need a robot
test or a decision, say so in a comment on the issue rather than
guessing.

## Building and testing

With [uv](https://docs.astral.sh/uv/):

```
uv run --locked ruff format --check
uv run --locked ruff check
uv run --locked pytest
uv run ugot-sim        # the view is at the address it prints
```

Run the three `--locked` commands before opening a pull request:
they're what CI runs. `ugot-sim` and the tests use the same ports:
stop any running simulator before `pytest`, or most tests fail. A
simulator started in the background ignores Ctrl+C; stop it with
`kill` (SIGTERM). In a container or on a remote machine,
`uv run ugot-sim --host 0.0.0.0` makes it reachable from outside.

CI runs the tests on Linux, macOS and Windows. In the pull request,
say what you checked by hand, and on which system, of what CI can't
check: the view, for any change to it, and stopping with Ctrl+C on
Windows, for a change to startup or shutdown.

Don't edit `src/ugot_simulator/view/three/`: it's three.js copied
unchanged, and [its README](src/ugot_simulator/view/three/README.md)
says how to upgrade it. The rest of the view
(`src/ugot_simulator/view/`) is plain ES modules served as they are,
with no npm, bundler or `package.json` (ADR-0006), no tests and no
linter. To check a change, run `uv run ugot-sim`, open the address it
prints, and run a short program that moves the robot.

## Dependencies

- Change them only with uv (`uv add`, `uv remove`), never by editing
  `pyproject.toml` or `uv.lock` by hand, and commit the lockfile.
- Before adding a runtime dependency, ask in the issue: students
  install it with pip.

## Decisions

- Don't edit an accepted record. Supersede it with a new one, and
  change only the old one's Status to `Superseded by NNNN` and its
  Decisions line to `(superseded by NNNN)`. A record that changes part
  of another supersedes all of it and restates the part that still
  holds.
- Record decisions that reach past one file, or are likely to be
  proposed again, in `docs/decisions/NNNN-kebab-case-title.md`, laid
  out like the latest record. Use the next free number on `main`, and
  renumber if `main` takes it first. A new record has Status Accepted,
  and review is where it's accepted. Add it to
  [ARCHITECTURE.md's Decisions](ARCHITECTURE.md#decisions) in the same
  pull request.
- To disagree with one, cite it and say which Revisit if condition or
  new fact applies.
- In code comments, point to a record as `ADR-NNNN` and to an
  invariant as `invariant: <name>`, rather than restating them.
- A pull request that changes what the README, ARCHITECTURE.md or
  [Robot behaviour](docs/robot-behaviour.md) says updates them itself.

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
  requests. Branch commits are squashed, so their messages don't
  matter.
