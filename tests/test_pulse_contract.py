# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Protect the Code Pulse contract across both quality source versions."""

import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from textwrap import dedent
from unittest.mock import patch

from quality_action import ACTION_VERSION, REVISIONS, Main, _Summary
from quality_sarif import BuildSarif


def _Issue(rule: str, **fields: object) -> dict:
    """Supply approved location metadata for one extended rule."""

    return {
        "path": "demo.py", "line": 2, "rule": rule, "value": None,
        "related": None, "related_line": None, **fields,
    }


def _Report(*issues: dict, limit: int = 10) -> dict:
    """Build a minimal structured report for serialization."""

    return {
        "status": "fail" if issues else "pass",
        "python": {"checked": 1, "issues": []},
        "markdown": {"checked": 0, "issues": []},
        "license": {"status": "not_assessed", "reason": "pyproject-absent"},
        "pulse": {"checked": 1, "max_complexity": limit, "issues": list(issues)},
    }


def _RunAction(root: Path, report: dict, version: str, limit: int) -> tuple[int, dict, list[str]]:
    """Run the report entry point with a synthetic, pinned-tool response."""

    output = root / "github-output"
    output.write_text("", encoding="utf-8")
    env = {
        "GITHUB_WORKSPACE": str(root), "GITHUB_OUTPUT": str(output), "RUNNER_TEMP": str(root),
        "GITHUB_REPOSITORY": "example/fixture", "GITHUB_SHA": "0" * 40,
        "TOOLS": ".1337-tools-0123456789", "PULSE_RUFF": "ruff",
        "QUALITY_VERSION": version, "MAX_COMPLEXITY": str(limit), "ALLOWED_LICENSE": "Apache-2.0",
    }

    def WriteFixture(command: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        """Write the synthetic response where the reviewed tool would leave it."""

        path = Path(command[command.index("--output") + 1])
        path.write_text(json.dumps(report), encoding="utf-8")
        return subprocess.CompletedProcess(command, int(report["status"] == "fail"))

    with (patch.dict(os.environ, env, clear=True), patch("quality_action.VerifyTools"),
          patch("quality_action.Revision", return_value=""), redirect_stderr(StringIO()),
          patch("quality_action.subprocess.run", side_effect=WriteFixture) as run):
        result = Main()

    outputs = dict(line.split("=", 1) for line in output.read_text(encoding="utf-8").splitlines())
    return result, outputs, run.call_args.args[0]


class ActionContractTests(unittest.TestCase):
    """Tie the composite inputs to the published report and its legacy profile."""

    def test_SetupValidatesComplexityInputs(self) -> None:
        """Exercise the composite's setup Bash in disposable workspaces."""

        action = Path(__file__).resolve().parents[1] / "action.yml"
        text = action.read_text(encoding="utf-8")
        limit_input = text.split("\n  max-complexity:\n", 1)[1]
        default = limit_input.split("    default: '", 1)[1].split("'", 1)[0]
        self.assertEqual(default, "10")
        setup = text.split("\n      id: setup\n", 1)[1].split("\n    - name:", 1)[0]
        script = dedent(setup.split("\n      run: |\n", 1)[1])

        cases = [("0.4.166", limit, 0) for limit in (default, "1", "100")]
        cases.extend(("0.4.166", limit, 2) for limit in ("0", "101", "1.5", "01", "ten", ""))
        cases.extend([("0.4.164", default, 0), ("0.4.164", "1", 2)])

        for version, limit, expected in cases:
            with self.subTest(version=version, limit=limit), tempfile.TemporaryDirectory() as name:
                output = Path(name) / "output"
                output.touch()
                env = {
                    "PATH": os.defpath, "VERSION": version, "MAX_COMPLEXITY": limit,
                    "FAIL_ON_FINDINGS": "false", "UPLOAD_SARIF": "false",
                    "GITHUB_WORKSPACE": name, "GITHUB_OUTPUT": str(output),
                }
                result = subprocess.run(["bash", "-c", script], cwd=name, env=env,
                                        capture_output=True, text=True, check=False)
                self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                observed = output.read_text(encoding="utf-8")
                if expected == 0:
                    self.assertIn(f"revision={REVISIONS[version]}\n", observed)
                    self.assertRegex(observed, r"(?m)^path=\.1337-tools-[A-Za-z0-9]{10}$")
                else:
                    self.assertEqual(observed, "")

    def test_ReportsUseTheRequestedLimit(self) -> None:
        """Carry the exact accepted limit through JSON, SARIF, HTML and the summary."""

        for limit in (10, 1, 100):
            with self.subTest(limit=limit), tempfile.TemporaryDirectory() as name:
                report = _Report(_Issue("python-complexity", value=limit + 1), limit=limit)
                code, outputs, command = _RunAction(Path(name), report, "0.4.166", limit)
                self.assertEqual(code, 0)
                self.assertEqual(command[-5:], ["--code-pulse", "--ruff", "ruff", "--max-complexity", str(limit)])
                self.assertEqual(outputs["count"], "1")
                folder = Path(outputs["directory"])
                self.assertEqual({path.name for path in folder.iterdir()}, {
                    "1337-quality.json", "1337-quality.sarif", "1337-quality.html",
                })
                self.assertEqual(json.loads((folder / "1337-quality.json").read_bytes()), report)
                sarif = json.loads(Path(outputs["sarif"]).read_bytes())
                self.assertEqual(sarif["version"], "2.1.0")
                message = f"McCabe complexity {limit + 1} exceeds {limit}."
                self.assertIn(message, sarif["runs"][0]["results"][0]["message"]["text"])
                html = Path(outputs["html"]).read_bytes()
                self.assertIn(message.encode(), html)
                self.assertEqual(Path(outputs["preview"]).read_bytes(), html)
                self.assertIn(f"McCabe > {limit} |", Path(outputs["summary"]).read_text(encoding="utf-8"))

    def test_RejectsIncompatibleReportsBeforePublishing(self) -> None:
        """An inconsistent response cannot reach report outputs or produce a preview."""

        wrong_limit = _Report(limit=11)
        wrong_coverage = _Report()
        wrong_coverage["pulse"]["checked"] = 0
        legacy = _Report()
        del legacy["pulse"]
        cases = [("0.4.166", wrong_limit), ("0.4.166", wrong_coverage),
                 ("0.4.166", legacy), ("0.4.164", _Report())]

        for version, report in cases:
            with self.subTest(version=version, report=report), tempfile.TemporaryDirectory() as name:
                root = Path(name)
                code, outputs, _ = _RunAction(root, report, version, 10)
                self.assertEqual(code, 2)
                self.assertEqual(outputs, {})
                self.assertEqual(list(root.rglob("*.sarif")), [])
                self.assertEqual(list(root.rglob("*.html")), [])

    def test_LegacyRetainsOnlyBaseChecks(self) -> None:
        """The legacy tool receives no Pulse options and keeps its three original rules."""

        report = _Report()
        del report["pulse"]
        with tempfile.TemporaryDirectory() as name:
            code, outputs, command = _RunAction(Path(name), report, "0.4.164", 10)
            self.assertEqual(code, 0)
            self.assertEqual(command[-1], "--allow-license=Apache-2.0")
            self.assertEqual(outputs["count"], "0")
            sarif = json.loads(Path(outputs["sarif"]).read_bytes())
            rules = sarif["runs"][0]["tool"]["driver"]["rules"]
            self.assertEqual({rule["id"] for rule in rules}, {
                "python-syntax", "markdown-table", "project-license",
            })
            self.assertIn("Legacy profile", Path(outputs["summary"]).read_text(encoding="utf-8"))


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
