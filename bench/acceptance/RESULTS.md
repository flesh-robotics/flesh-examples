# Flesh acceptance results

- Date: 2027-01-01
- Trials: 30, run length: 5 s per node (receiver runs 6 s), receiver `--hogs 31`
- Machine: 13th Gen Intel(R) Core(TM) i9-13980HX, 32 logical CPUs, loopback (`127.0.0.1`)
- Blood: `blood 0.0.28 (#de7e0ab5, store vintage #b6a0044a)`
- ROS 2: `Jazzy (ros-jazzy-rclpy 7.1.12-1noble.20260912.162354, ros-jazzy-ros-base 0.11.0-1noble.20261006.035407)`
- Workload: critical topic `bench_cmd` (256-byte pad, 100 Hz, 5 ms deadline) and tensor topic `bench_frame` (640x480 F32, 10 Hz, 5 ms fake inference)

## Median values per stack and variant

| Metric | Flesh | ROS 2 single | ROS 2 multi |
| --- | ---: | ---: | ---: |
| Critical received | 495 | 263 | 199 |
| Critical cycles | 600 | 548 | 487 |
| Critical misses | 0 | 383 | 405 |
| Critical jitter ns | 1140820 | 94461248 | 150007430 |
| Critical max gap ns | 20222172 | 156824978 | 162148058 |
| Critical p50 ns | 25947 | 6311512 | 6132674 |
| Critical p99 ns | 844201 | 110487245 | 181370089 |
| Critical worst ns | 1342659 | 142843815 | 205687120 |
| Tensor received | 50 | 42 | 39 |
| Tensor bytes | 61440000 | 51609600 | 47923200 |
| Tensor p50 ns | 954733 | 27091266 | 24837033 |
| Tensor p99 ns | 16150103 | 168802956 | 167434634 |
| Tensor worst ns | 16150103 | 168802956 | 167434634 |
| Inference processed | 50 | 42 | 39 |
| Sender critical sent | 500 | 433 | 429 |
| Sender tensor sent | 50 | 49 | 50 |
| Sender CPU ms | 110.0 | 2120.0 | 2260.0 |
| Receiver CPU ms | 218250.0 | 5090.0 | 5690.0 |
| Sender peak RSS MiB | 3.7 | 77.7 | 118.6 |
| Receiver peak RSS MiB | 4.1 | 79.2 | 82.3 |
| Receiver wall s | 7.1 | 7.2 | 7.3 |

## Pass rules

- FAIL [1] Flesh critical misses == 0 in every trial (max misses 20)
- PASS [2] median Flesh critical jitter 1140820 ns < ROS 2 single 94461248 ns and < ROS 2 multi 150007430 ns
- PASS [3] median Flesh tensor p99 16150103 ns < ROS 2 single 168802956 ns and < ROS 2 multi 167434634 ns
- PASS [4] Flesh critical received > 0 and tensor received > 0 in every trial

Overall: **FAIL**

## Notes

- Pass rule 1: Flesh critical misses == 0 in every trial.
- Pass rule 2: median Flesh `critical.jitter_ns` is lower than the median for both ROS 2 single-executor and multi-executor runs.
- Pass rule 3: median Flesh `tensor.p99_ns` is lower than the median tensor p99 for both ROS 2 executor variants.
- Pass rule 4: every Flesh trial has `critical.received > 0` and `tensor.received > 0`.
- CPU ms and peak RSS MiB are median per-trial `/proc` samples of each node side and have no pass rule.
- Two-host Ethernet/WiFi runs are not part of the automated pass rule; use the commands in `bench/acceptance/README.md`.

## Environment note

This is the 30-trial run after the transport improvements (persistent bulk connections,
event-driven control/bulk-listener waits, writer publish-wakeup, discovery BYE). Rules 2-4
passed and the Flesh numbers improved substantially over the two earlier runs: median critical
misses 0 (was 3-5; max 20, was 41-97), median critical jitter 1.14 ms (was 4.3 ms), median
tensor p99 16.2 ms (was 51.3 ms), sender CPU 110 ms (was 510 ms), and 20/30 trials had zero
misses. Rule 1 still fails because 10/30 trials had 1-20 misses. A standalone 31-spinner probe
on this host without Flesh also misses occasionally, so the residual misses come from the
shared desktop's background CPU use and the benchmark's 5 ms inference burn eating into the
single spare core next to the 31 spinners, not from transport wakeups. A quiet host or robot
hardware is still needed to confirm rule 1.

Two-host Ethernet/WiFi and `tc netem` runs could not be executed in this environment (single
host, no root/CAP_NET_ADMIN, no second machine); the commands remain in
bench/acceptance/README.md.
