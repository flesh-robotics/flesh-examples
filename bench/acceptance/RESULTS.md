# Flesh acceptance results

- Date: 2027-01-01
- Trials: 30, run length: 5 s per node (receiver runs 6 s), receiver `--hogs 23`
- Machine: 13th Gen Intel(R) Core(TM) i9-13980HX, 24 physical cores, 32 logical CPUs, loopback (`127.0.0.1`)
- Blood: `blood 0.0.28 (#de7e0ab5, store vintage #b6a0044a)`
- ROS 2: `Jazzy (ros-jazzy-rclpy 7.1.12-1noble.20260912.162354, ros-jazzy-ros-base 0.11.0-1noble.20261006.035407)`
- Workload: critical topic `bench_cmd` (256-byte pad, 100 Hz, 5 ms deadline) and tensor topic `bench_frame` (640x480 F32, 10 Hz, 5 ms fake inference)

## Median values per stack and variant

| Metric | Flesh | ROS 2 single | ROS 2 multi |
| --- | ---: | ---: | ---: |
| Critical received | 500 | 466 | 73 |
| Critical cycles | 600 | 592 | 189 |
| Critical wake misses | 0 | 346 | 75 |
| Critical delivery misses | 0 | 14 | 140 |
| Critical UDP gaps | 0 | 0 | 0 |
| Critical rejected | 0 | 0 | 0 |
| Critical transport misses | 0 | 14 | 140 |
| Critical jitter ns | 288006 | 18082466 | 538419903 |
| Critical max gap ns | 10635776 | 65683864 | 693324183 |
| Critical p50 ns | 26230 | 5940607 | 58996418 |
| Critical p99 ns | 225183 | 13510469 | 703718369 |
| Critical worst ns | 386829 | 26735894 | 703718369 |
| Tensor received | 50 | 49 | 35 |
| Tensor bytes | 61440000 | 60211200 | 43008000 |
| Tensor p50 ns | 393875 | 4565499 | 50603833 |
| Tensor p99 ns | 6169072 | 48954532 | 985240375 |
| Tensor worst ns | 6169072 | 48954532 | 985240375 |
| Inference processed | 50 | 49 | 35 |
| Sender critical sent | 500 | 497 | 499 |
| Sender tensor sent | 50 | 49 | 50 |
| Sender CPU ms | 40.0 | 2240.0 | 2520.0 |
| Receiver CPU ms | 161270.0 | 4930.0 | 9310.0 |
| Sender peak RSS MiB | 8.5 | 75.6 | 114.2 |
| Receiver peak RSS MiB | 8.8 | 78.9 | 90.9 |
| Receiver wall s | 7.1 | 6.9 | 7.2 |

## Pass rules

- PASS [1] Flesh critical transport misses == 0 in every trial (max transport misses 0; max wake misses 0)
- PASS [2] median Flesh critical jitter 288006 ns < ROS 2 single 18082466 ns and < ROS 2 multi 538419903 ns
- PASS [3] median Flesh tensor p99 6169072 ns < ROS 2 single 48954532 ns and < ROS 2 multi 985240375 ns
- PASS [4] Flesh critical received > 0 and tensor received > 0 in every trial

Overall: **PASS**

## Notes

- Pass rule 1: Flesh critical transport misses == 0 in every trial (critical latency > 5 ms, UDP sequence gaps, or rejected frames).
- Pass rule 2: median Flesh `critical.jitter_ns` is lower than the median for both ROS 2 single-executor and multi-executor runs.
- Pass rule 3: median Flesh `tensor.p99_ns` is lower than the median tensor p99 for both ROS 2 executor variants.
- Pass rule 4: every Flesh trial has `critical.received > 0` and `tensor.received > 0`.
- CPU ms and peak RSS MiB are median per-trial `/proc` samples of each node side and have no pass rule.
- Receiver hogs are `max(1, physical_cores - 1)`, leaving one physical core of headroom for the critical thread and inference worker.
- Critical wake misses (`DeadlineTracker` after the benchmark critical thread wakes from sleep) are reported as a diagnostic metric, not a pass condition; they depend on host scheduler wakeup latency.
- Two-host Ethernet/WiFi runs are not part of the automated pass rule; use the commands in `bench/acceptance/README.md`.

## Environment note

Two-host Ethernet/WiFi and `tc netem` validation were also exercised with two Docker containers on a bridge network (see `bench/acceptance/README.md`). The baseline Flesh and ROS 2 runs passed cross-container; the full `delay 20ms 5ms loss 1% duplicate 0.1%` netem profile degraded TCP tensor throughput for both stacks. Real two-host radio/Ethernet hardware validation remains separate.
