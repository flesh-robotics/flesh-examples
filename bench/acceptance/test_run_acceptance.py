import unittest
from run_acceptance import median, jitter, passes

class AggregationTests(unittest.TestCase):
    def test_median_uses_lower_median_index(self):
        self.assertEqual(median([1, 2, 3, 4]), 2)
        self.assertEqual(median([5]), 5)
    def test_jitter_is_max_consecutive_delta(self):
        self.assertEqual(jitter([10, 14, 12, 20]), 8)
        self.assertEqual(jitter([5]), 0)
    def test_pass_requires_zero_misses_and_better_jitter_and_tensor(self):
        flesh = {"misses": 0, "jitter": 100, "tensor_p99": 5000}
        ros_single = {"misses": 4, "jitter": 900, "tensor_p99": 9000}
        ros_multi = {"misses": 9, "jitter": 1500, "tensor_p99": 12000}
        self.assertTrue(passes(flesh, ros_single, ros_multi))
        self.assertFalse(passes({**flesh, "misses": 1}, ros_single, ros_multi))
        self.assertFalse(passes({**flesh, "jitter": 2000}, ros_single, ros_multi))
        self.assertFalse(passes({**flesh, "tensor_p99": 9999}, ros_single, ros_multi))
