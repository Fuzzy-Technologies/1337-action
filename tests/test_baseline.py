# SPDX-FileCopyrightText: 2027 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Verify comparison evidence independently of the main report and gate."""

import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from quality_baseline import Baseline, Capture, Snapshot, _Blob
from quality_html import _Comparison


def Location(name: str, line: int) -> dict:
    return {"physicalLocation": {"artifactLocation": {"uri": name}, "region": {"startLine": line}}}


class ComparisonEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.blobs = {"a.py": "1" * 40, "b.py": "2" * 40, "pyproject.toml": "3" * 40}
        self.snapshot = Snapshot("a" * 40, "b" * 40, "c" * 64, self.blobs)
        self.report = {
            "python": {"checked": 2, "issues": []}, "markdown": {"checked": 0},
            "pulse": {"checked": 3, "max_complexity": 10}, "license": {"status": "allow"},
        }
        self.item = {
            "ruleId": "duplicate", "locations": [Location("a.py", 7)],
            "relatedLocations": [Location("b.py", 1)],
        }
        self.run = {
            "results": [self.item],
            "tool": {"driver": {"rules": [{"id": "duplicate"}, {"id": "possible-secret"}]}},
        }

    def record(self, snapshot=None, license_id="Apache-2.0"):
        value = snapshot or self.snapshot
        return Baseline(value, value, self.report, {"runs": [self.run]}, "d" * 40, license_id)

    def test_location_range_and_both_blobs_matter(self):
        original = json.loads(self.record())["rows"]
        for name in ("a.py", "b.py"):
            updated = replace(self.snapshot, blobs={**self.blobs, name: "9" * 40})
            self.assertNotEqual(original, json.loads(self.record(updated))["rows"])
        self.item["relatedLocations"][0] = Location("b.py", 2)
        self.assertNotEqual(original, json.loads(self.record())["rows"])
        self.item["relatedLocations"][0] = Location("b.py", 1)
        self.item["locations"][0] = Location("a.py", 8)
        self.assertNotEqual(original, json.loads(self.record())["rows"])

    def test_secret_location_taints_related_occurrences(self):
        self.run["results"].append({"ruleId": "possible-secret", "locations": [Location("b.py", 9)]})
        raw = self.record()
        self.assertEqual(json.loads(raw)["rows"], [["duplicate", None], ["possible-secret", None]])
        for name in self.blobs:
            self.assertNotIn(name, raw)
        self.assertNotIn("review-record", _Comparison("</script>"))

    def test_coverage_license_and_threshold(self):
        old = json.loads(self.record())
        self.assertNotEqual(old["policy"], json.loads(self.record(license_id="MIT"))["policy"])
        self.report["pulse"]["max_complexity"] = 11
        self.assertNotEqual(old["policy"], json.loads(self.record())["policy"])
        self.report["python"]["issues"] = [{"path": "b.py"}]
        self.assertNotEqual(old["coverage"], json.loads(self.record())["coverage"])
        self.report["license"]["status"] = "not_assessed"
        self.assertEqual(self.record(), "")
        self.report["license"]["status"] = "allow"
        self.report["pulse"]["checked"] = 2
        self.assertEqual(self.record(), "")

    def test_optional_evidence_never_grants_partial_comparisons(self):
        for after in (None, replace(self.snapshot, revision="f" * 40)):
            self.assertEqual(Baseline(self.snapshot, after, self.report, {}, "", ""), "")
        self.run["results"] = [self.item] * 10001
        self.assertEqual(self.record(), "")
        self.run["results"] = []
        self.assertEqual(json.loads(self.record())["total"], 0)

    def test_dirty_bytes_and_size_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            path = root / "a.py"
            path.write_bytes(b"")
            entry = b"100644 e69de29bb2d1d6434b8b29ae775ad8c2e48c5391 0\ta.py"
            self.assertEqual(_Blob(root, entry, 10)[0], "a.py")
            path.write_bytes(b"edit")
            for budget in (3, 10):
                with self.assertRaises(ValueError):
                    _Blob(root, entry, budget)

    def test_first_parent_and_github_identity(self):
        with patch.dict(os.environ, {
            "GITHUB_REPOSITORY": "demo/project", "GITHUB_SERVER_URL": "https://github.com",
            "GITHUB_SHA": "a" * 40, "GITHUB_REPOSITORY_ID": "42",
        }, clear=True), patch("quality_baseline._Git") as git, patch(
            "quality_baseline._TrackedBlobs", return_value=self.blobs
        ):
            head = b"a" * 40
            git.side_effect = [head, b"parent " + b"b" * 40 + b"\nparent " + b"c" * 40, b"d" * 40]
            self.assertIsNone(Capture(Path.cwd(), "0.4.164"))
            self.assertEqual(Capture(Path.cwd(), "0.4.166").parent, "b" * 40)
            self.assertIsNone(Capture(Path.cwd(), "0.4.166"))
            del os.environ["GITHUB_REPOSITORY_ID"]
            self.assertIsNone(Capture(Path.cwd(), "0.4.166"))
