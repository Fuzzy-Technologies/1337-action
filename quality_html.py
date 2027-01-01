# SPDX-FileCopyrightText: 2026 Timur Gilmullin and Fuzzy Technologies
# SPDX-License-Identifier: Apache-2.0

"""Render a validated repository quality report as standalone HTML."""

import hashlib
import re
from collections import Counter
from dataclasses import dataclass
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import quote, unquote

_RULES = {
    "python-syntax": ("Python syntax", "correctness"),
    "ruff-F811": ("Redefined name", "lint"),
    "ruff-F821": ("Undefined name", "lint"),
    "ruff-B006": ("Mutable default argument", "lint"),
    "ruff-B008": ("Call in default argument", "lint"),
    "ruff-B023": ("Loop variable captured by a function", "lint"),
    "ruff-F401": ("Unused import", "lint"),
    "ruff-F841": ("Unused local variable", "lint"),
    "python-complexity": ("High complexity", "complexity"),
    "python-duplicate": ("Duplicate code", "duplicates"),
    "possible-secret": ("Possible secret", "secrets"),
    "markdown-table": ("Markdown tables", "documentation"),
    "project-license": ("Project license", "license"),
}
_CATEGORIES = {
    "secrets": "Potential secrets",
    "correctness": "Code correctness",
    "lint": "Python lint",
    "complexity": "Complexity",
    "duplicates": "Duplicate code",
    "documentation": "Documentation",
    "license": "License policy",
}
_LEVEL_LABELS = {"error": "Error", "warning": "Warning"}
_LICENSE_LABELS = {
    ("allow", "explicit-policy"): ("Allowed", "Matches the configured SPDX policy."),
    ("deny", "explicit-policy"): ("Denied", "The configured SPDX policy denies the declaration."),
    ("unknown", "unsupported-expression"): ("Unknown", "The declaration could not be evaluated."),
    ("unknown", "unconfigured-atoms"): ("Unknown", "The policy does not cover the declaration."),
    ("not_assessed", "pyproject-absent"): ("Not assessed", "The root pyproject.toml is absent."),
    ("not_assessed", "pyproject-untracked"): ("Not assessed", "The root pyproject.toml is untracked."),
    ("not_assessed", "license-absent"): ("Not assessed", "No license is declared in pyproject.toml."),
}
_REPOSITORY_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+")
_REVISION_PATTERN = re.compile(r"[0-9a-fA-F]{40}")
_REDACTED_PATH = "Redacted locations"


@dataclass(frozen=True)
class _Finding:
    """Hold the display-safe information used to group and render a finding."""

    rule: str
    level: str
    path: str | None
    line: int
    message: str
    location: str
    original: str
    occurrence: int


def _DisplayPath(path: str) -> str:
    """Display text in a single readable line, including paths with control characters."""

    return "".join(character if character.isprintable() else ascii(character)[1:-1] for character in path)


def _RepositoryPath(location: dict) -> str:
    """Decode a validated repository-relative location."""

    path = unquote(location["artifactLocation"]["uri"], errors="surrogateescape")
    if "\0" in path or any(part in {"", ".", ".."} for part in path.split("/")):
        raise ValueError("Invalid repository quality finding path.")

    return path


def _PositivePosition(region: dict, key: str) -> int:
    """Read a one-based source position, using zero when absent."""

    position = region.get(key)
    return position if type(position) is int and position > 0 else 0


def _RenderLocation(
    path: str | None, blob_url: str, line: int, column: int, *, show_path: bool,
) -> str:
    """Link to safe source by line or file, showing a label for redacted locations."""

    if path is None:
        return '<span class="redacted">Location redacted</span>'

    url = f"{blob_url}/{quote(path, safe='/', errors='surrogateescape')}"
    if line:
        url += f"#L{line}"

    display = _DisplayPath(path)
    position = f":{line}" if line else ""
    if line and column:
        position += f":{column}"

    label = display + position if show_path else f"Line {line}" if line else "View file"
    return (
        f'<a class="location" href="{escape(url)}" aria-label="{escape(display + position)}">'
        f'<bdi>{escape(label)}</bdi><span aria-hidden="true"> ↗</span></a>'
    )


def _SafePath(location: dict, sensitive: set[str]) -> str | None:
    """Hide a path everywhere in HTML when a possible-secret finding refers to it."""

    path = _RepositoryPath(location)
    return None if path in sensitive else path


def _RenderOriginal(result: dict, blob_url: str, sensitive: set[str]) -> str:
    """Render the original occurrence of a duplicate without exposing redacted paths."""

    if result["ruleId"] != "python-duplicate" or not result.get("relatedLocations"):
        return ""

    location = result["relatedLocations"][0]["physicalLocation"]
    path = _SafePath(location, sensitive)
    region = location.get("region", {})
    link = _RenderLocation(
        path, blob_url, _PositivePosition(region, "startLine"),
        _PositivePosition(region, "startColumn"), show_path=True,
    )
    return f'<div class="original"><span>Original occurrence</span> {link}</div>'


