# Code Pulse offline acceptance

Use Python 3.13 and Bash from the repository root. The fixture feeds invented finding metadata to the local report writer. It requires no checkout of the 1337 tools, package installation, credentials, or network access.

```sh
git rev-parse HEAD 'HEAD^{tree}'
python3.13 --version
python3.13 -B -S -m unittest discover -s tests
python3.13 -B -S -m tests.offline_fixture /tmp/code-pulse-review
```

Choose a new output directory for each run. Each of `clean`, `single`, and `large` has a local `summary.md`, a standalone `report.html`, and `report.zip` containing HTML, JSON, and SARIF. The 605-finding demo uses the same distribution and synthetic layout as the earlier acceptance run. Share only `Code-Pulse-605.html`, which strips external navigation and synthetic revision identifiers. Compare its SHA-256 to `Code-Pulse-605.sha256` or the digest printed by the generator.

## Browser review

1. Work offline. Open the three `report.html` files at 1440 px and 390 px. Confirm totals of **0**, **1**, and **605**. Look for a readable empty state and check for horizontal scrolling before and after expanding groups. The 605 chart and its text table show **454 complexity** and **108 duplicate code** findings.
2. In the large report, Tab to **Skip to findings** and press Enter. Tab to Search. If the report has a comparison disclosure, Tab past its summary first. Choose **Duplicate code** in the category table to see **108 matching**, **497 filtered out**, and **108 in collapsed groups**. Use Enter or Space to open a file. Its rows should become visible and only the collapsed count should change. Try severity, rule and sort controls. Expand and collapse all groups.
3. Search for a string absent from the report. Confirm **0 matching**, **605 filtered out**, and the original status and full total. Activate **Reset view** by keyboard and confirm all 605 findings match again. Change the theme, reload, and confirm that the default theme and filters return.
4. Open **Planned capabilities** from its initial closed state. Read **Planned / Not implemented**. Confirm no new result, pass status, network request, or settings on reload. Use browser DevTools to watch network activity during the review. Follow only internal links.
5. Turn JavaScript off and reopen the report. Category and file disclosures and their rows remain available via keyboard. Repeat the large-report checks on the shareable HTML. Confirm the chart links still work, and the shareable copy has no external navigation, private identifiers, or secret locations.

## Evidence and pending checks

Record the source and tree SHAs, Python and browser versions, commands, fixture counts, viewport widths, any skipped checks, the shareable digest, and the independent reviewer. For lossless output, hash the original ZIP and standalone HTML before and after using the report. The unit tests compare the two HTML copies byte for byte, verify JSON and SARIF counts and the local summary link, exercise the gate after packaging, and confirm an early tool failure publishes no outputs. Local results cover packaging and shell behavior. GitHub artifact transport and Code Scanning are outside this fixture.

## Combined exclusions and comparison

Run these checks when both review controls are present in the tree under test. Record any unavailable check as pending for that revision.

1. In the 605-finding report, filter to Duplicate code. Expect 108 matching and 497 filtered out. In **Display exclusions**, choose both the Complexity category and the High complexity rule. The preview should count 454 distinct exclusions, all already filtered out. After applying, expect 108 matching, 497 filtered out, 454 excluded, and 497 hidden by either. Opening a file should change only the collapsed count.
2. Clear the exclusions, keep the duplicate filter, and exclude both the Duplicate code category and rule. Expect 108 excluded, 605 hidden by either, and zero matching. Verify the original total, status, severity counts and coverage are still visible. Use **Select all in list**, **Select none in list**, **Undo last apply** and **Reset view** by keyboard. Reset and reload should restore all 605 findings and clear applied and draft selections. Repeat File selection on the shareable HTML. Non-sensitive files should remain eligible after source links are removed.
3. Create a separate disposable Git repository with invented content and two local commits. Generate equivalent offline reports for the first parent and its direct child using the same supported profile, thresholds, tracked-file coverage and license policy. In the child report, use the baseline JSON from the first-parent report and verify it against the SHA-256 shown in that trusted report. Confirm that a unique unchanged occurrence is **Previously seen**, a finding for a rule absent from the parent is **New**, and ambiguous or redacted locations are **Unclassified**. The three counts must sum to the full report total.
4. Select **New and unclassified only**, then apply a display exclusion. Check that the comparison view and exclusions combine without double counting. Reset should clear the comparison and exclusions and restore the full initial view. Repeat with a wrong parent, wrong repository, mismatched digest or policy, missing coverage, malformed or oversized JSON, and legacy input. Each failure should explain why comparison is unavailable and restore the complete view without changing the original status.
5. Open `single/report.html` from this guide's metadata generator. It has no Git evidence, so comparison should be unavailable when that feature is present. Before and after both comparison and exclusions, compare the original JSON, SARIF, ZIP, standalone HTML, and report and gate outcomes.
