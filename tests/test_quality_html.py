# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Exercise display, link generation, and escaping in standalone reports."""

import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote
from zipfile import ZipFile

from quality_action import PrepareReports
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
        self.assertIn('<th scope="row">All categories</th><td>0</td><td>0%</td>', output)
        self.assertIn("outside this report’s scope", output)
        self.assertIn('href="https://fuzzy-technologies.com"', output)
        self.assertNotIn("<dt>Code Pulse files</dt>", output)
        self.assertNotIn("<dt>Complexity limit</dt>", output)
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

    def test_PulseFindingsAndCoverage(self):
        """Report all supported rules and coverage without reading raw issues."""

        report = _Report("fail", "allow", "explicit-policy")
        report["pulse"] = {"checked": 4, "max_complexity": 11, "issues": [{"value": "raw-matched-value"}]}
        rules = [
            "ruff-F401", "ruff-F811", "ruff-F821", "ruff-F841", "ruff-B006", "ruff-B008", "ruff-B023",
            "python-complexity", "python-duplicate", "possible-secret",
        ]
        results = [
            dict(_Result(rule, "source.py", "Finding guidance.", startLine=index), level="warning")
            for index, rule in enumerate(rules, 1)
        ]
        results[-1]["level"] = "error"
        results[-3]["message"]["text"] = "Reduce cyclomatic complexity. Score 13."
        output = BuildHtml(report, {"runs": [{"results": results}]}, _REPOSITORY, _REVISION)

        self.assertIn("<h1 id=\"report-title\">1337 Code Pulse</h1>", output)
        self.assertIn("<dt>Tracked files checked</dt><dd><strong>7</strong>", output)
        self.assertIn("<dt>Code Pulse files</dt><dd><strong>4</strong>", output)
        self.assertIn("<dt>Complexity limit</dt><dd><strong>11</strong>", output)
        self.assertIn("10 findings", output)
        self.assertIn('<dt>Errors</dt><dd><strong>1</strong>', output)
        self.assertIn('<dt>Warnings</dt><dd><strong>9</strong>', output)
        self.assertIn('Python lint</a></th><td>7</td><td>70.0%</td>', output)
        self.assertIn('Complexity</a></th><td>1</td><td>10.0%</td>', output)
        self.assertIn('Duplicate code</a></th><td>1</td><td>10.0%</td>', output)
        self.assertIn('Potential secrets</a></th><td>1</td><td>10.0%</td>', output)
        self.assertIn("Score 13.", output)
        self.assertNotIn("raw-matched-value", output)

        for rule in rules:
            with self.subTest(rule=rule):
                self.assertIn(f'data-rule="{rule}"', output)
                self.assertIn(f'value="{rule}"', output)

    def test_DuplicateLinks(self):
        """Render a duplicate's original using the same path validation and escaping as the finding."""

        report = _Report("fail", "allow", "explicit-policy")
        original_path = "folder/<module> # original.py"
        duplicate = _Result("python-duplicate", "folder/copy.py", "Extract the shared code.", startLine=21)
        duplicate["relatedLocations"] = _Result("python-duplicate", original_path, "", startLine=3)["locations"]
        sarif = {"runs": [{"results": [duplicate]}]}
        output = BuildHtml(report, sarif, _REPOSITORY, _REVISION)

        self.assertIn(f'href="{_BLOB_URL}/folder/copy.py#L21"', output)
        self.assertIn(f'href="{_BLOB_URL}/folder/%3Cmodule%3E%20%23%20original.py#L3"', output)
        self.assertIn("Original occurrence", output)
        self.assertIn("folder/&lt;module&gt; # original.py:3", output)
        self.assertIn("1 finding", output)
        self.assertIn("Duplicate code</a></th><td>1</td><td>100.0%</td>", output)
        self.assertIn("conic-gradient(var(--duplicates) 0.00000000% 100.00000000%)", output)
        self.assertNotIn("<module>", output)

        duplicate["relatedLocations"] = _Result("python-duplicate", "../original.py", "")["locations"]
        with self.assertRaises(ValueError):
            BuildHtml(report, sarif, _REPOSITORY, _REVISION)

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

    def test_RedactsFlaggedPathsInEveryLocation(self):
        """Keep flagged paths out of file headings, related locations and links."""

        report = _Report("fail", "allow", "explicit-policy")
        private = "internal area/credential-shaped-path.py"
        secret = _Result("possible-secret", private, "placeholder-value-must-be-redacted", startLine=78)
        lint = _Result("ruff-F401", private, "Remove the unused import.", startLine=4)
        duplicate = _Result("python-duplicate", "public/copy.py", "Review repeated code.", startLine=2)
        duplicate["relatedLocations"] = secret["locations"]
        sarif = {"runs": [{"results": [secret, lint, duplicate]}]}
        output = BuildHtml(report, sarif, _REPOSITORY, _REVISION)

        self.assertEqual(output.count('<tr class="finding"'), 3)
        self.assertEqual(output.count('>Location redacted</span>'), 3)
        self.assertNotIn(private, output)
        self.assertNotIn(quote(private), output)
        self.assertNotIn("placeholder-value-must-be-redacted", output)
        self.assertNotIn("#L78", output)
        self.assertIn(f'href="{_BLOB_URL}/public/copy.py#L2"', output)


