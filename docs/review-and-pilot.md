# Reviewing a large report and planning a pilot

This is a proposal for the v1.x roadmap. The published [v1.1.0](releases/v1.1.0.md) checks the entire supported checkout. It has no baseline, exclusions or new-only input.

## A review that keeps the whole result

Start with the report total, then inspect high-severity findings and repeated rules. In a synthetic report with 605 findings, choosing the 108 duplicate findings leaves 497 filtered out. Closing a file group changes how many rows are expanded. It does not change the 108 matches. Reset should restore the full list, including any examples.

Keep the original total, severity counts, coverage, JSON, SARIF and gate outcome independent of every display option. Never put source excerpts, matched values or sensitive paths into a shared example. Restrict access to the original bundle. Its machine-readable files contain source locations.

### Proposed comparison rules

The [local comparison guide](comparison.md) covers the subset available in development, with conservative matching and explicit limits.

1. Start with all findings available. Require an explicit local baseline for the same repository, base revision, source profile, rule set, thresholds and license policy. Do not fetch history or a remote report.
2. Validate the entire baseline. Show **Comparison unavailable** and keep the full list for a missing, malformed, stale or incompatible baseline. Display both revisions and the reason when the comparison is available.
3. Match occurrences one to one. Use the rule, canonical file, range and related location when applicable. A changed line needs a verified line mapping. Without reliable evidence, label ambiguous moves, renames, repeated occurrences and redacted locations **Unclassified**. Never infer a fix from a missing or unsupported file.
4. Count **New**, **Previously seen** and **Unclassified** separately. Their sum must equal the full current count. Show unclassified findings alongside new findings by default. A zero in the new column never confers a clean report.
5. Let reviewers explicitly hide examples in the view only. Preview which groups a proposed local pattern would affect, count the union of hidden findings once, and show active filters. Keep a keyboard-accessible reset. Never discard a finding or apply an exclusion during collection.

Before implementing this design, test moved lines, repeated rules on one line, overlapping filters, threshold changes, an expired artifact, a legacy report, unavailable files and missing coverage. Compare the saved machine-readable files and the gate outcome before and after triage.

### Capabilities outside the current checks

Runtime behavior and dependency analysis are **Planned / Not implemented**. Any information panel must start closed and explain this limitation when opened. It cannot execute code, contact a service, save preferences, add a result or contribute to a pass. A future implementation requires separate scope and acceptance criteria.

## Candidate pilot

PriceGenerator and FuzzyRoutines are candidates only. The initial compatibility assessment assumes Python 3.13 and Apache-2.0 for both. Confirm those assumptions against each approved revision before adding a workflow. Verify the root `pyproject.toml` declaration, tracked formats, runner, event trust, artifact access and existing CI coverage. Missing license metadata means `not_assessed`. Syntax introduced after Python 3.13 needs separate evaluation.

After repository-specific approval, use one reviewable PR per project and the [consumer example](../.github/workflows/quickstart.yml) on approved branches only. For a v1.1.0 control, replace `@v1` with `@e0d15c7c7d020427fe13bd4e36ef88eec031082c`. Record any separately approved candidate SHA. Keep checkout credentials disabled, `contents: read`, the confirmed license and both optional flags off. Do not add a required status or upload SARIF.

For each project, sample at least five different PRs. Record elapsed time, findings beyond existing CI, reviewer-confirmed useful findings and false positives by category, missed seeded cases in a separate synthetic fixture, and report recovery after failures. Keep only aggregate counts in the pilot notes.

Proceed only when reviewers can identify useful additional findings, reports omit matched values, and a tool failure cannot look like a clean run. Stop if sensitive evidence is exposed or coverage is misleading. Remove the optional pilot workflow through review if the pilot ends. Marketplace listing, name availability, publisher agreement, tags and release approval are separate decisions.
