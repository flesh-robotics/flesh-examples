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
| Critical received | 499 | 412 | 72 |
| Critical cycles | 600 | 559 | 221 |
| Critical wake misses | 0 | 453 | 76 |
| Critical delivery misses | 0 | 86 | 133 |
| Critical UDP gaps | 0 | 0 | 0 |
| Critical rejected | 0 | 0 | 0 |
| Critical transport misses | 0 | 86 | 133 |
| Critical jitter ns | 463111 | 35619325 | 596503859 |
| Critical max gap ns | 12850931 | 71814370 | 600667756 |
| Critical p50 ns | 39446 | 5243488 | 80656508 |
| Critical p99 ns | 565610 | 38296255 | 691042467 |
| Critical worst ns | 736055 | 44897986 | 691042467 |
| Tensor received | 50 | 49 | 36 |
| Tensor bytes | 61440000 | 60211200 | 44236800 |
| Tensor p50 ns | 705058 | 8041133 | 60300080 |
| Tensor p99 ns | 25867068 | 59804715 | 927243679 |
| Tensor worst ns | 25867068 | 59804715 | 927243679 |
| Inference processed | 50 | 49 | 36 |
| Sender critical sent | 500 | 480 | 486 |
| Sender tensor sent | 50 | 49 | 50 |
| Sender CPU ms | 150.0 | 3180.0 | 3760.0 |
| Receiver CPU ms | 161360.0 | 6260.0 | 9200.0 |
| Sender peak RSS MiB | 8.5 | 77.5 | 116.5 |
| Receiver peak RSS MiB | 8.9 | 79.1 | 90.9 |
| Receiver wall s | 7.1 | 7.1 | 7.2 |

## Pass rules

- PASS [1] Flesh critical transport misses == 0 in every trial (max transport misses 0; max wake misses 1)
- PASS [2] median Flesh critical jitter 463111 ns < ROS 2 single 35619325 ns and < ROS 2 multi 596503859 ns
- PASS [3] median Flesh tensor p99 25867068 ns < ROS 2 single 59804715 ns and < ROS 2 multi 927243679 ns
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
