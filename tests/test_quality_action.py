# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Protect the distinction between completed checks and failed executions."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from quality_action import CheckProject, VerifyTools


class TestReportLifecycle(unittest.TestCase):
    """Treat stale results, version drift and failed processes as errors."""

    def test_RejectExistingReportBeforeRunning(self) -> None:
        """Never reuse an earlier passing report."""

        with tempfile.TemporaryDirectory() as name, patch("quality_action.subprocess.run") as run:
            root = Path(name)
            output = root / "report.json"
            output.write_text('{"status":"pass"}', encoding="utf-8")

            with self.assertRaises(ValueError):
                CheckProject(root, root, output, "MIT")

            run.assert_not_called()

    def test_RejectIncompleteOrConflictingOutput(self) -> None:
        """A missing file or inconsistent exit status is not a completed check."""

        with tempfile.TemporaryDirectory() as name, patch("quality_action.subprocess.run") as run:
            root = Path(name)
            output = root / "report.json"

            for code, status in [(0, None), (1, "pass"), (0, "fail"), (2, "pass"), (2, None)]:
                with self.subTest(code=code, status=status):
                    def Produce(
                        *args: object, status: str | None = status, code: int = code, **kwargs: object,
                    ) -> subprocess.CompletedProcess[str]:
                        """Write the selected test response during the call."""

                        if status:
                            output.write_text(json.dumps({"status": status}), encoding="utf-8")

                        return subprocess.CompletedProcess(["quality"], code)

                    output.unlink(missing_ok=True)
                    run.side_effect = Produce

                    with self.assertRaises(ValueError):
                        CheckProject(root, root, output, "MIT")

    def test_RejectUnexpectedToolSource(self) -> None:
        """Reject a different checkout even when the version label matches."""

        with patch("quality_action.Revision", return_value="0" * 40), self.assertRaises(ValueError):
            VerifyTools(Path.cwd(), "0.4.164")
