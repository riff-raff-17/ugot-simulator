# 0025: `scan_device()` doesn't find the simulator

Status: Accepted

## Context

The SDK's `scan_device()` asks the robot nothing: for 3 s it listens on
the network, over mDNS with `zeroconf`, which `ugot` installs, for the
names the robot gives its service, and returns the devices it hears, by
name and address. The fake robot answers requests
([0001](0001-fake-robot-behind-real-sdk.md)), so it never sees the call.
The fake robot listens at 127.0.0.1 unless `--host` says otherwise, and
the README has programs give `initialize()` that address.

Nobody here finds a robot with `scan_device()`: a robot's address can
be read off the robot, and the simulator's is always 127.0.0.1, so
programs give `initialize()` the address.

## Decision

The simulator doesn't advertise itself: `scan_device()` returns what it
would without it, nothing or the real robots on the network. A program
finds the simulator by the address `ugot-sim` prints, 127.0.0.1, as it
finds a robot by the address read off it.

## Alternatives rejected

- Advertising the simulator under the robot's service names, with
  `zeroconf`: mDNS goes out on the network, so every classmate's scan
  would list every student's simulator. At 127.0.0.1, each would be the
  scanning computer itself; at the computer's own address, the fake
  robot isn't listening there unless `--host 0.0.0.0` lets anyone on
  the network drive it ([0026](0026-other-computers-can-watch-the-view-alone-within-limits.md)).
  Answering mDNS also means listening on the network at every start,
  which with the firewall on makes macOS and Windows ask whether Python
  may accept connections, for programs that never scan. School networks
  often block mDNS anyway.
- Advertising only to this computer, over the loopback address: mDNS
  over loopback is untried on macOS and Windows, and still listens for
  every program, scan or not.
- Advertising only under `--host 0.0.0.0`: the robot then shows up in
  every scan on the network, for anyone's program to drive.

## Consequences

- A program that picks its robot from `scan_device()`'s answer finds no
  simulator: it gets `{}` and fails on its own, or, in a room with real
  robots, picks one of those. Its student changes it to
  `initialize('127.0.0.1')`.
- `scan_device()` gets no skipped-call warning, as the simulator can't
  see it.
- Scanning takes its 3 s, as on the robot.

## Revisit if

- Students' programs or their course material rely on `scan_device()`
  to find the robot.
- The simulator listens on the network anyway, for another reason.
