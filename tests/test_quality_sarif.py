# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Verify SARIF output from complete repository quality reports."""

import json
import unittest

from quality_sarif import BuildSarif


def _Report() -> dict[str, object]:
    """Return a report with clean Python coverage and no license assessment."""

    return {
        "status": "pass",
        "license": {"status": "not_assessed", "reason": "pyproject-absent"},
        "markdown": {"checked": 0, "issues": []},
        "python": {"checked": 1, "issues": []},
    }


class TestQualitySarif(unittest.TestCase):
    """Exercise the output structure and report validation."""

    def test_PassHasOneRunAndNoResults(self) -> None:
        """Retain the tool version and rule metadata when checks pass."""

        log = json.loads(json.dumps(BuildSarif(_Report(), "1.2.3")))
        self.assertEqual(log["version"], "2.1.0")
        self.assertEqual(len(log["runs"]), 1)
        run = log["runs"][0]
        self.assertEqual(run["results"], [])
        driver = run["tool"]["driver"]
        self.assertEqual(driver["version"], "1.2.3")
        self.assertEqual(
            [rule["id"] for rule in driver["rules"]],
            ["python-syntax", "markdown-table", "project-license"],
        )

    def test_FindingsUseRelativeUrisAndKnownPositions(self) -> None:
        """Escape URI delimiters and attach only the positions supplied by the checks."""

        report = _Report()
        report.update({
            "status": "fail",
            "license": {"status": "unknown", "reason": "unsupported-expression"},
            "markdown": {"checked": 1, "issues": ["docs/question?.md"]},
            "python": {"checked": 1, "issues": [
                {"path": "src:x/a b#%é.py", "line": 4, "column": 8},
            ]},
        })
        results = json.loads(json.dumps(BuildSarif(report, "v1")))["runs"][0]["results"]
        findings = {
            result["ruleId"]: result["locations"][0]["physicalLocation"] for result in results
        }
        self.assertEqual(findings, {
            "python-syntax": {
                "artifactLocation": {"uri": "src%3Ax/a%20b%23%25%C3%A9.py"},
                "region": {"startLine": 4},
            },
            "markdown-table": {"artifactLocation": {"uri": "docs/question%3F.md"}},
            "project-license": {"artifactLocation": {"uri": "pyproject.toml"}},
        })
        self.assertTrue(all(result["level"] == "error" for result in results))
        self.assertTrue(all(".py" not in result["message"]["text"] for result in results))

    def test_ReportsWithoutUsableSyntaxPositions(self) -> None:
        """Retain file findings for syntax errors that lack a line or column."""

        report = _Report()
        report.update({"status": "fail", "python": {"checked": 3, "issues": [
            {"path": "null.py", "line": None, "column": None},
            {"path": "encoding.py", "line": 0, "column": -1},
            {"path": "line.py", "line": 1, "column": 0},
        ]}})
        results = json.loads(json.dumps(BuildSarif(report, "v1")))["runs"][0]["results"]
        locations = [result["locations"][0]["physicalLocation"] for result in results]
        self.assertNotIn("region", locations[0])
        self.assertNotIn("region", locations[1])
        self.assertEqual(locations[2]["region"], {"startLine": 1})

    def test_LicenseOnlyReports(self) -> None:
        """Accept license-only coverage and report policy failures at the root manifest."""

        for status, reason, count in (
            ("allow", "explicit-policy", 0),
            ("deny", "explicit-policy", 1),
            ("unknown", "unconfigured-atoms", 1),
        ):
            with self.subTest(status=status):
                report = _Report()
                report.update({
                    "status": "fail" if count else "pass",
                    "license": {"status": status, "reason": reason},
                    "python": {"checked": 0, "issues": []},
                })
                results = json.loads(json.dumps(BuildSarif(report, "v1")))["runs"][0]["results"]
                self.assertEqual(len(results), count)

    def test_RejectsMalformedAndContradictoryReports(self) -> None:
        """Reject wrong field types, mismatched state and invalid or repeated paths."""

        for changes in (
            {"status": "fail"},
            {"license": {"status": "deny", "reason": "license-absent"}},
            {"python": {"checked": True, "issues": []}},
            {"python": {"checked": 0, "issues": []}},
            {"markdown": {"checked": 0, "issues": ["doc.md"]}},
            {"markdown": {"checked": 2, "issues": ["doc.md", "doc.md"]}, "status": "fail"},
            {"markdown": {"checked": 1, "issues": ["/doc.md"]}, "status": "fail"},
            {"markdown": {"checked": 1, "issues": ["docs/../doc.md"]}, "status": "fail"},
            {"markdown": {"checked": 1, "issues": ["doc.py"]}, "status": "fail"},
            {"python": {"checked": 1, "issues": [
                {"path": "invalid.py", "line": True, "column": 1},
            ]}, "status": "fail"},
        ):
            with self.subTest(changes=changes):
                report = _Report()
                report.update(changes)

                with self.assertRaises(ValueError):
                    BuildSarif(report, "v1")
