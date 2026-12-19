# Agent guide

What's only for coding agents. The workflow everyone follows, and the
docs to read first, are in [CONTRIBUTING.md](CONTRIBUTING.md): read it
before changing anything.

## The real robot

Don't guess what the real robot does. Where the SDK's code doesn't
show it, it's in [Robot behaviour](docs/robot-behaviour.md). If what
you need isn't there, stop and ask the person you're working for
whether they can test it on a robot. If they can, write the test as
[Robot tests](CONTRIBUTING.md#robot-tests) says, within its limits for
code someone else runs, even on their own robot, with what to look
for, for them to run: never run code on a robot yourself. If they
can't, ask for the test on the issue. Don't build on a guess
meanwhile: leave that part out of the pull request, or stop.

## Issues and pull requests

Before starting, find the issue the work is for, or write one, as
[Picking up work](CONTRIBUTING.md#picking-up-work) says. When it's
done, write the pull request's title and description as
[Git and pull requests](CONTRIBUTING.md#git-and-pull-requests) says,
with the issue it closes and what was checked by hand, on which
system, and give them to the person you're working for unless you
open the pull request yourself.

## Running the simulator

A simulator started in the background ignores Ctrl+C: stop it with
`kill` (SIGTERM), and before running the tests, which use its ports.

## Claude Code

Put `@AGENTS.md` and `@CONTRIBUTING.md` in a `CLAUDE.md` in your
checkout; git ignores it. Claude Code's configuration (`.claude/`,
`CLAUDE.md` in any folder, `.mcp.json`, `.worktreeinclude`) stays in
your checkout: a check fails any pull request that holds it.
