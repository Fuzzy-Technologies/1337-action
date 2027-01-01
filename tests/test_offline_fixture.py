# SPDX-FileCopyrightText: 2027 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Check the local acceptance fixture and the shareable artifact independently."""

from collections import Counter
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from textwrap import dedent
import unittest
from zipfile import ZipFile

from offline_fixture import COUNTS, REPORT_FILES, REPOSITORY, REVISION, Generate, RunFixture


class OfflinePage(HTMLParser):
    """Collect live external navigation and resource references."""

    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []
        self.external: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for key, value in attrs:
            if key == "href" and value and value.startswith("#"):
                self.links.append(value)
            elif key in {"href", "src", "srcset", "action", "formaction", "ping", "poster"} and value:
                self.external.append(value)


def ActionStep(label: str) -> str:
    """Extract the local shell step without running the workflow or any checkout."""

    action = Path(__file__).resolve().parents[1] / "action.yml"
    steps = re.split(r"(?m)^    - name: ", action.read_text(encoding="utf-8"))
    step = next(block for block in steps if block.startswith(label + "\n"))
    return dedent(step.split("      run: |\n", 1)[1])


class OfflineFixtureTests(unittest.TestCase):
    """Keep the fixture accurate as report rendering evolves."""

    def test_ArtifactContentsAndLocalLinks(self) -> None:
        with TemporaryDirectory() as temp:
            root = Path(temp) / "reports"
            Generate(root)
            for case, count in COUNTS.items():
                with self.subTest(case=case):
                    self.CheckCase(root / case, count)

    def CheckCase(self, case: Path, count: int) -> None:
        with ZipFile(case / "report.zip") as bundle:
            self.assertEqual(tuple(bundle.namelist()), REPORT_FILES)
            html = bundle.read("1337-quality.html")
            self.assertEqual((case / "report.html").read_bytes(), html)
            report = json.loads(bundle.read("1337-quality.json"))
            sarif = json.loads(bundle.read("1337-quality.sarif"))
        self.assertEqual(sarif["version"], "2.1.0")
        self.assertEqual(report["status"], "fail" if count else "pass")
        results = sarif["runs"][0]["results"]
        self.assertEqual(len(results), count)
        self.assertEqual(html.count(b'<tr class="finding"'), count)
        if count == 605:
            rules = Counter(result["ruleId"] for result in results)
            self.assertEqual(rules["python-complexity"], 454)
            self.assertEqual(rules["python-duplicate"], 108)
            self.assertEqual(rules["possible-secret"], 18)
            for issue in report["pulse"]["issues"]:
                if issue["rule"] == "possible-secret":
                    self.assertNotIn(issue["path"].encode(), html)
        summary = (case / "summary.md").read_text(encoding="utf-8")
        links = re.findall(r"\]\(([^()]+)\)", summary)
        self.assertEqual(links, ["report.html", "report.zip"])
        self.assertTrue(all((case / link).is_file() for link in links))

    def test_ShareableCopyAndDigestAreReproducible(self) -> None:
        with TemporaryDirectory() as temp:
            root = Path(temp)
            digest = Generate(root / "first")
            self.assertEqual(digest, Generate(root / "again"))
            demo = root / "first/Code-Pulse-605.html"
            html = demo.read_text(encoding="utf-8")
            self.assertEqual(hashlib.sha256(demo.read_bytes()).hexdigest(), digest)
            self.assertEqual((root / "first/Code-Pulse-605.sha256").read_text(encoding="utf-8"),
                             f"{digest}  {demo.name}\n")
            self.assertEqual((root / "first/large/report.zip").read_bytes(),
                             (root / "again/large/report.zip").read_bytes())
        page = OfflinePage()
        page.feed(html)
        self.assertEqual(page.external, [])
        self.assertIn("#group-duplicates", page.links)
        self.assertNotIn(REPOSITORY, html)
        self.assertNotIn(REVISION[:12], html)
        self.assertEqual(html.count('<tr class="finding"'), 605)
        self.assertIn("Synthetic demo", html)

    def test_SummaryAndGateLeaveArtifactsUnchanged(self) -> None:
        with TemporaryDirectory() as temp:
            root = Path(temp) / "reports"
            Generate(root)
            case = root / "single"
            preview = case / "report.html"
            bundle = case / "report.zip"
            stored = {file: file.read_bytes() for file in (preview, bundle)}
            step_summary = case / "step-summary.md"
            summary_env = {
                "HTML_URL": preview.as_uri(), "ZIP_URL": bundle.as_uri(),
                "SUMMARY": str(case / "summary.md"), "GITHUB_STEP_SUMMARY": str(step_summary),
            }
            summary = ActionStep("Show 1337 Code Pulse in the run summary")
            result = subprocess.run(["bash", "-c", summary], env=summary_env, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            expected = f"[Open HTML report]({preview.as_uri()})"
            self.assertIn(expected, step_summary.read_text(encoding="utf-8"))
            gate = ActionStep("Apply the requested quality policy")
            result = subprocess.run(["bash", "-c", gate], capture_output=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertEqual({file: file.read_bytes() for file in stored}, stored)

    def test_EarlyFailurePublishesNothing(self) -> None:
        with TemporaryDirectory() as temp:
            work = Path(temp)
            code, outputs, error = RunFixture(work, None)
            self.assertEqual(code, 2)
            self.assertEqual(outputs, {})
            self.assertIn("Cannot prepare a complete quality report", error)
            self.assertFalse(any(path.is_file() for path in work.rglob("*")))
