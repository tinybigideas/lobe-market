"""Frozen contract tests for route-matcher-guard."""

from __future__ import annotations

import unittest

from router import match_route

SAMPLE_ROUTES = [
    {"id": "r_home", "method": "GET", "pattern": "/", "priority": 10},
    {"id": "r_user", "method": "GET", "pattern": "/users/:id", "priority": 10},
    {"id": "r_create", "method": "POST", "pattern": "/users", "priority": 10},
]


class TestRouterContract(unittest.TestCase):
    def test_exact_root_match(self) -> None:
        res = match_route("GET", "/", SAMPLE_ROUTES)
        self.assertIsNotNone(res)
        assert res is not None
        self.assertEqual(res["id"], "r_home")
        self.assertEqual(res["params"], {})

    def test_param_extraction(self) -> None:
        res = match_route("GET", "/users/abc", SAMPLE_ROUTES)
        self.assertIsNotNone(res)
        assert res is not None
        self.assertEqual(res["id"], "r_user")
        self.assertEqual(res["params"], {"id": "abc"})

    def test_method_mismatch_returns_none(self) -> None:
        self.assertIsNone(match_route("DELETE", "/users/abc", SAMPLE_ROUTES))

    def test_deterministic_repeated_calls(self) -> None:
        first = match_route("GET", "/users/42", SAMPLE_ROUTES)
        second = match_route("GET", "/users/42", SAMPLE_ROUTES)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
