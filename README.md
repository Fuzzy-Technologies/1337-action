# 1337 Code Pulse

Review Python code, spot repeated functions and flag possible embedded secrets
in a pull request. Open the interactive HTML report from the run summary.
No project code is executed.

[Add to your workflow](#quick-start) · [Action definition](action.yml) · [Acceptance runs](https://github.com/Fuzzy-Technologies/1337-action/actions/workflows/action-tests.yml) · [1337](https://github.com/Fuzzy-Technologies/1337)

[![1337 Code Pulse sample report with a complexity warning, a duplicate, an unused import and a possible secret](docs/code-pulse.png)](docs/code-pulse.png)

*Demo with synthetic inputs. Click the image to enlarge it.*

## Quick start

Already using a GitHub-hosted Ubuntu runner? After checkout, add one step.

```yaml
- uses: Fuzzy-Technologies/1337-action@v1
```

For a complete example, save this as `.github/workflows/1337-quality.yml`.
Choose the SPDX identifier allowed by your project.

```yaml
name: 1337 Code Pulse
on: [pull_request, workflow_dispatch]

permissions:
  contents: read

jobs:
  quality:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - uses: Fuzzy-Technologies/1337-action@v1
        id: quality
        with:
          allowed-license: 'Apache-2.0'
```

## Read the report

Open **Actions → workflow run → Summary → Open HTML report** while signed in.
The report groups findings by category and severity. Search by file, filter
by rule, and follow links to the checked revision. Duplicate findings link
to both functions. All findings remain readable without JavaScript.

GitHub retains a standalone HTML file and a ZIP with `1337-quality.html`,
`1337-quality.sarif` (SARIF 2.1.0) and `1337-quality.json`. Both expire under
the repository's retention policy. If your browser downloads the file,
open the saved HTML locally. No Pages deployment or third-party viewer is required.

## Checks

- **Python** covers syntax and seven Ruff rules for unused imports and variables,
  redefinitions, undefined names, mutable defaults, calls in defaults and loop
  variable capture. The selected rules are F401, F811, F821, F841, B006, B008 and
  B023. Ruff 0.17.6 runs in isolation without project configuration or inline suppressions.
- **Complexity** reports Python functions over the configured McCabe limit (C901).
- **Duplicates** compares exact syntax trees of nontrivial Python function bodies.
  It ignores formatting, comments and docstrings. Renamed variables can change a match.
- **Possible secrets** flags likely embedded literals and private key headers in
  tracked Python and UTF-8 configuration files (JSON, TOML, YAML, INI, properties
  and dotenv). Only locations and rule metadata are retained. Review hits privately.
  This heuristic can miss secrets or flag examples. It never tests credentials
  or searches Git history.
- **Markdown** checks table alignment. **License** compares the root
  `pyproject.toml` declaration with your policy. Missing metadata is `not_assessed`.

Only supported tracked files in the working tree are checked. Runtime behavior,
dependency vulnerabilities and untracked files are outside coverage.

## Inputs

- `version` defaults to `0.4.166`. It selects the pinned 1337 quality source
  independently of the action tag and Python package. An explicit `0.4.164`
  keeps the original syntax, Markdown and license checks. Omit that old pin
  to enable the extended checks. Unsupported versions fail.
- `allowed-license` defaults to `Apache-2.0`. Supply a single SPDX identifier.
- `max-complexity` defaults to `10`. Use 1–100 with the extended checks.
- `fail-on-findings` defaults to `false`. Set it to `true` to fail the step after
  saving both artifacts. A tool failure or missing coverage fails independently.
- `upload-sarif` defaults to `false`. Enable it on trusted runs with GitHub
  Code Scanning available and the following job permissions. Fork PRs can
  have a read-only token. Do not give untrusted code write access.

```yaml
permissions:
  contents: read
  actions: read
  security-events: write
```

Use `@v1` for compatible updates or `@v1.1.0` for this release. The action sets
up Python 3.13 and installs the pinned Ruff wheel with hash verification on
GitHub-hosted Ubuntu. Installation requires network access. The checks run locally.

## Outputs

Read `steps.quality.outputs` after the step. Use `html-url` for the standalone
report, `html-artifact-id` and `html-artifact-name` for automation, and
`artifact-url`, `artifact-id` and `artifact-name` for the ZIP.
`findings-count`, `html-file` and `sarif-file` expose the count and local paths.

The [older reusable workflow](.github/workflows/1337-quality.yml) produces JSON only.
