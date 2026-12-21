# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exercise display, link generation, and escaping in standalone reports."""

import unittest
from urllib.parse import quote

from quality_html import BuildHtml

_REPOSITORY = "Fuzzy-Technologies/example"
_REVISION = "0123456789abcdef0123456789abcdef01234567"
_BLOB_URL = f"https://github.com/{_REPOSITORY}/blob/{_REVISION}"


def _Report(status: str, license_status: str, reason: str) -> dict:
    """Return the report fields used by the renderer."""

    return {
        "status": status,
        "license": {"status": license_status, "reason": reason},
        "python": {"checked": 2, "issues": []},
        "markdown": {"checked": 3, "issues": []},
    }


def _Result(rule: str, path: str, message: str, **region: int) -> dict:
    """Return the physical location and diagnostic of a SARIF result."""

    return {
        "ruleId": rule, "message": {"text": message},
        "locations": [{"physicalLocation": {
            "artifactLocation": {"uri": quote(path, safe="/")}, "region": region,
        }}],
    }


class HtmlReportTests(unittest.TestCase):
    """Verify report summaries and safe locations."""

    def test_PassingCoverage(self):
        """The report shows coverage and an unavailable license on a passing run."""

        report = _Report("pass", "not_assessed", "pyproject-absent")
        output = BuildHtml(report, {"runs": [{"results": []}]}, _REPOSITORY, _REVISION)

        self.assertTrue(output.startswith("<!doctype html>"))
        self.assertIn("Passed</span>", output)
        self.assertIn("<strong>5</strong>", output)
        self.assertIn("<strong>2</strong>", output)
        self.assertIn("<strong>3</strong>", output)
        self.assertIn("Not assessed", output)
        self.assertIn("The root pyproject.toml is absent.", output)
        self.assertIn("No findings from the covered checks.", output)
        self.assertIn("outside this report’s scope", output)
        self.assertIn('href="https://fuzzy-technologies.com"', output)
        self.assertNotIn('<script src=', output)
        self.assertNotIn('<link rel="stylesheet"', output)

    def test_FindingLinks(self):
        """Make file links immutable and include a GitHub line anchor when known."""

        report = _Report("fail", "deny", "explicit-policy")
        path = "module/útil # %2F.py"
        results = [
            _Result("python-syntax", path, "Python source contains a syntax error.", startLine=4, startColumn=2),
            _Result("markdown-table", "README.md", "Markdown table alignment needs correction."),
            _Result("project-license", "pyproject.toml", "The declared project license is denied."),
        ]
        report["python"]["issues"] = [{"path": path, "line": 4, "column": 2}]
        report["markdown"]["issues"] = ["README.md"]
        output = BuildHtml(report, {"runs": [{"results": results}]}, _REPOSITORY, _REVISION)

        self.assertIn("Changes needed</span>", output)
        self.assertIn("3 findings", output)
        self.assertIn("Denied", output)
        self.assertIn('value="python-syntax"', output)
        self.assertIn(f'href="{_BLOB_URL}/module/%C3%BAtil%20%23%20%252F.py#L4"', output)
        self.assertIn(f'href="{_BLOB_URL}/README.md"', output)
        self.assertIn(f'href="{_BLOB_URL}/pyproject.toml"', output)
        self.assertIn(f"{path}:4:2", output)
        self.assertIn('<p class="empty" hidden>No findings', output)

    def test_EscapesFindingTextAndPath(self):
        """Keep markup and directional control characters in findings inert."""

        report = _Report("fail", "allow", "explicit-policy")
        path = 'folder/<img src="oops">&\u202e.py'
        message = '</script><img src="oops">'
        report["python"]["issues"] = [{"path": path, "line": None, "column": None}]
        sarif = {"runs": [{"results": [_Result("python-syntax", path, message)]}]}
        output = BuildHtml(report, sarif, _REPOSITORY, _REVISION)

        self.assertIn("&lt;/script&gt;&lt;img src=&quot;oops&quot;&gt;", output)
        self.assertIn("folder/&lt;img src=&quot;oops&quot;&gt;&amp;\\u202e.py", output)
        self.assertIn(f'href="{_BLOB_URL}/folder/%3Cimg%20src%3D%22oops%22%3E%26%E2%80%AE.py"', output)
        self.assertNotIn("<img", output)
        self.assertNotIn("\u202e", output)

    def test_RejectsInvalidLinkTargets(self):
        """Malformed locations cannot create links outside the requested Git revision."""

        report = _Report("pass", "allow", "explicit-policy")
        empty: dict = {"runs": [{"results": []}]}

        with self.assertRaises(ValueError):
            BuildHtml(report, empty, "owner/..", _REVISION)

        with self.assertRaises(ValueError):
            BuildHtml(report, empty, _REPOSITORY, "main")

        for path in ("../bad.py", "/bad.py", "x//bad.py", "bad\0.py"):
            with self.subTest(path=path):
                sarif = {"runs": [{"results": [_Result("python-syntax", path, "invalid location")]}]}

                with self.assertRaises(ValueError):
                    BuildHtml(report, sarif, _REPOSITORY, _REVISION)
