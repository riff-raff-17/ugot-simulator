# 0008: The view gets the state by server-sent events

Status: Superseded by 0020

## Context

The view draws the simulation as it runs (see
[0005](0005-low-poly-3d-view-with-three-js.md)), so the page needs the
state many times a second. Students install with pip, so the server
should use the standard library alone, and a page left open should
recover when the simulator restarts.

## Decision

- The view server is the standard library's `ThreadingHTTPServer`, on
  port 8050 at the fake robot's address.
- Each page holds one `/state` stream of server-sent events: the arena
  once, every warning, and the state every 0.05 s.
- The page draws the robot 0.1 s behind the newest state, between the
  two states either side of that moment.

## Alternatives rejected

- Polling: a request per update, with less even timing, and
  reconnecting written by hand.
- WebSocket: framing written by hand, or a dependency, for data that
  only flows to the page.
- Drawing ahead of the newest state from the velocity: no delay, but
  the robot overshoots at every stop and wall.

## Consequences

- Each open page holds one connection and one server thread.
- The robot is drawn 0.1 s late.
- Browsers reconnect a stream that ends, so a restarted simulator
  reappears in an open page.

## Revisit if

- The page needs to send commands, such as moving a box or resetting
  the robot.
- Many open pages, or many robots, make a thread per page costly.
