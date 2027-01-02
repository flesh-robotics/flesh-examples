# Talker and listener

A minimal publisher/subscriber pair, the Flesh equivalent of the ROS 2
`demo_nodes_cpp` talker/listener tutorial.

- **talker**: publishes `std_msgs.String { data }` with data `"Hello World: N"`
  on topic `chatter` at `rate_hz` (u64 live parameter, default 2 Hz) and
  prints `Publishing: 'Hello World: N'`. The generated Blood type is
  `std_msgs.r#String` because `String` is a Blood builtin alias. It re-reads
  the live value each loop, so `flesh param set talker rate_hz 10` changes the
  publish interval without restarting the node.
- **listener**: subscribes to `chatter` and prints `I heard: Hello World: N`
  for each message.

The message comes from the `std_msgs` package in the separate `flesh-msgs`
repository (`flesh-msgs/std_msgs/messages/String.msg`), not from a local
message file. `std_msgs` is loaded as a workspace underlay together with the
core `flesh` package; `flesh build` stages both underlays and generates the
message code. Both programs call `flesh.Node.open("talker")` /
`flesh.Node.open("listener")`; addresses, ports, peers and parameters come
from `FLESH_*` environment variables (or the Flesh CLI wrapper), not from
code. Neither program takes its own CLI options.

## Build

From the repository root, load the core Flesh and `flesh-msgs` checkouts in
this terminal first (replace `<path-to-flesh-core>` and
`<path-to-flesh-msgs>` with your checkouts):

```sh
flesh workspace add <path-to-flesh-core>
flesh workspace add <path-to-flesh-msgs>
flesh build                        # all packages
# or only this example:
flesh build examples/talker_listener
```

Both programs are built into `examples/talker_listener/build/listener` and
`examples/talker_listener/build/talker`.

## Launch file and parameters

`launch/talker_listener.yaml` starts both nodes with static loopback ports,
the talker pointed at the listener, and the talker's `rate_hz` parameter set
from the launch argument `rate_hz` (default 4):

```sh
# from the repository root, with the core flesh and flesh-msgs workspaces loaded
flesh workspace add <path-to-flesh-core>
flesh workspace add <path-to-flesh-msgs>
flesh launch list talker_listener
flesh launch talker_listener talker_listener
flesh launch talker_listener talker_listener --arg rate_hz=10
```

`flesh launch` prefixes each child's output with its node name and stops all
children together on Ctrl-C or when a child fails. While the nodes run, the
talker's declared parameter is visible over live discovery:

```sh
flesh param get talker rate_hz
flesh param list talker
flesh param dump talker
```

Parameters can also be passed to a single node with
`flesh run --param rate_hz=10 talker_listener talker` (or after the node).
Launch `params` values override inherited and node-env `FLESH_PARAMS`, which
override inherited values. See the core `docs/USER_GUIDE.md` and
`flesh-tools/docs/CLI_REFERENCE.md`.

## Two-terminal walkthrough (no configuration)

From the repository root, run the listener in one terminal and the talker in
another:

```sh
# shell 1
flesh run talker_listener listener

# shell 2
flesh run talker_listener talker
```

Each node derives its robot id and default ports from its name and discovery
is on by default (UDP 7401), so the talker finds the listener within about a
second; messages after that print `I heard: Hello World: N`. (The first one
or two `Publishing:` lines can be emitted before discovery completes.) Both
run until Ctrl-C.

To bound a terminal pair with explicit ports and a static peer, wrap the
commands with `timeout`:

```sh
flesh build examples/talker_listener

# shell 1
FLESH_ROBOT_ID=2 FLESH_CONTROL_PORT=17465 FLESH_BULK_PORT=17467 \
timeout 10 examples/talker_listener/build/listener

# shell 2
FLESH_ROBOT_ID=1 FLESH_CONTROL_PORT=17464 FLESH_BULK_PORT=17466 \
FLESH_PEERS="127.0.0.1:17465:17467" \
timeout 10 examples/talker_listener/build/talker
```

## Two hosts

On the listener host:

```sh
FLESH_ROBOT_ID=2 FLESH_CONTROL_PORT=17465 FLESH_BULK_PORT=17467 build/listener
```

On the talker host:

```sh
FLESH_ROBOT_ID=1 FLESH_CONTROL_PORT=17464 FLESH_BULK_PORT=17466 \
FLESH_PEERS="<listener-ip>:17465:17467" build/talker
```

Open UDP 17465 inbound on the listener host (and the talker's UDP 17464 for
the return path). `FLESH_PEERS` supports several entries separated by `;`.

## Files and options

| File | Contents |
| --- | --- |
| `launch/talker_listener.yaml` | declarative launch file for both nodes |
| `src/talker.blood` | publisher program (`talker_listener.talker.main`) |
| `src/listener.blood` | subscriber program (`talker_listener.listener.main`) |

The message type is `std_msgs.String` from `flesh-msgs` (`std_msgs.r#String`
in Blood code).

Talker parameter: `rate_hz` (`u64`, default 2). Environment (all optional):
`FLESH_ROBOT_ID` (default hash of node name), `FLESH_CONTROL_PORT` /
`FLESH_BULK_PORT` (default derived from the node name), `FLESH_DISCOVERY_PORT`
(default 7401, `0` disables), `FLESH_PEERS` (default empty), `FLESH_PARAMS`
(JSON parameter overrides, normally set by `flesh run --param` or
`flesh launch`). See `docs/USER_GUIDE.md`.
