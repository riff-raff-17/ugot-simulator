# 0010: Skipped-call warnings name SDK methods from a table

Status: Superseded by 0014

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

## Decision

- The fake robot keeps a table of the methods that send each request,
  written from `ugot` 0.2.13, narrowed by a field where one tells them
  apart.
- A warning names those methods, once a run for each set it names. A
  request not in the table is named by its request.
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

## Consequences

- A `ugot` release that adds or changes methods needs the table
  updated; until then, its new requests are named by request.
- Methods that send the same request with the same fields are listed
  together, and the student picks out theirs.

## Revisit if

- The SDK starts saying which method sent a request.
- Keeping the table up to date costs more than reading the SDK's
  source would.
