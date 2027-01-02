# Flesh Examples

Basic example nodes (`talker_listener`, `add_two_ints`, and `fibonacci_action`) and the ROS 2 acceptance benchmark for Flesh.

The ecosystem meta-repository `flesh-robotics/flesh` lists all repositories in
`flesh.repos` and checks out and builds core, tools, messages, and examples
together with `build_all.sh`.

## Requirements

- Blood 0.0.28 on `PATH`
- Clang 16 or newer for the core shared-memory FFI shim
- The `flesh` CLI from `flesh-tools` installed on `PATH`
- A separate checkout of the core Flesh repository, loaded with
  `flesh workspace add`
- A separate checkout of `flesh-msgs` (the `talker_listener` example uses
  `std_msgs.String`), loaded with `flesh workspace add`

The examples depend on the core `flesh` package and (for `talker_listener`)
the `std_msgs` package by name; no vendor copy is needed. Check out
`flesh-core` and `flesh-msgs` separately (for example as siblings
`../flesh-core` and `../flesh-msgs`) and load them into each terminal before
building or running:

```sh
flesh workspace add ../flesh-core
flesh workspace add ../flesh-msgs
```

Loaded workspaces act as underlays: packages in the target workspace win
name collisions, active workspaces supply missing dependencies by package
name, and underlay checkouts are never modified. Each terminal keeps its own
active workspace list.

## Build

From this repository root, with the core and `flesh-msgs` workspaces loaded in
the same terminal:

```sh
flesh workspace add ../flesh-core
flesh workspace add ../flesh-msgs
flesh build
```

This regenerates message code into each package's `build/generated/`
and builds the basic examples plus the benchmark workload:

| Entry | Output |
| --- | --- |
| `add_two_ints.server.main` | `examples/add_two_ints/build/server` |
| `add_two_ints.client.main` | `examples/add_two_ints/build/client` |
| `talker_listener.listener.main` | `examples/talker_listener/build/listener` |
| `talker_listener.talker.main` | `examples/talker_listener/build/talker` |
| `fibonacci_action.server.main` | `examples/fibonacci_action/build/server` |
| `fibonacci_action.client.main` | `examples/fibonacci_action/build/client` |
| `bench_flesh.main` | `bench/acceptance/flesh_workload/build/bench_flesh` |

Run one example with the `flesh` CLI (ROS 2-style package/node syntax):

```sh
flesh run talker_listener listener
flesh run --param rate_hz=10 talker_listener talker
```

Or launch a multi-node YAML file and inspect live node parameters:

```sh
flesh launch list talker_listener
flesh launch talker_listener talker_listener --arg rate_hz=10
# in another terminal while it runs:
flesh param get talker rate_hz
flesh param set talker rate_hz 10
flesh param list talker
flesh param dump talker
```

Run the request/reply service example and inspect it with the CLI:

```sh
./examples/add_two_ints/build/server
./examples/add_two_ints/build/client
flesh service list
flesh service type add_two_ints
flesh service call add_two_ints add_two_ints.AddTwoInts '{"a": 4, "b": 6}'
```

Run the basic action example and inspect/stream feedback with the CLI:

```sh
./examples/fibonacci_action/build/server
./examples/fibonacci_action/build/client   # default goal n=6
flesh run fibonacci_action client --param n=10   # parameterized goal (also accepted before package)
flesh action list
flesh action info fibonacci
flesh action call fibonacci fibonacci_action.Fibonacci '{"order": 8}'
```

Launch files live in each package's `launch/*.yaml` directory. Launch
arguments (`--arg name=value`) substitute `${name}` placeholders in node
arguments, env values and string parameters. Nodes declare typed parameters
with defaults and can override them from launch `params` or `flesh run
--param`; the talker example declares `rate_hz`.

To launch these from any directory, or keep several workspaces loaded in the
same terminal, also load this workspace for the current terminal with
`flesh workspace add .` (commands run from this repository already use the
current workspace as the target and the active `flesh` and `flesh-msgs`
workspaces as underlays). Each terminal has its own workspace list.

See each example's README, the core repository's
`docs/USER_GUIDE.md`/`docs/ARCHITECTURE.md`, and the `flesh` CLI reference in
`flesh-tools/docs/CLI_REFERENCE.md`.

## CI

`.github/workflows/ci.yml` installs Blood 0.0.28, checks out the core `flesh`
repository, `flesh-tools` and `flesh-msgs`, loads the underlay workspaces
with `flesh workspace add`, and runs `flesh check`, `flesh build`, the
benchmark unit tests, a benchmark regression smoke check, a live
`talker_listener` introspection smoke test, a `flesh launch`/`flesh param`
smoke test (including live `param set`), and an `add_two_ints` service
client/CLI smoke test. If `flesh-core`, `flesh-tools` and `flesh-msgs` are
public, no token secret is needed. For private dependency repos, set a
repository secret `FLESH_REPO_TOKEN` in `flesh-examples` with read access to
`flesh-robotics/flesh-core`, `flesh-robotics/flesh-tools` and
`flesh-robotics/flesh-msgs`. A fine-grained PAT needs **Repository access**
to all three repos and **Contents: Read-only** (with its implicit Metadata
read). The workflow checks access before checkout and reports the exact
repository if neither public access nor the token works.

## Benchmark

```sh
(cd bench/acceptance && python3 run_acceptance.py --trials 1 --seconds 2)
```

The benchmark compares the Flesh workload against the ROS 2 Jazzy baseline;
see `bench/acceptance/README.md` and `bench/acceptance/RESULTS.md`.
