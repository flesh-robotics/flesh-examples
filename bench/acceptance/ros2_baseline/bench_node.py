#!/usr/bin/env python3
"""ROS 2 Jazzy baseline for the Flesh benchmark workload.

Critical topic: /bench_cmd (geometry_msgs/TwistStamped) at 100 Hz.
Tensor topic:   /bench_frame (sensor_msgs/Image, 640x480 32FC1) at 10 Hz.
"""

import argparse
import json
import os
import subprocess
import sys
import threading
import time

import rclpy
from builtin_interfaces.msg import Time
from geometry_msgs.msg import TwistStamped
from rclpy.executors import MultiThreadedExecutor, SingleThreadedExecutor
from sensor_msgs.msg import Image


PERIOD_NS = 10_000_000
DEADLINE_NS = 5_000_000
IMAGE_WIDTH = 640
IMAGE_HEIGHT = 480
IMAGE_STEP = IMAGE_WIDTH * 4
IMAGE_BYTES = IMAGE_STEP * IMAGE_HEIGHT  # 1,228,800


def time_msg_from_ns(ns):
    msg = Time()
    msg.sec = int(ns // 1_000_000_000)
    msg.nanosec = int(ns % 1_000_000_000)
    return msg


def stamp_to_ns(stamp):
    return int(stamp.sec) * 1_000_000_000 + int(stamp.nanosec)


def percentile(samples, p):
    if not samples:
        return 0
    xs = sorted(samples)
    n = len(xs)
    idx = (n * p) // 100
    if idx >= n:
        idx = n - 1
    return int(xs[idx])


def jitter_of(samples):
    if len(samples) < 2:
        return 0
    worst = 0
    for a, b in zip(samples, samples[1:]):
        d = abs(a - b)
        if d > worst:
            worst = d
    return int(worst)


def worst_of(samples):
    return int(max(samples)) if samples else 0


def burn_ms(ms):
    end = time.perf_counter() + ms / 1000.0
    acc = 0
    while time.perf_counter() < end:
        for i in range(1000):
            acc ^= (i * 2654435761) & 0xFFFFFFFF
    return acc


HOG_CODE = (
    "import time\n"
    "end = time.monotonic() + %f\n"
    "acc = 0\n"
    "while time.monotonic() < end:\n"
    "    for i in range(1000):\n"
    "        acc ^= (i * 2654435761) & 0xFFFFFFFF\n"
)


def start_hogs(n, seconds):
    """Start N busy-spinner child processes.

    The benchmark envelope needs N workers that burn real CPU for the whole
    run. Python threads would contend for the interpreter GIL with the node's
    executor callbacks, so each hog is a separate Python process instead.
    """
    procs = []
    code = HOG_CODE % (seconds + 1.5)
    for _ in range(n):
        p = subprocess.Popen(
            [sys.executable, "-c", code],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        procs.append(p)
    return procs


def stop_hogs(procs):
    for p in procs:
        try:
            p.terminate()
        except Exception:
            pass
    for p in procs:
        try:
            p.wait(timeout=1.0)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass


class BenchNode:
    def __init__(self, role, executor_name):
        node_name = f"bench_{role}_{executor_name}_{os.getpid()}"
        self.node = rclpy.create_node(node_name)
        self.role = role
        self.executor_name = executor_name
        self.lock = threading.Lock()

        if role == "sender":
            self.cmd_pub = self.node.create_publisher(TwistStamped, "/bench_cmd", 10)
            self.img_pub = self.node.create_publisher(Image, "/bench_frame", 10)
            self.zero_data = bytes(IMAGE_BYTES)
            self.sent_cmd = 0
            self.sent_tensor = 0
            self.node.create_timer(0.01, self._send_cmd)
            self.node.create_timer(0.1, self._send_image)
        else:
            self.cmd_sub = self.node.create_subscription(
                TwistStamped, "/bench_cmd", self._on_cmd, 10
            )
            self.img_sub = self.node.create_subscription(
                Image, "/bench_frame", self._on_image, 10
            )
            self.has_cmd = False
            self.latest_stamp_ns = 0
            self.latest_arrival_ns = 0
            self.prev_arrival_ns = None
            self.t0_ns = None
            self.cycles = 0
            self.misses = 0
            self.delivery_misses = 0
            self.max_gap_ns = 0
            self.crit_latencies = []
            self.tensor_latencies = []
            self.processed = 0
            self.node.create_timer(0.01, self._critical_tick)

    def _send_cmd(self):
        now_ns = time.time_ns()
        msg = TwistStamped()
        msg.header.stamp = time_msg_from_ns(now_ns)
        msg.twist.linear.x = 0.5
        msg.twist.angular.z = 0.1
        self.cmd_pub.publish(msg)
        self.sent_cmd += 1

    def _send_image(self):
        now_ns = time.time_ns()
        msg = Image()
        msg.header.stamp = time_msg_from_ns(now_ns)
        msg.height = IMAGE_HEIGHT
        msg.width = IMAGE_WIDTH
        msg.encoding = "32FC1"
        msg.is_bigendian = 0
        msg.step = IMAGE_STEP
        msg.data = self.zero_data
        self.img_pub.publish(msg)
        self.sent_tensor += 1

    def _on_cmd(self, msg):
        arrival_ns = time.time_ns()
        stamp_ns = stamp_to_ns(msg.header.stamp)
        lat = arrival_ns - stamp_ns
        with self.lock:
            if lat > DEADLINE_NS:
                self.delivery_misses += 1
            self.has_cmd = True
            self.latest_stamp_ns = stamp_ns
            self.latest_arrival_ns = arrival_ns

    def _on_image(self, msg):
        now_ns = time.time_ns()
        stamp_ns = stamp_to_ns(msg.header.stamp)
        lat = now_ns - stamp_ns
        if lat < 0:
            lat = 0
        with self.lock:
            self.tensor_latencies.append(int(lat))
        burn_ms(5)
        with self.lock:
            self.processed += 1

    def _critical_tick(self):
        now_start = time.monotonic_ns()
        if self.t0_ns is None:
            self.t0_ns = now_start
        with self.lock:
            has = self.has_cmd
            self.has_cmd = False
            stamp_ns = self.latest_stamp_ns
            arrival_ns = self.latest_arrival_ns
        if has:
            take_ns = time.time_ns()
            lat = take_ns - stamp_ns
            if lat < 0:
                lat = 0
            self.crit_latencies.append(int(lat))
            if self.prev_arrival_ns is not None:
                gap = arrival_ns - self.prev_arrival_ns
                if gap < 0:
                    gap = 0
                if gap > self.max_gap_ns:
                    self.max_gap_ns = int(gap)
            self.prev_arrival_ns = arrival_ns
        end_ns = time.monotonic_ns()
        cycle = self.cycles
        self.cycles += 1
        deadline = self.t0_ns + cycle * PERIOD_NS + DEADLINE_NS
        if end_ns > deadline:
            self.misses += 1

    def sender_json(self, seconds):
        return {
            "role": "sender",
            "seconds": int(seconds),
            "critical": {"sent": int(self.sent_cmd)},
            "tensor": {
                "sent": int(self.sent_tensor),
                "dropped": 0,
                "bytes": int(self.sent_tensor * IMAGE_BYTES),
            },
        }

    def receiver_json(self, seconds):
        with self.lock:
            crit = list(self.crit_latencies)
            tensor = list(self.tensor_latencies)
            processed = self.processed
        crit_sorted_for_pct = list(crit)
        return {
            "role": "receiver",
            "seconds": int(seconds),
            "critical": {
                "received": len(crit),
                "cycles": int(self.cycles),
                "misses": int(self.misses),
                "delivery_misses": int(self.delivery_misses),
                "udp_gaps": 0,
                "rejected": 0,
                "transport_misses": int(self.delivery_misses),
                "jitter_ns": jitter_of(crit),
                "max_gap_ns": int(self.max_gap_ns),
                "p50_ns": percentile(crit_sorted_for_pct, 50),
                "p99_ns": percentile(crit_sorted_for_pct, 99),
                "worst_ns": worst_of(crit),
            },
            "tensor": {
                "received": len(tensor),
                "bytes": int(len(tensor) * IMAGE_BYTES),
                "p50_ns": percentile(tensor, 50),
                "p99_ns": percentile(tensor, 99),
                "worst_ns": worst_of(tensor),
            },
            "inference": {"processed": int(processed)},
        }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=["sender", "receiver"])
    parser.add_argument("--seconds", type=int, default=5)
    parser.add_argument("--json", required=True)
    parser.add_argument("--executor", choices=["single", "multi"], default="single")
    parser.add_argument("--hogs", type=int, default=0)
    args = parser.parse_args()

    rclpy.init()
    executor = None
    node = None
    hogs = []
    out = None
    try:
        bench = BenchNode(args.role, args.executor)
        node = bench.node
        if args.executor == "multi":
            executor = MultiThreadedExecutor()
        else:
            executor = SingleThreadedExecutor()
        executor.add_node(node)

        start = time.monotonic()
        end = start + args.seconds
        if args.hogs > 0:
            hogs = start_hogs(args.hogs, args.seconds)

        if args.executor == "multi":
            spin_thread = threading.Thread(target=executor.spin, daemon=True)
            spin_thread.start()
            while rclpy.ok() and time.monotonic() < end:
                time.sleep(0.002)
            executor.shutdown()
            spin_thread.join(timeout=1.0)
        else:
            while rclpy.ok() and time.monotonic() < end:
                executor.spin_once(timeout_sec=None)

        stop_hogs(hogs)

        if args.role == "sender":
            out = bench.sender_json(args.seconds)
        else:
            out = bench.receiver_json(args.seconds)
    finally:
        if executor is not None:
            try:
                executor.shutdown()
            except Exception:
                pass
        if node is not None:
            try:
                node.destroy_node()
            except Exception:
                pass
        try:
            rclpy.shutdown()
        except Exception:
            pass

    with open(args.json, "w", encoding="utf-8") as f:
        json.dump(out, f)
        f.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