def _SyntheticIssue(rule: str, path: str, line: int, **fields: object) -> dict:
    """Supply deterministic issue metadata without checked source files."""

    return {"rule": rule, "path": path, "line": line, "related": None, "related_line": None,
            "value": None} | fields


def _LargeReport() -> dict:
    """Build a synthetic 605-finding report from the validated production format."""

    report = _Report("fail", "allow", "explicit-policy")
    complexity = [
        _SyntheticIssue("python-complexity", f"demo/module_{line % 15:02}.py", line, value=11 + line % 21)
        for line in range(1, 455)
    ]
    duplicates = [
        _SyntheticIssue("python-duplicate", f"demo/copy_{line % 9:02}.py", line,
                        related="demo/origin.py", related_line=2)
        for line in range(1, 109)
    ]
    lint = [
        _SyntheticIssue("ruff-F821" if line <= 5 else "ruff-F401", "demo/helpers.py", line)
        for line in range(1, 26)
    ]
    simulated = [_SyntheticIssue("possible-secret", f"fictional/marker_{line}.txt", line)
                 for line in range(1, 19)]
    report["pulse"] = {"checked": 44, "max_complexity": 10, "issues": complexity + duplicates + lint + simulated}
    return report


class PackagedHtmlTests(unittest.TestCase):
    """Check the local packaging boundary with a synthetic report."""

    def test_PackagesEveryFindingAndKeepsBothCopiesIdentical(self):
        """Compare the HTML in an offline ZIP with the byte-identical action preview."""

        report = _LargeReport()
        environment = {
            "QUALITY_VERSION": "0.4.166", "PULSE_RUFF": "unused", "MAX_COMPLEXITY": "10",
            "ALLOWED_LICENSE": "MIT", "GITHUB_SHA": _REVISION, "GITHUB_REPOSITORY": _REPOSITORY,
        }

        def Produce(_project: Path, _tools: Path, output: Path, *_args: object) -> dict:
            """Replace the check process with synthetic JSON."""

            output.write_text(json.dumps(report), encoding="utf-8")
            return report

        with (
            tempfile.TemporaryDirectory() as name,
            patch.dict("os.environ", environment),
            patch("quality_action.VerifyTools"),
            patch("quality_action.CheckProject", side_effect=Produce),
            patch("quality_action.Revision", return_value=_REVISION),
        ):
            root = Path(name)
            directory = root / "report"
            directory.mkdir()
            outputs = PrepareReports(root, root, directory)
            preview = Path(outputs["preview"]).read_bytes()

            archive = BytesIO()
            with ZipFile(archive, "w") as bundle:
                for artifact in directory.iterdir():
                    bundle.write(artifact, artifact.name)

            with ZipFile(archive) as bundle:
                self.assertEqual(set(bundle.namelist()), {
                    "1337-quality.html", "1337-quality.json", "1337-quality.sarif",
                })
                self.assertEqual(bundle.read("1337-quality.html"), preview)
                self.assertEqual(json.loads(bundle.read("1337-quality.json")), report)
                sarif = json.loads(bundle.read("1337-quality.sarif"))

        page = preview.decode()
        self.assertEqual(outputs["count"], "605")
        self.assertEqual(len(sarif["runs"][0]["results"]), 605)
        self.assertEqual(page.count('<tr class="finding"'), 605)
        self.assertIn('Complexity</a></th><td>454</td><td>75.0%</td>', page)
        self.assertIn('Duplicate code</a></th><td>108</td><td>17.9%</td>', page)
        self.assertIn('Python lint</a></th><td>25</td><td>4.1%</td>', page)
        self.assertIn('Potential secrets</a></th><td>18</td><td>3.0%</td>', page)
        self.assertIn('<dt>Errors</dt><dd><strong>23</strong>', page)
        self.assertIn('<dt>Warnings</dt><dd><strong>582</strong>', page)
        priorities = [page.index(f'<details class="category-group" id="group-{category}">')
                      for category in ("secrets", "lint", "complexity", "duplicates")]
        self.assertEqual(priorities, sorted(priorities))
        self.assertIn('<details class="file-group">', page)
        self.assertNotIn('fictional/marker_', page)
        self.assertNotRegex(page, r"<details\b[^>]*\bopen(?:[\s=>]|$)")
