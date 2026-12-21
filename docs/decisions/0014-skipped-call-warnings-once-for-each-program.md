# 0014: Skipped-call warnings name SDK methods, once for each program

Status: Accepted

## Context

A student's program calls SDK methods (`turn_servo_speed`), each of
which sends a request; a request the simulator doesn't simulate gets a
warning (invariant: every-request-answered). The request's name
(`setServoRotateBySpeed`) means little to a student. In `ugot` 0.2.13,
40 of the 70 requests its methods send come from one method; the rest
are shared, `modelCommonControl` by 34. A field of the request often
tells the sharing methods apart: the model, or a servo from a motor.
The fake robot can't see which method was called: the program runs in
another process, through the unmodified SDK (invariant:
sdk-unmodified), and the service definitions it answers from
([0004](0004-any-ugot-from-0-2-13.md)) don't say which methods send a
request.

A program's `initialize()` starts the simulation again
([0013](0013-a-program-starting-starts-the-simulation-again.md)).
With each warning given once for each run of the simulator, as
[0010](0010-skipped-call-warnings-name-sdk-methods.md) had it, a
program run again showed a fresh robot beside warnings for calls it no
longer made, and the terminal said nothing new about calls it still
made.

## Decision

- The fake robot keeps a table of the methods that send each request,
  written from `ugot` 0.2.13, narrowed by a field where one tells them
  apart.
- A warning names those methods, once for each program for each set it
  names. A request not in the table is named by its request.
- A `getLanguage` request, which a program's `initialize()` sends,
  starts a program: the fake robot gives every warning again, and the
  view's Warnings panel starts again, keeping the simulator's own
  warnings, such as one about an untested `ugot`. Keep position
  ([0021](0021-keep-position-box-in-the-view.md)) doesn't change this.
- A test calls every SDK method against a fresh fake robot and checks
  that each warning it draws names it, so the weekly run against the
  newest `ugot` fails when a release adds or changes one.

## Alternatives rejected

- Working the table out at start from the installed SDK's source: no
  table to keep, but it reads UBTECH's internal code layout, which any
  release can change, and can't narrow by fields, so a skipped balance
  move would list 34 methods.
- Keeping the request's name: always right and nothing to keep, but
  students can't tie it to their code.
- A warning every time a call is skipped: a call in a loop would fill
  the terminal and the panel.
- Clearing the panel in the page when the simulation's time goes back:
  it misses a program starting with Keep position ticked, and a page
  opened later would still be sent the old warnings.

## Consequences

- A `ugot` release that adds or changes methods needs the table
  updated; until then, its new requests are named by request.
- Methods that send the same request with the same fields are listed
  together, and the student picks out theirs.
- A program's warnings stay in the panel after it ends, until the next
  program starts.
- In a notebook, running the `initialize()` cell again clears the
  panel.

## Revisit if

- The SDK starts saying which method sent a request.
- Keeping the table up to date costs more than reading the SDK's
  source would.
- Several programs connect at once.
