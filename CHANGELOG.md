# 1337 Code Pulse Changelog

## Unreleased

- Group findings by category and file in the offline HTML report. Add an accessible
  breakdown, search, severity filters, sorting and counts for filtered and collapsed
  findings.
- Redact links and paths to files flagged for possible secrets throughout the HTML report.

# Major 1

## Minor 1.1

### Patch 0 — v1.1.0 — 2026-12-27

#### Digest

1337 Code Pulse opens the interactive report directly from the run summary.

#### Added

- Retain a standalone HTML artifact alongside the original three-file ZIP.
- Add seven Ruff rules, configurable McCabe complexity, duplicate function
  locations and redacted checks for possible embedded secrets.
- Verify report downloads and opt-in SARIF processing in CI.

#### Changed

- Default to quality source 0.4.166. Explicit 0.4.164 keeps the original checks.
- Use 1337 Code Pulse in reports and the `1337-code-pulse` Code Scanning category.

## Minor 1.0

### Patch 0 — v1.0.0 — 2026-12-22

#### Digest

The first standalone action checks tracked Python syntax, Markdown table
alignment and the license declaration in the root Python project metadata.

#### Added

- Open a self-contained HTML report with a theme switch, filters and links to source lines.
- Download SARIF 2.1.0 and JSON with the HTML report.
- Choose independently whether to publish quality results to GitHub Code Scanning
  and whether findings should fail a job after the artifact is saved.
