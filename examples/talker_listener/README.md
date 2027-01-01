# Talker and listener

A minimal publisher/subscriber pair, the Flesh equivalent of the ROS 2
`demo_nodes_cpp` talker/listener tutorial.

- **talker**: publishes `HelloMsg { seq, data }` with data `"Hello World: N"`
  on the topic `chatter` at `rate_hz` (u64 live parameter, default 2 Hz —
  every 500 ms) and prints `Publishing: 'Hello World: N'`. It re-reads the
  live value each loop, so `flesh param set talker rate_hz 10` changes the
  publish interval without restarting the node.
- **listener**: subscribes to `chatter` and prints `I heard: Hello World: N`
  for each message.

The message is defined in `messages/HelloMsg.msg` and compiled by the message
compiler (`msgc` in `flesh-tools`) into `build/generated/hello_msg.blood` (the Flesh
CLI `flesh` does this automatically before building). Both programs call
`flesh.Node.open("talker")` / `flesh.Node.open("listener")`; addresses, ports,
peers and startup parameters come from `FLESH_*` environment variables (or the
Flesh CLI wrapper), not from code.

## Build

From the repository root, load the core Flesh checkout in this terminal first
(replace `<path-to-flesh>` with your `flesh` repository checkout):

```sh
flesh workspace add <path-to-flesh>
flesh build                        # all packages
# or only this example:
flesh build examples/talker_listener
```

Both programs are built into `examples/talker_listener/build/listener` and
`examples/talker_listener/build/talker`.

## Launch file and parameters

`launch/talker_listener.yaml` starts both nodes with static loopback ports,
the talker pointed at the listener, and the talker's `rate_hz` parameter set
from the launch argument `rate_hz` (default 4). `count` is also a launch
argument (default 0 = run until Ctrl-C):

```sh
# from the repository root, with the core flesh workspace loaded
flesh workspace add <path-to-flesh>
flesh launch list talker_listener
flesh launch talker_listener talker_listener
flesh launch talker_listener talker_listener --arg rate_hz=10 --arg count=20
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
`flesh run --param rate_hz=10 talker_listener talker`; launch `params` values
override inherited and node-env `FLESH_PARAMS`, which override inherited
values. See the core `docs/USER_GUIDE.md` and `flesh-tools/docs/CLI_REFERENCE.md`.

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

### Bounded run with explicit ports and static peer

To exit automatically after N messages, give the two nodes explicit ports and
point the talker at the listener. From the repository root:

```sh
flesh build examples/talker_listener

# shell 1
FLESH_ROBOT_ID=2 FLESH_CONTROL_PORT=17465 FLESH_BULK_PORT=17467 \
examples/talker_listener/build/listener --count 5

# shell 2
FLESH_ROBOT_ID=1 FLESH_CONTROL_PORT=17464 FLESH_BULK_PORT=17466 \
FLESH_PEERS="127.0.0.1:17465:17467" \
examples/talker_listener/build/talker --count 5
```

You can also run the entries directly through `flesh run` after building:

```sh
FLESH_ROBOT_ID=2 FLESH_CONTROL_PORT=17465 FLESH_BULK_PORT=17467 \
flesh run talker_listener listener --count 5
FLESH_ROBOT_ID=1 FLESH_CONTROL_PORT=17464 FLESH_BULK_PORT=17466 \
FLESH_PEERS="127.0.0.1:17465:17467" \
flesh run talker_listener talker --count 5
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
| `messages/HelloMsg.msg` | message definition (`u64 seq`, `string data`) |
| `build/generated/hello_msg.blood` | generated struct + `flesh.Message` impl (ignored, rebuilt) |
| `launch/talker_listener.yaml` | declarative launch file for both nodes |
| `src/chatter.blood` | topic name constant |
| `src/talker.blood` | publisher program (`talker_listener.talker.main`) |
| `src/listener.blood` | subscriber program (`talker_listener.listener.main`) |

CLI: `talker [--count N]`, `listener [--count N]` (`0` = run until
interrupted). Talker parameter: `rate_hz` (`u64`, default 2). Environment (all
optional): `FLESH_ROBOT_ID` (default hash of node name),
`FLESH_CONTROL_PORT` / `FLESH_BULK_PORT` (default derived from the node name),
`FLESH_DISCOVERY_PORT` (default 7401, `0` disables), `FLESH_PEERS` (default
empty), `FLESH_PARAMS` (JSON parameter overrides, normally set by
`flesh run --param` or `flesh launch`). See `docs/USER_GUIDE.md`.
