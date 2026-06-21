"""AI anomaly detection for the telemetry stream.

Author: HAMAILI Ahmed-Imad

The detector learns a healthy operating baseline from temperature and vibration
readings. Runtime points are scored with squared Mahalanobis distance, which
measures how far the full sensor vector is from the learned normal distribution.

This is intentionally explainable: the gateway can display the score, the
learned threshold and the final normal/anomaly decision for every MQTT reading.
"""

import numpy as np


class GaussianAnomalyDetector:
    """Multivariate Gaussian detector used by the AI gateway."""

    def __init__(self, contamination=0.01):
        self.contamination = contamination

    def fit(self, X):
        """Fit the healthy baseline and learn the anomaly threshold."""

        X = np.asarray(X, dtype=np.float64)
        self.mean_ = X.mean(axis=0)
        cov = np.atleast_2d(np.cov(X, rowvar=False))
        cov += 1e-6 * np.eye(cov.shape[0])  # Keeps the covariance matrix invertible.
        self.cov_inv_ = np.linalg.inv(cov)
        scores = self._scores(X)
        self.threshold_ = float(np.quantile(scores, 1.0 - self.contamination))
        return self

    def _scores(self, X):
        """Return squared Mahalanobis distances for a batch of points."""

        d = X - self.mean_
        return np.einsum("ij,jk,ik->i", d, self.cov_inv_, d)

    def score(self, x):
        """Return the anomaly score for one telemetry vector."""

        return float(self._scores(np.atleast_2d(np.asarray(x, dtype=np.float64)))[0])

    def is_anomaly(self, x):
        """Return True when the score crosses the learned threshold."""

        return self.score(x) > self.threshold_
