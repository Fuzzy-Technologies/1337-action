# Code Pulse action reference

Start with the [Quick start](../README.md#quick-start) or copy the [workflow example](../.github/workflows/quickstart.yml). This reference covers [v1.1.0](releases/v1.1.0.md) and its legacy check source.

## Runner and permissions

Use a GitHub-hosted Ubuntu runner on GitHub.com with the repository checked out first. The action sets up Python 3.13 and fetches a pinned revision of the 1337 quality tools. With the default source it installs the pinned, hash-verified Ruff 0.17.6 wheel in an isolated environment. Setup requires network access. The static checks run on the runner and do not execute project code. Windows, macOS, self-hosted runners and GitHub Enterprise Server are outside the verified setup.

The example grants `contents: read` for checkout. It does not need a custom token or secret. SARIF stays in the artifact unless you enable `upload-sarif`.

## Inputs

All inputs are optional.

| Input              | Default      | Behavior                                                                                 |
| ------------------ | ------------ | ---------------------------------------------------------------------------------------- |
| `version`          | `0.4.166`    | Selects the default checks or the legacy `0.4.164` source. Other values fail validation. |
| `allowed-license`  | `Apache-2.0` | Sets the single allowed SPDX identifier for the root project license.                    |
| `max-complexity`   | `10`         | Accepts an integer from 1 to 100. A custom value requires source `0.4.166`.              |
| `fail-on-findings` | `false`      | Set to `true` to fail the action after saving reports when there are findings.           |
| `upload-sarif`     | `false`      | Set to `true` to send the report to GitHub Code Scanning.                                |

The `version` input selects the check source independently of the action release in `uses:`. `@v1` follows compatible releases, `@v1.1.0` pins a release tag, and a full commit SHA pins the action code.

- [v1.0.0](releases/v1.0.0.md) accepts only source `0.4.164`. It checks Python syntax, Markdown tables and the project license, then saves one ZIP artifact.
- v1.1.0 defaults to source `0.4.166`, which adds Ruff, complexity, duplicate-function and possible-secret findings. Use `0.4.164` to keep the original checks and still get the new artifact and summary links. If you already gate on findings, compare the extended results before changing an explicit legacy pin. The SARIF tool name and Code Scanning category changed in v1.1.0.
- The [older reusable workflow](../.github/workflows/1337-quality.yml) is a separate integration that produces JSON only.

## Check coverage

The action checks supported tracked files in the working tree, including files outside the pull request diff. The default Ruff source runs seven selected rules in isolation without reading project configuration or inline suppressions. The rules check unused imports (`F401`), redefinitions (`F811`), undefined names (`F821`), unused variables (`F841`), mutable defaults (`B006`), calls in defaults (`B008`) and loop variable capture (`B023`). Complexity uses McCabe's `C901` rule. Duplicate detection compares nontrivial function bodies, ignoring comments, formatting and docstrings.

Possible-secret checks look for likely embedded literals and private key headers in tracked Python files and supported UTF-8 configuration files (JSON, TOML, YAML, INI, properties and dotenv). Reports retain locations and rule metadata with matched values omitted. Review possible secrets privately. The checks can miss secrets or flag examples and never try to validate credentials. Git history, dependency vulnerabilities and runtime behavior are outside scope.

License assessment uses the tracked root `pyproject.toml`. If the file or its license declaration is missing, the check reports `not_assessed`. Use the run summary's coverage counts and license status when interpreting a clean result.

## Reports and failures

- In the run **Summary**, use **Open HTML report** or **Download HTML, SARIF and JSON**. Under **Artifacts**, download the standalone HTML or the ZIP containing `1337-quality.html`, `1337-quality.sarif` (SARIF 2.1.0) and `1337-quality.json`. Sign in to GitHub with read access to the repository to download artifacts. Reports expire under the repository's [retention policy](https://docs.github.com/en/actions/tutorials/store-and-share-data#configuring-a-custom-artifact-retention-period).
- Open the saved HTML in your browser. Findings remain readable offline. Links to source lines open the checked revision on GitHub and need connectivity and repository access. Treat file paths in downloaded reports as repository data.
- A completed run can find issues and still pass the action step when findings are advisory. The JSON `status` field describes the check result. It can be `fail` even when the action step succeeds. Turning on `fail-on-findings` fails the step after reporting any findings, regardless of their severity.
- Invalid inputs, tool errors or no assessed inputs can fail the step before there is a complete report to upload. If an upload fails partway through, check **Artifacts** for files already uploaded and inspect the step log. An error in optional Code Scanning upload occurs after the reports are saved.

## Examples

### Fail on findings

Start from the [workflow example](../.github/workflows/quickstart.yml) and add these inputs to the Code Pulse step. A limit of `8` is stricter than the default of `10`.

```yaml
with:
  max-complexity: '8'
  fail-on-findings: 'true'
```

### Upload SARIF to GitHub Code Scanning

For an authorized run with [GitHub Code Scanning available](https://docs.github.com/en/code-security/how-tos/find-and-fix-code-vulnerabilities/integrate-with-existing-tools/upload-sarif-file), set `upload-sarif: 'true'` on the action step and use these job permissions. The v1.1.0 upload category is `1337-code-pulse`. Keep the upload off if your fork pull requests use a read-only token.

```yaml
permissions:
  contents: read
  actions: read
  security-events: write
```

## Outputs

With `id: quality`, read the following from `steps.quality.outputs` after the action step.

- `findings-count` is the total count across all checks in the report.
- `html-url`, `html-artifact-id` and `html-artifact-name` identify the standalone HTML artifact.
- `artifact-url`, `artifact-id` and `artifact-name` identify the three-file ZIP.
- `html-file` and `sarif-file` point to local files on the runner.

The [action definition](../action.yml) lists all inputs and outputs.
