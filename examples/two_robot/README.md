# Two-robot demo

`robot-a` simulates a publisher robot: a dedicated 100 Hz loop publishes
`DriveCmd` on the Critical topic `cmd` and a 160x120 F32 tensor on the Bulk
topic `camera` every 100 ms. `robot-b` subscribes to both topics: a 100 Hz
critical thread takes `cmd` and records deadline misses with
`DeadlineTracker`, while a separate non-critical worker takes the newest
camera tensor, burns 5 ms as fake inference, and never runs on the critical
thread.

The message lives in `messages/DriveCmd.pulse` and is compiled by the Pulse
compiler (`pulsec` in `flesh-tools`) into `build/generated/drive_cmd.blood`
(`DriveCmd` + `impl flesh.Message`); the Flesh CLI `flesh` runs it
automatically and the generated file is ignored by git. Node code contains
no addresses or ports: it calls `flesh.Node.open("robot-a")` /
`flesh.Node.open("robot-b")`, and transport settings come from `FLESH_*`
environment variables.

## Local loopback run

From the repository root, load the core Flesh checkout in this terminal first
(replace `<path-to-flesh>` with your `flesh` repository checkout):

```sh
flesh workspace add <path-to-flesh>
flesh build
```

That regenerates the message code and builds `two_robot.main` into
`examples/two_robot/build/two_robot`. Run the two roles in two terminals:

```sh
# terminal 1: robot B (receiver)
FLESH_ROBOT_ID=2 FLESH_CONTROL_PORT=17461 FLESH_BULK_PORT=17462 \
    examples/two_robot/build/two_robot robot-b --seconds 4

# terminal 2: robot A (publisher, static peer points at B)
FLESH_ROBOT_ID=1 FLESH_CONTROL_PORT=17460 FLESH_BULK_PORT=17463 \
FLESH_PEERS="127.0.0.1:17461:17462" \
    examples/two_robot/build/two_robot robot-a --seconds 3
```

Robot B prints `stats ...` lines and a final `result misses=... received=...`
line.

## Two-host procedure

Build on each robot with `flesh build` from the repository root (or
`flesh build .` from this directory), then copy `build/two_robot`.
Ports used in this demo: A control
17460 / bulk 17463; B control 17461 / bulk 17462 (set through `FLESH_*`
environment variables).

On robot B:

```sh
FLESH_ROBOT_ID=2 FLESH_CONTROL_PORT=17461 FLESH_BULK_PORT=17462 \
FLESH_DISCOVERY_PORT=7401 \
    build/two_robot robot-b --seconds 30
```

On robot A:

```sh
FLESH_ROBOT_ID=1 FLESH_CONTROL_PORT=17460 FLESH_BULK_PORT=17463 \
FLESH_DISCOVERY_PORT=7401 FLESH_PEERS="<B-IP>:17461:17462" \
    build/two_robot robot-a --seconds 30
```

Open ports in the firewall:

| Purpose | Protocol | Ports |
| --- | --- | --- |
| Control plane (`cmd`) | UDP | 17460 (A), 17461 (B) |
| Bulk plane (camera tensors) | TCP | 17462 (B), 17463 (A) |
| Discovery beacons | UDP | 7401 (multicast 239.255.77.77) |

### Static peers and discovery

`FLESH_PEERS` is a semicolon-separated list of `host:control_port:bulk_port`.
Publishers send to the union of static peers and live discovered peers.
Discovery uses UDP multicast on `FLESH_DISCOVERY_PORT` (default 7401;
beacons every second, 3 s expiry, BYE on stop); if multicast is blocked on
WiFi, set `FLESH_DISCOVERY_PORT=0` and keep the `FLESH_PEERS` static peer on
A and the demo still works. `robot-b` only subscribes, so it needs no
`FLESH_PEERS`.

### Environment variables

| Variable | Default | Meaning |
| --- | --- | --- |
| `FLESH_ROBOT_ID` | hash of node name | unique robot id |
| `FLESH_CONTROL_PORT` | `20000 + hash(name) % 10000` | UDP control port |
| `FLESH_BULK_PORT` | `30000 + hash(name) % 10000` | TCP bulk port |
| `FLESH_DISCOVERY_PORT` | 7401 | UDP discovery port (0 = off) |
| `FLESH_PEERS` | empty | static peers `host:control:bulk;...` |

CLI: `two_robot <robot-a|robot-b> [--seconds N]` (`--seconds` defaults to
10).
