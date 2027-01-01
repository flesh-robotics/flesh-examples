# Flesh Examples

Example nodes and the ROS 2 acceptance benchmark for Flesh.

## Requirements

- Blood 0.0.28 on `PATH`
- Clang 16 or newer for the core shared-memory FFI shim
- The `flesh` CLI from `flesh-tools` installed on `PATH`
- The core Flesh checkout pinned as the `vendor/flesh` submodule

Clone with submodules, or initialize them after cloning:

```sh
git clone --recurse-submodules git@github.com:flesh-robotics/flesh-examples.git
git submodule update --init --recursive
```

The examples depend on `vendor/flesh` with workspace `.Path` dependencies,
so the checkout is portable and no machine-local paths need editing. The
submodule commit records the exact core revision used by these examples.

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

To launch these from any directory, or keep several workspaces loaded in the
same terminal, load this workspace for the current terminal with
`flesh workspace add .` (each terminal has its own workspace list).

See each example's README and the core repository's `docs/USER_GUIDE.md`.

## CI

`.github/workflows/ci.yml` installs Blood 0.0.28, builds `flesh-tools` and
runs `flesh check`, `flesh build`, the benchmark unit tests and a live
`talker_listener` introspection smoke test. Because the repositories are
private, set a repository secret `FLESH_REPO_TOKEN` (read access to
`flesh-robotics/flesh` and `flesh-robotics/flesh-tools`, or make the repos
public).

## Benchmark

```sh
(cd bench/acceptance && python3 run_acceptance.py --trials 1 --seconds 2)
```

The benchmark compares the Flesh workload against the ROS 2 Jazzy baseline;
see `bench/acceptance/README.md` and `bench/acceptance/RESULTS.md`.
