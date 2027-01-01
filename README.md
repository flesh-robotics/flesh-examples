# Flesh Examples

Example nodes and the ROS 2 acceptance benchmark for Flesh.

## Requirements

- Blood 0.0.28 on `PATH`
- Core Flesh checkout (default dependency path:
  `file:///home/miguel/flesh`; edit `package.blood` if cloned elsewhere)
- The `flesh` CLI from `flesh-tools` installed on `PATH`

## Build

From this repository root:

```sh
flesh build
```

This regenerates Pulse message code into each package's `build/generated/`
and builds:

| Entry | Output |
| --- | --- |
| `minimal_node.main` | `examples/minimal_node/build/minimal_node` |
| `talker_listener.listener.main` | `examples/talker_listener/build/listener` |
| `talker_listener.talker.main` | `examples/talker_listener/build/talker` |
| `two_robot.main` | `examples/two_robot/build/two_robot` |
| `bench_flesh.main` | `bench/acceptance/flesh_workload/build/bench_flesh` |

Run one example with the `flesh` CLI (ROS 2-style package/node syntax):

```sh
flesh run talker_listener listener
flesh run talker_listener talker
```

See each example's README and the core repository's `docs/USER_GUIDE.md`.

## Benchmark

```sh
(cd bench/acceptance && python3 run_acceptance.py --trials 1 --seconds 2)
```

The benchmark compares the Flesh workload against the ROS 2 Jazzy baseline;
see `bench/acceptance/README.md` and `bench/acceptance/RESULTS.md`.