def _PrepareFinding(result: dict, blob_url: str, sensitive: set[str], index: int) -> _Finding:
    """Prepare a safe grouping key and redact possible-secret diagnostic text."""

    rule = result["ruleId"]
    primary = result["locations"][0]["physicalLocation"]
    path = _SafePath(primary, sensitive)
    region = primary.get("region", {})
    line = _PositivePosition(region, "startLine") if path is not None else 0
    column = _PositivePosition(region, "startColumn") if line else 0
    message = result["message"]["text"]
    if rule == "possible-secret":
        message = "Review this possible embedded secret privately. Rotate it if genuine."

    return _Finding(
        rule, result.get("level", "error"), path, line, message,
        _RenderLocation(path, blob_url, line, column, show_path=False),
        _RenderOriginal(result, blob_url, sensitive), index,
    )


def _CollectFindings(results: list[dict], blob_url: str) -> list[_Finding]:
    """Collect possible-secret paths before rendering any location."""

    sensitive = {
        _RepositoryPath(result["locations"][0]["physicalLocation"])
        for result in results
        if result["ruleId"] == "possible-secret"
    }
    return [_PrepareFinding(result, blob_url, sensitive, index) for index, result in enumerate(results)]


def _FindingRow(finding: _Finding) -> str:
    """Render one row in a file group."""

    label, category = _RULES[finding.rule]
    return (
        f'<tr class="finding" data-rule="{finding.rule}" data-category="{category}" '
        f'data-level="{finding.level}" data-line="{finding.line}" data-occurrence="{finding.occurrence}">'
        f'<td><div class="finding-heading"><span class="severity {finding.level}">'
        f'{_LEVEL_LABELS[finding.level]}</span>'
        f'<strong>{label}</strong> <code class="rule">{finding.rule}</code></div>'
        f'<p>{escape(finding.message)}</p>{finding.original}</td>'
        f'<td class="position">{finding.location}</td></tr>'
    )


def _GroupPriority(findings: list[_Finding]) -> tuple[int, int]:
    """Place groups with errors first, then higher finding counts."""

    return -sum(finding.level == "error" for finding in findings), -len(findings)


def _GroupSummary(label: str, count: int, errors: int, marker: str = "") -> str:
    """Render a disclosure summary with a stable name and current finding counts."""

    error_note = f"{errors:,} {'error' if errors == 1 else 'errors'}"
    hidden = "" if errors else " hidden"
    return (
        f'<summary>{marker}<span class="group-name"><bdi>{escape(label)}</bdi></span>'
        f'<span class="group-errors"{hidden}>{error_note}</span>'
        f'<span class="group-count" aria-label="{count:,} findings">{count:,}</span></summary>'
    )


def _RenderFile(path: str | None, findings: list[_Finding]) -> str:
    """Render a collapsed file group with every finding in its table."""

    label = _DisplayPath(path) if path is not None else _REDACTED_PATH
    ordered = sorted(findings, key=lambda item: (item.level, item.line, item.rule))
    rows = "\n".join(map(_FindingRow, ordered))
    errors = sum(finding.level == "error" for finding in findings)
    summary = _GroupSummary(label, len(findings), errors)
    return (
        f'<details class="file-group">{summary}'
        f'<table class="finding-table"><caption class="sr-only">Findings in {escape(label)}</caption>'
        '<thead><tr><th scope="col">Finding</th><th scope="col">Location</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></details>"
    )


def _RenderGroup(category: str, findings: list[_Finding]) -> str:
    """Render one category with its file groups in default priority order."""

    files: dict[str | None, list[_Finding]] = {}
    for finding in findings:
        files.setdefault(finding.path, []).append(finding)

    ordered = sorted(files, key=lambda path: (*_GroupPriority(files[path]), path or ""))
    groups = "\n".join(_RenderFile(path, files[path]) for path in ordered)
    errors = sum(finding.level == "error" for finding in findings)
    marker = f'<span class="swatch" data-category="{category}" aria-hidden="true"></span>'
    summary = _GroupSummary(_CATEGORIES[category], len(findings), errors, marker)
    return (
        f'<details class="category-group" id="group-{category}">{summary}'
        f'<div class="file-groups">{groups}</div></details>'
    )


def _RenderGroups(findings: list[_Finding]) -> str:
    """Render collapsed categories in priority order for the script-free report."""

    groups: dict[str, list[_Finding]] = {}
    for finding in findings:
        groups.setdefault(_RULES[finding.rule][1], []).append(finding)

    ordered = sorted(groups, key=lambda category: (*_GroupPriority(groups[category]), _CATEGORIES[category]))
    return "\n".join(_RenderGroup(category, groups[category]) for category in ordered)


def _BreakdownRow(category: str, count: int, total: int) -> str:
    """Render a nonzero category and its share of the full finding count."""

    share = escape("<0.1%") if count / total < 0.0005 else f"{count / total:.1%}"
    return (
        f'<tr><th scope="row"><a href="#group-{category}" data-jump="{category}">'
        f'<span class="swatch" data-category="{category}" aria-hidden="true"></span>'
        f'{_CATEGORIES[category]}</a></th><td>{count:,}</td><td>{share}</td></tr>'
    )


