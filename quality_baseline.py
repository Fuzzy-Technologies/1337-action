# SPDX-FileCopyrightText: 2027 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Optional offline comparison evidence. Never change the original verdict."""

import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

_PATTERNS = ("*.py", "*.md", "*.json", "*.toml", "*.yaml", "*.yml", "*.ini",
             "*.properties", "*.env", "*.env.*")
_MAX_BYTES = 1024 * 1024


@dataclass(frozen=True)
class Snapshot:
    """Keep raw paths and Git object IDs in memory only."""

    revision: str
    parent: str
    repository: str
    blobs: dict[str, str]


def _Git(root: Path, *arguments: str) -> bytes:
    """Use local objects only, ignoring replacement refs and inherited overrides."""

    env = {
        "PATH": os.defpath, "GIT_ALLOW_PROTOCOL": "", "GIT_NO_LAZY_FETCH": "1",
        "GIT_NO_REPLACE_OBJECTS": "1", "GIT_OPTIONAL_LOCKS": "0",
        "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    }
    return subprocess.run(
        ["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", *arguments],
        cwd=root, env=env, capture_output=True, timeout=10, check=True,
    ).stdout


def _Blob(root: Path, entry: bytes, budget: int) -> tuple[str, str, int]:
    """Check actual bytes against the tracked blob without invoking checkout filters."""

    meta, raw = entry.split(b"\t", 1)
    mode, oid, stage = meta.split()
    name = raw.decode("utf-8")
    path = root / name
    if mode not in {b"100644", b"100755"} or stage != b"0" or not name.isprintable():
        raise ValueError("Unsupported entry")
    if not path.is_relative_to(root) or path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Unsupported path")

    size = path.stat().st_size
    if size > budget:
        raise ValueError("Review limit exceeded")

    # Verify Git's existing object ID without applying external filters.
    digest = hashlib.sha1(f"blob {size}\0".encode(), usedforsecurity=False)
    with path.open("rb") as stream:
        while chunk := stream.read(65536):
            digest.update(chunk)
    if digest.hexdigest() != oid.decode("ascii"):
        raise ValueError("Modified source")
    return name, digest.hexdigest(), budget - size


def _TrackedBlobs(root: Path) -> dict[str, str]:
    """Require an unchanged index and bounded, regular checked files."""

    _Git(root, "diff-index", "--cached", "--quiet", "--no-ext-diff", "--no-textconv",
         "--ignore-submodules=all", "HEAD", "--", *_PATTERNS)
    entries = _Git(root, "ls-files", "--stage", "-z", "--", *_PATTERNS).split(b"\0")[:-1]
    if not entries or len(entries) > 12000:
        raise ValueError("Unsupported coverage")
    blobs = {}
    budget = 64 * _MAX_BYTES
    for entry in entries:
        name, oid, budget = _Blob(root, entry, budget)
        blobs[name] = oid
    return blobs


def _Digest(value: object) -> str:
    """Identify a structured value without copying private path text into the record."""

    return hashlib.sha256(json.dumps(value, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def Capture(root: Path, version: str) -> Snapshot | None:
    """Bind a GitHub checkout to its first parent, even with a shallow checkout."""

    revision = os.environ.get("GITHUB_SHA", "")
    repository_id = os.environ.get("GITHUB_REPOSITORY_ID", "")
    if version != "0.4.166" or not re.fullmatch("[0-9a-f]{40}", revision):
        return None
    if not re.fullmatch("[1-9][0-9]{0,19}", repository_id):
        return None
    try:
        root = root.resolve(strict=True)
        if _Git(root, "rev-parse", "--verify", "HEAD").strip() != revision.encode():
            return None
        headers = _Git(root, "cat-file", "commit", revision).split(b"\n\n", 1)[0].splitlines()
        parent = next((line[7:].decode("ascii") for line in headers if line.startswith(b"parent ")), "")
        if parent and not re.fullmatch("[0-9a-f]{40}", parent):
            return None
        repository = _Digest([os.environ["GITHUB_SERVER_URL"], repository_id, os.environ["GITHUB_REPOSITORY"]])
        return Snapshot(revision, parent, repository, _TrackedBlobs(root))
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError):
        return None


def _Coverage(report: dict, blobs: dict[str, str]) -> str:
    """Include exact path sets, excluding syntax failures from Ruff coverage."""

    python = sorted(name for name in blobs if name.endswith(".py"))
    markdown = sorted(name for name in blobs if name.endswith(".md"))
    pulse = sorted(name for name in blobs if not name.endswith(".md"))
    failed = {item["path"] for item in report["python"]["issues"]}
    eligible = sorted(set(python) - failed)
    if failed - set(python) or any(Path(path).suffix != ".py" for path in python):
        raise ValueError("Uncertain Python coverage")
    if any(report[key]["checked"] != len(paths) for key, paths in (
        ("python", python), ("markdown", markdown), ("pulse", pulse),
    )):
        raise ValueError("Incomplete coverage")
    if report["license"]["status"] not in {"allow", "deny"} or "pyproject.toml" not in blobs:
        raise ValueError("Unverified license coverage")
    return _Digest([python, markdown, pulse, eligible])


def _Path(location: dict) -> str:
    """Decode an already validated SARIF path for internal matching."""

    return unquote(location["physicalLocation"]["artifactLocation"]["uri"], errors="strict")


def _Keys(results: list[dict], blobs: dict[str, str]) -> list[list]:
    """Invalidate a match if either location is sensitive or either source changed."""

    sensitive = {_Path(x["locations"][0]) for x in results if x["ruleId"] == "possible-secret"}
    keys = []
    for result in results:
        places = result["locations"] + result.get("relatedLocations", [])
        paths = [_Path(place) for place in places]
        key = None
        if sensitive.isdisjoint(paths):
            key = _Digest([result, [blobs[path] for path in paths]])
        keys.append([result["ruleId"], key])
    return keys


def Baseline(before: Snapshot | None, after: Snapshot | None, report: dict, sarif: dict,
             source: str, license_id: str) -> str:
    """Return a bounded canonical record or no comparison, without changing the verdict."""

    if before is None or before != after:
        return ""
    run = sarif["runs"][0]
    if len(run["results"]) > 10000:
        return ""
    try:
        record = {
            "format": "code-pulse-review-1", "repository": before.repository,
            "revision": before.revision, "parent": before.parent,
            "policy": _Digest([source, license_id, report["pulse"]["max_complexity"],
                               list(sys.version_info[:3]), "ruff-0.17.6", run["tool"]["driver"]]),
            "rules": [rule["id"] for rule in run["tool"]["driver"]["rules"]],
            "coverage": _Coverage(report, before.blobs),
            "total": len(run["results"]), "rows": _Keys(run["results"], before.blobs),
        }
    except (ValueError, KeyError):
        return ""
    raw = json.dumps(record, separators=(",", ":"))
    return raw if len(raw) <= _MAX_BYTES else ""
