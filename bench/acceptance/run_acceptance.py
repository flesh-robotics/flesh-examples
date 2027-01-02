#!/usr/bin/env python3
"""Acceptance orchestrator: Flesh benchmark workload vs ROS 2 Jazzy baseline.

Runs N trials on loopback. Each trial runs three pairs:
  1. Flesh (bench_flesh sender/receiver),
  2. ROS 2 Jazzy with SingleThreadedExecutor,
  3. ROS 2 Jazzy with MultiThreadedExecutor.
Writes bench/acceptance/RESULTS.md and exits 0 iff every pass rule holds.
"""

import argparse
import datetime
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROS_SETUP = "/opt/ros/jazzy/setup.bash"
ROS_NODE = os.path.join(SCRIPT_DIR, "ros2_baseline", "bench_node.py")

def _read_trim(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return None


def physical_core_count(sysfs_dir="/sys/devices/system/cpu", cpuinfo_path="/proc/cpuinfo"):
    """Count online physical cores, deduplicating SMT/hyperthread siblings."""
    cores = set()
    try:
        names = os.listdir(sysfs_dir)
    except OSError:
        names = []
    for name in names:
        if not name.startswith("cpu") or not name[3:].isdigit():
            continue
        topo = os.path.join(sysfs_dir, name, "topology")
        pkg = _read_trim(os.path.join(topo, "physical_package_id"))
        core = _read_trim(os.path.join(topo, "core_id"))
        if pkg is not None and core is not None:
            cores.add((pkg, core))
    if cores:
        return len(cores)
    try:
        with open(cpuinfo_path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return max(1, os.cpu_count() or 1)
    for block in text.split("\n\n"):
        fields = {}
        for line in block.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
        if "physical id" in fields and "core id" in fields:
            cores.add((fields["physical id"], fields["core id"]))
    if cores:
        return len(cores)
    return max(1, os.cpu_count() or 1)


def default_hogs(physical_cores):
    """Leave one full physical core of headroom for the critical thread."""
    return max(1, physical_cores - 1)


FLESH_RX_CONTROL = 17501
FLESH_RX_BULK = 17502
FLESH_TX_CONTROL = 17500
FLESH_TX_BULK = 17503


def median(xs):
    if not xs:
        return 0
    s = sorted(xs)
    return s[(len(s) - 1) // 2]


def jitter(samples):
    if len(samples) < 2:
        return 0
    worst = 0
    for a, b in zip(samples, samples[1:]):
        d = abs(b - a)
        if d > worst:
            worst = d
    return worst


def passes(flesh, ros_single, ros_multi):
    """Core pass rules on aggregated summary dicts.

    Keys: transport_misses, jitter, tensor_p99. Flesh must have zero transport
    deadline misses, lower critical jitter than both ROS 2 executor variants,
    and lower tensor p99 than both. Wakeup misses are diagnostic only.
    """
    return (
        flesh["transport_misses"] == 0
        and flesh["jitter"] < ros_single["jitter"]
        and flesh["jitter"] < ros_multi["jitter"]
        and flesh["tensor_p99"] < ros_single["tensor_p99"]
        and flesh["tensor_p99"] < ros_multi["tensor_p99"]
    )


DEFAULT_REGRESSION_LIMITS = {
    "max_transport_misses": 0,
    "min_critical_received": 1,
    "min_tensor_received": 1,
    "max_jitter_ns": 100_000_000,
    "max_tensor_p99_ns": 500_000_000,
}


def regression_failures(rx_json, tx_json, limits=None):
    """Return human-readable regression failures for one Flesh smoke trial.

    Thresholds are deliberately coarse absolute guardrails for CI; the full
    ROS 2 comparison still uses the per-trial pass rules in ``passes``.
    """
    cfg = dict(DEFAULT_REGRESSION_LIMITS)
    if limits:
        cfg.update(limits)
    failures = []
    crit = rx_json.get("critical", {}) if isinstance(rx_json, dict) else {}
    tensor = rx_json.get("tensor", {}) if isinstance(rx_json, dict) else {}
    tx_crit = tx_json.get("critical", {}) if isinstance(tx_json, dict) else {}
    tx_tensor = tx_json.get("tensor", {}) if isinstance(tx_json, dict) else {}
    misses = crit.get("transport_misses", None)
    if misses is None or misses > cfg["max_transport_misses"]:
        failures.append(
            "critical transport_misses %r > %r"
            % (misses, cfg["max_transport_misses"])
        )
    received = crit.get("received", 0)
    if received < cfg["min_critical_received"]:
        failures.append(
            "critical received %r < %r"
            % (received, cfg["min_critical_received"])
        )
    tensor_received = tensor.get("received", 0)
    if tensor_received < cfg["min_tensor_received"]:
        failures.append(
            "tensor received %r < %r"
            % (tensor_received, cfg["min_tensor_received"])
        )
    jitter = crit.get("jitter_ns", None)
    if jitter is None or jitter > cfg["max_jitter_ns"]:
        failures.append(
            "critical jitter_ns %r > %r" % (jitter, cfg["max_jitter_ns"])
        )
    tensor_p99 = tensor.get("p99_ns", None)
    if tensor_p99 is None or tensor_p99 > cfg["max_tensor_p99_ns"]:
        failures.append(
            "tensor p99_ns %r > %r" % (tensor_p99, cfg["max_tensor_p99_ns"])
        )
    if tx_crit.get("sent", 0) <= 0:
        failures.append("sender critical sent %r <= 0" % tx_crit.get("sent", 0))
    if tx_tensor.get("sent", 0) <= 0:
        failures.append("sender tensor sent %r <= 0" % tx_tensor.get("sent", 0))
    return failures


class Child:
    """A subprocess plus a /proc sampler for CPU time and peak RSS."""

    def __init__(self, cmd, json_path, cwd=None):
        self.json_path = json_path
        self.start = time.monotonic()
        self.proc = subprocess.Popen(
            cmd, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        self.cpu_ms = 0.0
        self.peak_rss_mib = 0.0
        self._stop = threading.Event()
        self._sampler = threading.Thread(target=self._sample, daemon=True)
        self._sampler.start()

    def _sample(self):
        clk = os.sysconf("SC_CLK_TCK")
        pid = self.proc.pid
        while not self._stop.is_set():
            try:
                with open("/proc/%d/stat" % pid, "r") as f:
                    stat = f.read()
                rp = stat.rfind(")")
                parts = stat[rp + 2:].split()
                utime = int(parts[11])
                stime = int(parts[12])
                ms = (utime + stime) * 1000.0 / clk
                if ms > self.cpu_ms:
                    self.cpu_ms = ms
            except (OSError, IndexError, ValueError):
                pass
            try:
                with open("/proc/%d/status" % pid, "r") as f:
                    for line in f:
                        if line.startswith("VmRSS:"):
                            rss = int(line.split()[1]) / 1024.0
                            if rss > self.peak_rss_mib:
                                self.peak_rss_mib = rss
                            break
            except (OSError, IndexError, ValueError):
                pass
            self._stop.wait(0.1)

    def wait(self):
        rc = self.proc.wait()
        self._stop.set()
        self._sampler.join(timeout=1.0)
        wall = time.monotonic() - self.start
        data = {}
        try:
            with open(self.json_path, "r") as f:
                data = json.load(f)
        except Exception:
            data = {}
        return {
            "rc": rc,
            "wall_s": wall,
            "cpu_ms": self.cpu_ms,
            "rss_mib": self.peak_rss_mib,
            "json": data,
        }


def run_pair(launch_rx, launch_tx, seconds, prefix, tmpdir):
    rx_path = os.path.join(tmpdir, prefix + "_rx.json")
    tx_path = os.path.join(tmpdir, prefix + "_tx.json")
    rx = Child(launch_rx(seconds + 1, rx_path), rx_path)
    time.sleep(0.5)
    tx = Child(launch_tx(seconds, tx_path), tx_path)
    tx_res = tx.wait()
    rx_res = rx.wait()
    return {"rx": rx_res, "tx": tx_res}


def flesh_launchers(bench_bin, hogs):
    def launch_rx(secs, path):
        return [
            bench_bin, "receiver",
            "--peer", "127.0.0.1",
            "--control-port", str(FLESH_RX_CONTROL),
            "--bulk-port", str(FLESH_RX_BULK),
            "--seconds", str(secs),
            "--json", path,
            "--hogs", str(hogs),
        ]

    def launch_tx(secs, path):
        return [
            bench_bin, "sender",
            "--peer", "127.0.0.1",
            "--control-port", str(FLESH_TX_CONTROL),
            "--bulk-port", str(FLESH_TX_BULK),
            "--seconds", str(secs),
            "--json", path,
        ]

    return launch_rx, launch_tx


def ros_launchers(executor, hogs):
    def cmd(role, secs, path, extra):
        args = [
            "python3", shlex.quote(ROS_NODE), role,
            "--seconds", str(secs),
            "--executor", executor,
            "--json", shlex.quote(path),
        ] + extra
        inner = "source %s && exec %s" % (shlex.quote(ROS_SETUP), " ".join(args))
        return ["bash", "-lc", inner]

    def launch_rx(secs, path):
        return cmd("receiver", secs, path, ["--hogs", str(hogs)])

    def launch_tx(secs, path):
        return cmd("sender", secs, path, [])

    return launch_rx, launch_tx


def run_trial(bench_bin, seconds, hogs, tmpdir):
    out = {}
    fl_rx, fl_tx = flesh_launchers(bench_bin, hogs)
    out["flesh"] = run_pair(fl_rx, fl_tx, seconds, "flesh", tmpdir)
    for variant in ("single", "multi"):
        r_rx, r_tx = ros_launchers(variant, hogs)
        out["ros_" + variant] = run_pair(
            r_rx, r_tx, seconds, "ros_" + variant, tmpdir
        )
    return out


def metric_list(trials, side, path):
    """Collect a nested JSON metric across trials for one side ('rx'/'tx')."""
    vals = []
    for t in trials:
        d = t[side]["json"]
        cur = d
        ok = True
        for key in path:
            if isinstance(cur, dict) and key in cur:
                cur = cur[key]
            else:
                ok = False
                break
        vals.append(cur if ok and isinstance(cur, (int, float)) else 0)
    return vals


def side_list(trials, side, key):
    return [t[side][key] for t in trials]


def summarize_stack(trials):
    """Median of every reported metric for one stack variant."""
    def med_metric(side, path):
        return median(metric_list(trials, side, path))

    def med_side(side, key):
        return median(side_list(trials, side, key))

    return {
        "crit_received": med_metric("rx", ["critical", "received"]),
        "crit_cycles": med_metric("rx", ["critical", "cycles"]),
        "crit_wake_misses": med_metric("rx", ["critical", "misses"]),
        "crit_delivery_misses": med_metric("rx", ["critical", "delivery_misses"]),
        "crit_udp_gaps": med_metric("rx", ["critical", "udp_gaps"]),
        "crit_rejected": med_metric("rx", ["critical", "rejected"]),
        "crit_transport_misses": med_metric("rx", ["critical", "transport_misses"]),
        "crit_jitter": med_metric("rx", ["critical", "jitter_ns"]),
        "crit_max_gap": med_metric("rx", ["critical", "max_gap_ns"]),
        "crit_p50": med_metric("rx", ["critical", "p50_ns"]),
        "crit_p99": med_metric("rx", ["critical", "p99_ns"]),
        "crit_worst": med_metric("rx", ["critical", "worst_ns"]),
        "tensor_received": med_metric("rx", ["tensor", "received"]),
        "tensor_bytes": med_metric("rx", ["tensor", "bytes"]),
        "tensor_p50": med_metric("rx", ["tensor", "p50_ns"]),
        "tensor_p99": med_metric("rx", ["tensor", "p99_ns"]),
        "tensor_worst": med_metric("rx", ["tensor", "worst_ns"]),
        "inference_processed": med_metric("rx", ["inference", "processed"]),
        "tx_crit_sent": med_metric("tx", ["critical", "sent"]),
        "tx_tensor_sent": med_metric("tx", ["tensor", "sent"]),
        "tx_cpu_ms": med_side("tx", "cpu_ms"),
        "rx_cpu_ms": med_side("rx", "cpu_ms"),
        "tx_rss_mib": med_side("tx", "rss_mib"),
        "rx_rss_mib": med_side("rx", "rss_mib"),
        "rx_wall_s": med_side("rx", "wall_s"),
    }


def tool_versions():
    blood = shutil.which("blood") or os.path.expanduser("~/.local/bin/blood")
    blood_ver = "unavailable"
    if os.path.exists(blood):
        try:
            blood_ver = subprocess.check_output(
                [blood, "--version"], stderr=subprocess.STDOUT, text=True
            ).strip()
        except Exception as exc:
            blood_ver = "error: %s" % exc
    ros_ver = "unavailable"
    try:
        ros_ver = subprocess.check_output(
            ["bash", "-lc", "source %s && ros2 --version" % shlex.quote(ROS_SETUP)],
            stderr=subprocess.STDOUT,
            text=True,
        ).strip()
    except Exception:
        # Jazzy's ros2 CLI has no --version flag; report the installed package versions.
        try:
            pkgs = subprocess.check_output(
                [
                    "dpkg-query", "-W", "-f=${Package} ${Version}\n",
                    "ros-jazzy-rclpy", "ros-jazzy-ros-base",
                ],
                text=True,
            ).strip()
            ros_ver = "Jazzy (" + ", ".join(pkgs.splitlines()) + ")"
        except Exception as exc:
            ros_ver = "error: %s" % exc
    return blood_ver, ros_ver


def cpu_model():
    try:
        with open("/proc/cpuinfo", "r") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"


def render_report(args, all_trials, summaries, pass_lines, all_ok, versions, seconds, hogs, physical_cores):
    blood_ver, ros_ver = versions
    today = datetime.date.today().isoformat()
    n = len(all_trials)
    lines = []
    lines.append("# Flesh acceptance results")
    lines.append("")
    lines.append("- Date: %s" % today)
    lines.append("- Trials: %d, run length: %d s per node (receiver runs %d s), receiver `--hogs %d`" % (n, seconds, seconds + 1, hogs))
    lines.append("- Machine: %s, %s physical cores, %s logical CPUs, loopback (`127.0.0.1`)" % (cpu_model(), physical_cores, os.cpu_count()))
    lines.append("- Blood: `%s`" % blood_ver)
    lines.append("- ROS 2: `%s`" % ros_ver)
    lines.append("- Workload: critical topic `bench_cmd` (256-byte pad, 100 Hz, 5 ms deadline) and tensor topic `bench_frame` (640x480 F32, 10 Hz, 5 ms fake inference)")
    lines.append("")
    lines.append("## Median values per stack and variant")
    lines.append("")
    lines.append("| Metric | Flesh | ROS 2 single | ROS 2 multi |")
    lines.append("| --- | ---: | ---: | ---: |")
    rows = [
        ("Critical received", "crit_received"),
        ("Critical cycles", "crit_cycles"),
        ("Critical wake misses", "crit_wake_misses"),
        ("Critical delivery misses", "crit_delivery_misses"),
        ("Critical UDP gaps", "crit_udp_gaps"),
        ("Critical rejected", "crit_rejected"),
        ("Critical transport misses", "crit_transport_misses"),
        ("Critical jitter ns", "crit_jitter"),
        ("Critical max gap ns", "crit_max_gap"),
        ("Critical p50 ns", "crit_p50"),
        ("Critical p99 ns", "crit_p99"),
        ("Critical worst ns", "crit_worst"),
        ("Tensor received", "tensor_received"),
        ("Tensor bytes", "tensor_bytes"),
        ("Tensor p50 ns", "tensor_p50"),
        ("Tensor p99 ns", "tensor_p99"),
        ("Tensor worst ns", "tensor_worst"),
        ("Inference processed", "inference_processed"),
        ("Sender critical sent", "tx_crit_sent"),
        ("Sender tensor sent", "tx_tensor_sent"),
        ("Sender CPU ms", "tx_cpu_ms"),
        ("Receiver CPU ms", "rx_cpu_ms"),
        ("Sender peak RSS MiB", "tx_rss_mib"),
        ("Receiver peak RSS MiB", "rx_rss_mib"),
        ("Receiver wall s", "rx_wall_s"),
    ]
    for label, key in rows:
        f = summaries["flesh"][key]
        s = summaries["ros_single"][key]
        m = summaries["ros_multi"][key]

        def fmt(v):
            if isinstance(v, float):
                return "%.1f" % v
            return str(v)

        lines.append("| %s | %s | %s | %s |" % (label, fmt(f), fmt(s), fmt(m)))
    lines.append("")
    lines.append("## Pass rules")
    lines.append("")
    for label, ok, detail in pass_lines:
        lines.append("- %s [%s] %s" % ("PASS" if ok else "FAIL", label, detail))
    lines.append("")
    lines.append("Overall: **%s**" % ("PASS" if all_ok else "FAIL"))
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("- Pass rule 1: Flesh critical transport misses == 0 in every trial (critical latency > 5 ms, UDP sequence gaps, or rejected frames).")
    lines.append("- Pass rule 2: median Flesh `critical.jitter_ns` is lower than the median for both ROS 2 single-executor and multi-executor runs.")
    lines.append("- Pass rule 3: median Flesh `tensor.p99_ns` is lower than the median tensor p99 for both ROS 2 executor variants.")
    lines.append("- Pass rule 4: every Flesh trial has `critical.received > 0` and `tensor.received > 0`.")
    lines.append("- CPU ms and peak RSS MiB are median per-trial `/proc` samples of each node side and have no pass rule.")
    lines.append("- Receiver hogs are `max(1, physical_cores - 1)`, leaving one physical core of headroom for the critical thread and inference worker.")
    lines.append("- Critical wake misses (`DeadlineTracker` after the benchmark critical thread wakes from sleep) are reported as a diagnostic metric, not a pass condition; they depend on host scheduler wakeup latency.")
    lines.append("- Two-host Ethernet/WiFi runs are not part of the automated pass rule; use the commands in `bench/acceptance/README.md`.")
    lines.append("")
    return "\n".join(lines)


def find_blood_bin():
    return shutil.which("blood") or os.path.expanduser("~/.local/bin/blood")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--trials", type=int, default=30)
    parser.add_argument("--seconds", type=int, default=5)
    parser.add_argument(
        "--flesh-bin",
        default=os.path.join(SCRIPT_DIR, "flesh_workload", "build", "bench_flesh"),
    )
    parser.add_argument("--out", default=os.path.join(SCRIPT_DIR, "RESULTS.md"))
    args = parser.parse_args()

    if args.trials < 1 or args.seconds < 1:
        print("trials and seconds must be >= 1", file=sys.stderr)
        return 2
    bench_bin = os.path.abspath(args.flesh_bin)
    if not os.path.exists(bench_bin):
        print("Flesh benchmark binary not found: %s" % bench_bin, file=sys.stderr)
        print(
            "Build it first from the repository root: flesh build bench/acceptance/flesh_workload",
            file=sys.stderr,
        )
        return 2

    physical_cores = physical_core_count()
    hogs = default_hogs(physical_cores)
    trials = []
    tmpdir = tempfile.mkdtemp(prefix="flesh_acceptance_")
    try:
        for i in range(args.trials):
            t = run_trial(bench_bin, args.seconds, hogs, tmpdir)
            trials.append(t)
            flesh_crit = t["flesh"]["rx"]["json"].get("critical", {})
            print(
                "trial %d/%d: flesh rx=%s transport=%s wake=%s tx=%s | ros single rx=%s | ros multi rx=%s"
                % (
                    i + 1,
                    args.trials,
                    flesh_crit.get("received"),
                    flesh_crit.get("transport_misses"),
                    flesh_crit.get("misses"),
                    t["flesh"]["tx"]["json"].get("critical", {}).get("sent"),
                    t["ros_single"]["rx"]["json"].get("critical", {}).get("received"),
                    t["ros_multi"]["rx"]["json"].get("critical", {}).get("received"),
                ),
                flush=True,
            )
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    by_stack = {
        "flesh": [t["flesh"] for t in trials],
        "ros_single": [t["ros_single"] for t in trials],
        "ros_multi": [t["ros_multi"] for t in trials],
    }
    summaries = {k: summarize_stack(v) for k, v in by_stack.items()}

    flesh_summary = {
        "transport_misses": summaries["flesh"]["crit_transport_misses"],
        "wake_misses": summaries["flesh"]["crit_wake_misses"],
        "jitter": summaries["flesh"]["crit_jitter"],
        "tensor_p99": summaries["flesh"]["tensor_p99"],
    }
    single_summary = {
        "transport_misses": summaries["ros_single"]["crit_transport_misses"],
        "jitter": summaries["ros_single"]["crit_jitter"],
        "tensor_p99": summaries["ros_single"]["tensor_p99"],
    }
    multi_summary = {
        "transport_misses": summaries["ros_multi"]["crit_transport_misses"],
        "jitter": summaries["ros_multi"]["crit_jitter"],
        "tensor_p99": summaries["ros_multi"]["tensor_p99"],
    }

    flesh_trials = by_stack["flesh"]
    rule1 = all(
        t["rx"]["json"].get("critical", {}).get("transport_misses", None) == 0
        for t in flesh_trials
    )
    max_transport_misses = max(
        (
            t["rx"]["json"].get("critical", {}).get("transport_misses", 0)
            for t in flesh_trials
        ),
        default=0,
    )
    max_wake_misses = max(
        (t["rx"]["json"].get("critical", {}).get("misses", 0) for t in flesh_trials),
        default=0,
    )
    rule2 = (
        flesh_summary["jitter"] < single_summary["jitter"]
        and flesh_summary["jitter"] < multi_summary["jitter"]
    )
    rule3 = (
        flesh_summary["tensor_p99"] < single_summary["tensor_p99"]
        and flesh_summary["tensor_p99"] < multi_summary["tensor_p99"]
    )
    rule4 = all(
        t["rx"]["json"].get("critical", {}).get("received", 0) > 0
        and t["rx"]["json"].get("tensor", {}).get("received", 0) > 0
        for t in flesh_trials
    )
    core_ok = passes(flesh_summary, single_summary, multi_summary)
    all_ok = rule1 and rule2 and rule3 and rule4 and core_ok

    pass_lines = [
        (
            "1",
            rule1 and flesh_summary["transport_misses"] == 0,
            "Flesh critical transport misses == 0 in every trial (max transport misses %d; max wake misses %d)"
            % (max_transport_misses, max_wake_misses),
        ),
        (
            "2",
            rule2,
            "median Flesh critical jitter %d ns < ROS 2 single %d ns and < ROS 2 multi %d ns"
            % (
                flesh_summary["jitter"],
                single_summary["jitter"],
                multi_summary["jitter"],
            ),
        ),
        (
            "3",
            rule3,
            "median Flesh tensor p99 %d ns < ROS 2 single %d ns and < ROS 2 multi %d ns"
            % (
                flesh_summary["tensor_p99"],
                single_summary["tensor_p99"],
                multi_summary["tensor_p99"],
            ),
        ),
        (
            "4",
            rule4,
            "Flesh critical received > 0 and tensor received > 0 in every trial",
        ),
    ]

    versions = tool_versions()
    report = render_report(
        args, trials, summaries, pass_lines, all_ok, versions, args.seconds, hogs, physical_cores
    )
    out_path = os.path.abspath(args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(report)

    print("")
    print(report)
    print("wrote %s" % out_path)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
