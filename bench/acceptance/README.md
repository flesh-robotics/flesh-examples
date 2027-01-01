# Acceptance benchmark

This directory compares the Flesh workload (`flesh_workload/`) with an
equivalent ROS 2 Jazzy baseline (`ros2_baseline/bench_node.py`).

Both stacks run the same fixed scenario:

- critical topic `bench_cmd` / `/bench_cmd`: 100 Hz, 5 ms deadline
  (`BenchCmd { seq: u64, pad: Vec<u8> }` with a 256-byte pad for Flesh;
  `geometry_msgs/msg/TwistStamped` for ROS 2)
- tensor topic `bench_frame` / `/bench_frame`: 10 Hz, 640x480 F32
  (1,228,800 bytes), 5 ms of fake inference per newest frame on a
  non-critical worker
- receivers run `--hogs N` busy-spinner workers for the whole run; the
  orchestrator passes `max(1, physical_cores - 1)` so one full physical core
  stays free for the critical thread and inference worker (this accounts for
  SMT/hybrid CPUs where `cpu_count - 1` would leave no physical core idle)

## Automated run

```sh
cd bench/acceptance
python3 -m unittest test_run_acceptance.py      # aggregator unit tests
python3 run_acceptance.py --trials 30 --seconds 5
```

`run_acceptance.py` builds nothing: build the Flesh binary first (or pass
`--flesh-bin PATH`):

```sh
flesh build bench/acceptance/flesh_workload
```

Each trial runs three pairs on loopback (`127.0.0.1`), one after another:
Flesh, ROS 2 with `SingleThreadedExecutor`, ROS 2 with
`MultiThreadedExecutor`. It samples `/proc/<pid>/stat` and
`/proc/<pid>/status` every 100 ms for CPU ms and peak RSS MiB, aggregates
per-trial values by the lower median, writes `bench/acceptance/RESULTS.md`,
prints the report, and exits 0 iff all pass rules hold:

1. Flesh critical transport misses == 0 in every trial (critical receive latency > 5 ms, UDP sequence gaps, or rejected frames)
2. median Flesh `critical.jitter_ns` < median ROS 2 `jitter_ns` (single and multi)
3. median Flesh `tensor.p99_ns` < median ROS 2 `tensor.p99_ns` (single and multi)
4. Flesh `critical.received > 0` and `tensor.received > 0` in every trial

Critical loop wake misses (`DeadlineTracker` after the benchmark critical thread
wakes from sleep) are reported as a diagnostic metric, not a pass condition;
they depend on host scheduler wakeup latency.

CPU ms and peak RSS MiB are reported without a pass rule. Two-host
Ethernet/WiFi runs are not part of the automated pass rule.

## Ports

| Stack | Role | Control (UDP) | Bulk (TCP) |
| --- | --- | ---: | ---: |
| Flesh benchmark | sender | 17500 | 17503 |
| Flesh benchmark | receiver | 17501 | 17502 |
| Flesh `two_robot` demo | robot-a | 17460 | 17463 |
| Flesh `two_robot` demo | robot-b | 17461 | 17462 |
| Flesh discovery (when enabled) | both | 7401 (group 239.255.77.77) | - |

Peer ports use the fixed pairing rule: the sender (robot 1) assumes the
receiver at `control_port + 1`, `bulk_port - 1`; the receiver (robot 2)
assumes the sender at `control_port - 1`, `bulk_port + 1`.

ROS 2 Jazzy uses DDS for discovery and data: allow UDP multicast to
`224.0.0.0/4` (Fast DDS domain 0 discovery uses multicast UDP 7400 by
default) and the ephemeral unicast ports the DDS implementation opens. On a
single host Fast DDS also uses shared memory.

## Loopback commands

Flesh (from `bench/acceptance`):

```sh
HOGS=$(python3 -c 'from run_acceptance import physical_core_count, default_hogs; print(default_hogs(physical_core_count()))')
./flesh_workload/build/bench_flesh receiver \
    --peer 127.0.0.1 --control-port 17501 --bulk-port 17502 \
    --seconds 6 --json /tmp/flesh_rx.json --hogs "$HOGS" &
R=$!
sleep 0.5
./flesh_workload/build/bench_flesh sender \
    --peer 127.0.0.1 --control-port 17500 --bulk-port 17503 \
    --seconds 5 --json /tmp/flesh_tx.json
wait "$R"
```

ROS 2 single executor (repeat with `--executor multi`):

```sh
HOGS=$(python3 -c 'from run_acceptance import physical_core_count, default_hogs; print(default_hogs(physical_core_count()))')
bash -lc 'source /opt/ros/jazzy/setup.bash && exec python3 ros2_baseline/bench_node.py receiver --seconds 6 --executor single --json /tmp/ros_rx.json --hogs '"$HOGS" &
R=$!
sleep 0.5
bash -lc 'source /opt/ros/jazzy/setup.bash && exec python3 ros2_baseline/bench_node.py sender --seconds 5 --executor single --json /tmp/ros_tx.json'
wait "$R"
```

## Two-host Ethernet run

Run the receiver on host B and the sender on host A. Open the receiver's
inbound ports: UDP control 17501 and TCP bulk 17502 (plus the sender's UDP
17500 and TCP 17503 for the return path).

Flesh, on host B (receiver):

```sh
./flesh_workload/build/bench_flesh receiver \
    --peer <A-IP> --control-port 17501 --bulk-port 17502 \
    --seconds 30 --json rx.json --hogs "$(nproc)"
```

Flesh, on host A (sender):

```sh
./flesh_workload/build/bench_flesh sender \
    --peer <B-IP> --control-port 17500 --bulk-port 17503 \
    --seconds 30 --json tx.json
```

ROS 2, on both hosts use the same `ROS_DOMAIN_ID` (for example 42) and
source Jazzy; on host B:

```sh
export ROS_DOMAIN_ID=42
bash -lc 'source /opt/ros/jazzy/setup.bash && exec python3 ros2_baseline/bench_node.py receiver --seconds 30 --executor single --json rx.json --hogs '"$(nproc)"
```

On host A:

```sh
export ROS_DOMAIN_ID=42
bash -lc 'source /opt/ros/jazzy/setup.bash && exec python3 ros2_baseline/bench_node.py sender --seconds 30 --executor single --json tx.json'
```

`ROS_DOMAIN_ID` isolates discovery on a shared network; both hosts must use
the same value (`ROS_LOCALHOST_ONLY=0` is the default). If multicast is
blocked, configure Fast DDS with a static peer list (or run the Flesh stack,
which has its `--peer` static fallback and beacon discovery).

## WiFi run and `tc netem` impairments

Use the same two-host commands over the WiFi interface. For a repeatable
jitter/loss condition, apply `netem` on the sender's egress (replace `wlan0`):

```sh
sudo tc qdisc add dev wlan0 root netem delay 20ms 5ms loss 1% duplicate 0.1%
# run the two-host commands above
sudo tc qdisc del dev wlan0 root
```

For asymmetric conditions apply a second rule to the receiver's egress. The
Flesh wire checksum rejects corrupted/lost frames as rejects or sequence
gaps; the latest-wins slots and staging queue never block the critical
thread. ROS 2 reliable QoS keeps retrying under loss, so expect its latency
to rise accordingly.
