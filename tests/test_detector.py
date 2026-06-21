"""The detector flags faults and keeps false positives near the target rate."""

import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sentinel.detector import GaussianAnomalyDetector
from sentinel.sensors import sample_normal, normal_reading, fault_reading, features


class TestDetector(unittest.TestCase):
    def setUp(self):
        self.det = GaussianAnomalyDetector(contamination=0.01).fit(sample_normal(2000, seed=0))

    def test_false_positive_rate_is_low(self):
        rng = np.random.default_rng(99)
        healthy = [features(normal_reading(rng)) for _ in range(2000)]
        fp = np.mean([self.det.is_anomaly(x) for x in healthy])
        self.assertLess(fp, 0.03)

    def test_catches_faults(self):
        rng = np.random.default_rng(123)
        faults = [features(fault_reading(rng, severity=1.0)) for _ in range(500)]
        tp = np.mean([self.det.is_anomaly(x) for x in faults])
        self.assertGreater(tp, 0.95)

    def test_score_separation(self):
        self.assertLess(self.det.score([45.0, 0.30]), self.det.threshold_)
        self.assertGreater(self.det.score([62.0, 0.85]), self.det.threshold_)


if __name__ == "__main__":
    unittest.main()
