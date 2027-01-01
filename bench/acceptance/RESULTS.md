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
| Critical received | 499 | 407 | 75 |
| Critical cycles | 600 | 558 | 195 |
| Critical misses | 0 | 449 | 78 |
| Critical jitter ns | 627113 | 36627915 | 521709044 |
| Critical max gap ns | 20007943 | 72556797 | 667266806 |
| Critical p50 ns | 38600 | 4730850 | 76220600 |
| Critical p99 ns | 610881 | 38394177 | 641533445 |
| Critical worst ns | 950160 | 43929525 | 641533445 |
| Tensor received | 50 | 49 | 38 |
| Tensor bytes | 61440000 | 60211200 | 46694400 |
| Tensor p50 ns | 775328 | 8579687 | 64894989 |
| Tensor p99 ns | 26220257 | 60324055 | 969683223 |
| Tensor worst ns | 26220257 | 60324055 | 969683223 |
| Inference processed | 50 | 49 | 38 |
| Sender critical sent | 500 | 478 | 484 |
| Sender tensor sent | 50 | 49 | 50 |
| Sender CPU ms | 150.0 | 3290.0 | 4000.0 |
| Receiver CPU ms | 161350.0 | 6230.0 | 9430.0 |
| Sender peak RSS MiB | 8.4 | 77.5 | 118.4 |
| Receiver peak RSS MiB | 8.7 | 79.0 | 92.5 |
| Receiver wall s | 7.1 | 7.0 | 7.2 |

## Pass rules

- FAIL [1] Flesh critical misses == 0 in every trial (max misses 1)
- PASS [2] median Flesh critical jitter 627113 ns < ROS 2 single 36627915 ns and < ROS 2 multi 521709044 ns
- PASS [3] median Flesh tensor p99 26220257 ns < ROS 2 single 60324055 ns and < ROS 2 multi 969683223 ns
- PASS [4] Flesh critical received > 0 and tensor received > 0 in every trial

Overall: **FAIL**

## Notes

- Pass rule 1: Flesh critical misses == 0 in every trial.
- Pass rule 2: median Flesh `critical.jitter_ns` is lower than the median for both ROS 2 single-executor and multi-executor runs.
- Pass rule 3: median Flesh `tensor.p99_ns` is lower than the median tensor p99 for both ROS 2 executor variants.
- Pass rule 4: every Flesh trial has `critical.received > 0` and `tensor.received > 0`.
- CPU ms and peak RSS MiB are median per-trial `/proc` samples of each node side and have no pass rule.
- Receiver hogs are `max(1, physical_cores - 1)`, leaving one physical core of headroom for the critical thread and inference worker.
- Two-host Ethernet/WiFi runs are not part of the automated pass rule; use the commands in `bench/acceptance/README.md`.

## Environment note

This report uses the physical-core envelope: receiver `--hogs max(1, physical_cores - 1)` = 23 hogs on this 24-physical-core, 32-logical-CPU host, leaving one physical core of headroom. Rules 2-4 pass; rule 1 still observed rare single-tick wakeup misses in 4/30 trials. A separate Flesh-only 30-trial run with the same 23-hog envelope was 30/30 zero-miss, and the diagnostic build attributed misses to the critical thread waking after its 5 ms deadline (`miss_wake`, not `take`/delivery). Two-host Ethernet/WiFi and `tc netem` validation still require a second host/root.
