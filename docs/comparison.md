# Compare two reports offline

This development feature works in new HTML reports. The published v1.1.0 report has no comparison record. Keep using the existing workflow and gate. No new Action input is required.

## Review a change

1. Open a trusted report for the **first parent** of the current commit. Expand **Compare with a baseline** and **Save this report for a later comparison**. Save the JSON and copy its SHA-256 from that trusted report.
2. In the current HTML, check the full **Expected base** revision. Select the previous JSON, paste the trusted digest and choose **Compare**. Starting a comparison clears existing filters. A digest only verifies the bytes. Establish trust in the original run separately. Someone who supplies both the record and its digest can change both.
3. Read the counts, then choose **New and unclassified only** to hide unique previous matches. The filter works together with search and sorting. **Clear comparison**, **Reset view** or reloading the file restores the full list. No comparison state is saved.

A SHA-256 mismatch, incompatible record or incomplete evidence leaves all results available. If comparison is unavailable, review the original report. A browser with local file and Web Crypto support is required for import. With scripts disabled, native disclosures still show the original findings.

## How to read the labels

- **Previously seen** — One identical occurrence on each side. The rule, message, level, primary and related locations, ranges and Git blobs all match.
- **New** — A unique, unredacted current occurrence for a rule with no previous findings.
- **Unclassified** — Repeated matches, redacted locations, or a changed occurrence for a rule that already had findings. These stay visible in the focused view.

Editing a file can make even an unchanged line uncertain. There is no line mapping or inference that earlier findings were fixed. Moving or adding files can invalidate the entire comparison. Totals and the original status always describe the full run. The view cannot change the gate, outputs, ZIP, JSON or SARIF.

## What the report can verify

- The producer uses the pinned 0.4.166 profile. It verifies the checkout against the GitHub revision before and after checks, reads the first parent locally, and verifies the index and regular source files against tracked Git blobs. A root commit can export a baseline. Legacy runs, missing GitHub identity and uncertain checkouts cannot provide evidence.
- The versioned record binds the GitHub server, repository ID and name, both revisions, quality source, Action and rule metadata, Python and Ruff versions, complexity limit and license policy. Both reports must cover the same paths and lint-eligible Python files, with assessed license coverage. A pull request merge commit compares to its first parent. Older or unrelated revisions are rejected even if their findings match.
- Evidence is limited to 12,000 tracked inputs and 64 MiB of source per snapshot. Imports require the exact exported UTF-8 JSON bytes, up to 1 MiB and 10,000 rows. No network, project code, history download or third-party library is required for comparison.
- The comparison record contains digests and rule IDs. Any result touching a file flagged for a possible secret has no match key. Treat the record as private, since digests can reveal equality. Keep machine-readable reports private too. They can contain locations.