def _CategoryBreakdown(categories: Counter[str], total: int) -> tuple[str, str]:
    """Derive accessible table rows and chart stops from the same category totals."""

    if not total:
        return '<tr><th scope="row">All categories</th><td>0</td><td>0%</td></tr>', "var(--line)"

    rows = []
    stops = []
    cursor = 0
    for category in _CATEGORIES:
        count = categories[category]
        if count:
            rows.append(_BreakdownRow(category, count, total))
            start = cursor / total
            cursor += count
            stops.append(f"var(--{category}) {start:.8%} {cursor / total:.8%}")

    # Explicit angles also cover a report with just one category.
    return "\n".join(rows), f"conic-gradient({', '.join(stops)})"


def _Options(choices: dict[str, str], present: set[str]) -> str:
    """Render fixed, escaped choices for a finding filter."""

    return "\n".join(
        f'<option value="{escape(value)}">{escape(label)}</option>'
        for value, label in choices.items() if value in present
    )


def _Metric(label: str, value: str, description: str = "") -> str:
    """Render a coverage term and its value, with optional detail."""

    detail = f"<span>{escape(description)}</span>" if description else ""
    return f'<div class="metric"><dt>{label}</dt><dd><strong>{escape(value)}</strong>{detail}</dd></div>'


def _Coverage(report: dict) -> tuple[int, str]:
    """Summarize the scoped coverage for both report contracts."""

    python_count, markdown_count = report["python"]["checked"], report["markdown"]["checked"]
    pulse = report.get("pulse")
    total = markdown_count + (pulse["checked"] if pulse is not None else python_count)
    metrics = [
        _Metric("Python syntax", f"{python_count:,}"),
        _Metric("Markdown tables", f"{markdown_count:,}"),
    ]
    if pulse is not None:
        metrics.extend([
            _Metric("Code Pulse files", f'{pulse["checked"]:,}'),
            _Metric("Complexity limit", f'{pulse["max_complexity"]:,}'),
        ])

    license_result = report["license"]
    label, reason = _LICENSE_LABELS[license_result["status"], license_result["reason"]]
    metrics.append(_Metric("Project license", label, reason))
    return total, "\n".join(metrics)


def _Comparison(record: str) -> str:
    """Inline a generated, inert record and its independent export checksum."""

    if not record or any(c in record for c in "<>&"):
        return (
            '<details id="comparison"><summary>Compare with a baseline</summary>'
            '<p class="compare-body">Comparison unavailable. Use the current profile on a clean GitHub '
            'checkout with complete coverage and an assessed license. All findings remain available.</p></details>'
        )

    template = Path(__file__).with_name("quality_compare.html").read_text(encoding="utf-8")
    digest = hashlib.sha256(record.encode()).hexdigest()
    return template.replace("@@digest@@", digest).replace("@@record@@", record)


def BuildHtml(report: dict, sarif: dict, repository: str, revision: str, *, baseline: str = "") -> str:
    """Render the validated quality report and SARIF generated from it."""

    if not _REPOSITORY_PATTERN.fullmatch(repository) or repository.split("/")[1] in {".", ".."}:
        raise ValueError("Invalid GitHub repository for the HTML report.")

    if not _REVISION_PATTERN.fullmatch(revision):
        raise ValueError("The HTML report requires a full Git commit SHA.")

    repository_url = f"https://github.com/{repository}"
    blob_url = f"{repository_url}/blob/{revision}"
    findings = _CollectFindings(sarif["runs"][0]["results"], blob_url)
    levels = Counter(finding.level for finding in findings)
    categories = Counter(_RULES[finding.rule][1] for finding in findings)
    rows, chart = _CategoryBreakdown(categories, len(findings))
    total_count, metrics = _Coverage(report)
    passed = report["status"] == "pass"
    template = Template(Path(__file__).with_name("quality.html").read_text(encoding="utf-8"))

    return template.substitute(
        comparison=_Comparison(baseline),
        repository=repository,
        repository_url=repository_url,
        revision=revision,
        short_revision=revision[:12],
        status="Passed" if passed else "Changes needed",
        status_class="pass" if passed else "fail",
        total_count=f"{total_count:,}",
        metrics=metrics,
        finding_count=f"{len(findings):,}",
        finding_summary="1 finding" if len(findings) == 1 else f"{len(findings):,} findings",
        error_count=f'{levels["error"]:,}',
        warning_count=f'{levels["warning"]:,}',
        chart=chart,
        category_summary=rows,
        groups=_RenderGroups(findings),
        empty_visibility="hidden" if findings else "",
        findings_visibility="" if findings else "hidden",
        privacy_visibility="" if categories["secrets"] else "hidden",
        rule_options=_Options({rule: label for rule, (label, _) in _RULES.items()}, {f.rule for f in findings}),
        category_options=_Options(_CATEGORIES, set(categories)),
        level_options=_Options(_LEVEL_LABELS, set(levels)),
    )
