import os
import tempfile
import unittest
from pathlib import Path

from run_acceptance import (
    median,
    jitter,
    passes,
    physical_core_count,
    default_hogs,
    summarize_stack,
)

class AggregationTests(unittest.TestCase):
    def test_median_uses_lower_median_index(self):
        self.assertEqual(median([1, 2, 3, 4]), 2)
        self.assertEqual(median([5]), 5)
    def test_jitter_is_max_consecutive_delta(self):
        self.assertEqual(jitter([10, 14, 12, 20]), 8)
        self.assertEqual(jitter([5]), 0)
    def test_pass_requires_zero_transport_misses_and_better_jitter_and_tensor(self):
        flesh = {"transport_misses": 0, "wake_misses": 99, "jitter": 100, "tensor_p99": 5000}
        ros_single = {"transport_misses": 0, "jitter": 900, "tensor_p99": 9000}
        ros_multi = {"transport_misses": 0, "jitter": 1500, "tensor_p99": 12000}
        self.assertTrue(passes(flesh, ros_single, ros_multi))
        self.assertFalse(passes({**flesh, "transport_misses": 1}, ros_single, ros_multi))
        self.assertFalse(passes({**flesh, "jitter": 2000}, ros_single, ros_multi))
        self.assertFalse(passes({**flesh, "tensor_p99": 9999}, ros_single, ros_multi))

    def test_summarize_stack_separates_wake_and_transport_misses(self):
        def side(misses, delivery, gaps, rejected):
            critical = {
                "misses": misses,
                "delivery_misses": delivery,
                "udp_gaps": gaps,
                "rejected": rejected,
                "transport_misses": delivery + gaps + rejected,
            }
            return {
                "rx": {"json": {"critical": critical}, "cpu_ms": 0, "rss_mib": 0, "wall_s": 1},
                "tx": {"json": {}, "cpu_ms": 0, "rss_mib": 0, "wall_s": 1},
            }

        summary = summarize_stack([side(7, 2, 3, 1)])
        self.assertEqual(summary["crit_wake_misses"], 7)
        self.assertEqual(summary["crit_delivery_misses"], 2)
        self.assertEqual(summary["crit_udp_gaps"], 3)
        self.assertEqual(summary["crit_rejected"], 1)
        self.assertEqual(summary["crit_transport_misses"], 6)


class HogCountTests(unittest.TestCase):
    def test_physical_core_count_deduplicates_smt_siblings(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for cpu, pkg, core in (
                (0, "0", "0"),
                (1, "0", "0"),
                (2, "0", "1"),
                (3, "1", "1"),
            ):
                topo = root / f"cpu{cpu}" / "topology"
                topo.mkdir(parents=True)
                (topo / "physical_package_id").write_text(pkg + "\n")
                (topo / "core_id").write_text(core + "\n")
            (root / "cpuonline").mkdir()
            self.assertEqual(
                physical_core_count(str(root), os.path.join(td, "missing-cpuinfo")),
                3,
            )

    def test_physical_core_count_falls_back_to_cpuinfo(self):
        with tempfile.TemporaryDirectory() as td:
            cpuinfo = Path(td) / "cpuinfo"
            cpuinfo.write_text(
                "processor\t: 0\nphysical id\t: 0\ncore id\t: 0\n\n"
                "processor\t: 1\nphysical id\t: 0\ncore id\t: 0\n\n"
                "processor\t: 2\nphysical id\t: 0\ncore id\t: 1\n\n"
            )
            self.assertEqual(
                physical_core_count(os.path.join(td, "missing-sysfs"), str(cpuinfo)),
                2,
            )

    def test_default_hogs_leaves_one_physical_core(self):
        self.assertEqual(default_hogs(24), 23)
        self.assertEqual(default_hogs(1), 1)
