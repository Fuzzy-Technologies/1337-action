# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Protect the Code Pulse contract across both quality source versions."""

import json
import os
import unittest
from unittest.mock import patch

from quality_action import ACTION_VERSION, _Summary
from quality_sarif import BuildSarif


def _Issue(rule: str, **fields: object) -> dict:
    """Supply approved location metadata for one extended rule."""

    return {
        "path": "demo.py", "line": 2, "rule": rule, "value": None,
        "related": None, "related_line": None, **fields,
    }


def _Report(*issues: dict) -> dict:
    """Build a minimal structured report for serialization."""

    return {
        "status": "fail" if issues else "pass",
        "python": {"checked": 1, "issues": []},
        "markdown": {"checked": 0, "issues": []},
        "license": {"status": "not_assessed", "reason": "pyproject-absent"},
        "pulse": {"checked": 1, "max_complexity": 10, "issues": list(issues)},
    }


class PulseTests(unittest.TestCase):
    """Ensure findings cannot inject arbitrary message or source content."""

    def test_RejectsInvalidMetadata(self):
        """Forbid unexpected fields, invalid scores and out-of-scope locations."""

        for issue in [
            _Issue("possible-secret", message="must never be copied"),
            _Issue("possible-secret", value="raw data"),
            _Issue("possible-secret", path="../bad.env"),
            _Issue("python-complexity", value=10),
            _Issue("python-complexity", value=True),
            _Issue("python-duplicate", related="demo.py", related_line=2),
            _Issue("python-duplicate", related="../original.py", related_line=1),
            _Issue("ruff-F821", line=False),
            _Issue("ruff-F821", related_line=1),
            _Issue("ruff-unknown"),
        ]:
            with self.subTest(rule=issue["rule"]), self.assertRaises(ValueError):
                BuildSarif(_Report(issue), ACTION_VERSION)

    def test_RejectsInvalidCoverage(self):
        """Do not present contradictory coverage as a successful assessment."""

        for change in [{"checked": 0}, {"checked": True}, {"max_complexity": 101}, {"issues": None}]:
            report = _Report()
            report["pulse"].update(change)

            with self.assertRaises(ValueError):
                BuildSarif(report, ACTION_VERSION)

    def test_LinkedDuplicateAndScore(self):
        """Provide usable line references and preserve the measured complexity."""

        report = _Report(
            _Issue("python-duplicate", related="original #1.py", related_line=8),
            _Issue("python-complexity", value=12),
        )
        log = json.loads(json.dumps(BuildSarif(report, ACTION_VERSION)))
        duplicate, complexity = log["runs"][0]["results"]
        origin = duplicate["relatedLocations"][0]["physicalLocation"]
        self.assertEqual(origin["artifactLocation"]["uri"], "original%20%231.py")
        self.assertEqual(origin["region"]["startLine"], 8)
        self.assertIn("12 exceeds 10", complexity["message"]["text"])

    def test_SummaryOnlyUsesCounts(self):
        """File names, source text and raw ref text cannot inject summary Markdown."""

        report = _Report(_Issue("possible-secret", path="untrusted[link].py"))
        results = BuildSarif(report, ACTION_VERSION)["runs"][0]["results"]

        with patch.dict(os.environ, {"ACTION_REF": "bad\n### Heading"}):
            summary = _Summary(report, results, "0.4.166")
            self.assertIn("Possible secrets", summary)
            self.assertNotIn("untrusted", summary)
            self.assertNotIn("Heading", summary)
            report.pop("pulse")
            self.assertIn("Legacy profile", _Summary(report, [], "0.4.164"))
