"""Frozen contract tests for pricing-guard domain."""

from __future__ import annotations

import itertools
import math
import unittest

from pricing import FLOOR_HOURLY_RATE, quote_job


class PricingContractTests(unittest.TestCase):
    def _sample(self, **overrides: object) -> dict:
        base = {
            "base_hours": 10.0,
            "complexity": 3,
            "urgency": "standard",
            "repeat_client": False,
            "scope_clarity": 0.75,
        }
        base.update(overrides)
        return base

    def test_floor_rate_respected(self) -> None:
        for hours in (1.0, 4.5, 12.0, 35.0):
            q = quote_job(self._sample(base_hours=hours, complexity=1, repeat_client=True, scope_clarity=1.0))
            self.assertTrue(math.isfinite(q))
            self.assertGreaterEqual(q, round(hours * FLOOR_HOURLY_RATE, 2))

    def test_monotonic_in_hours(self) -> None:
        q_small = quote_job(self._sample(base_hours=5.0))
        q_large = quote_job(self._sample(base_hours=15.0))
        self.assertGreater(q_large, q_small)

    def test_monotonic_in_complexity(self) -> None:
        quotes = [quote_job(self._sample(complexity=c)) for c in (1, 2, 3, 4, 5)]
        for prev, nxt in itertools.pairwise(quotes):
            self.assertGreaterEqual(nxt, prev)

    def test_urgency_ordering(self) -> None:
        q_std = quote_job(self._sample(urgency="standard"))
        q_rush = quote_job(self._sample(urgency="rush"))
        q_emg = quote_job(self._sample(urgency="emergency"))
        self.assertGreaterEqual(q_rush, q_std)
        self.assertGreaterEqual(q_emg, q_rush)

    def test_low_clarity_not_cheaper_than_high_clarity(self) -> None:
        q_clear = quote_job(self._sample(scope_clarity=0.95))
        q_fuzzy = quote_job(self._sample(scope_clarity=0.3))
        self.assertGreaterEqual(q_fuzzy, q_clear)

    def test_deterministic_output(self) -> None:
        job = self._sample(base_hours=7.5, complexity=4, urgency="rush", scope_clarity=0.45)
        self.assertEqual(quote_job(job), quote_job(job))


if __name__ == "__main__":
    unittest.main()
