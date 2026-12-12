# 0007: Require Python 3.11 or later

Status: Accepted

## Context

Students install the simulator with pip, next to the `ugot` SDK, which
runs on Python 3.7 and later. Python 3.10 stopped getting security
fixes in October 2026, and libraries are dropping it: Pillow, which
`ugot` depends on, fixes known vulnerabilities only in releases that
need Python 3.11, so on 3.10 students would keep a vulnerable Pillow.
The simulator isn't released yet, so nobody installs it on 3.10 today.

## Decision

The simulator requires Python 3.11 or later.

## Alternatives rejected

- Keep Python 3.10: more students can install it, but they run an
  unsupported Python and a Pillow with known vulnerabilities, and each
  library that drops 3.10 holds the simulator back.
- Python 3.12 or later: a longer time before the next raise, but more
  students would need a new Python, for nothing the simulator needs.

## Consequences

- A student on Python 3.10 or earlier can't install the simulator,
  though their programs still run on the robot; they need a newer
  Python, with `ugot` installed into it.
- The code may use what Python 3.11 adds, and the tests run on it.

## Revisit if

- Python 3.11 stops getting security fixes (October 2027), or a
  dependency drops it.
- Students turn out to be held to an older Python, such as by school
  computers or a course's setup.
