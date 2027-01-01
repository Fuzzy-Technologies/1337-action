# Display exclusions

Open **Display exclusions** in an offline report with findings. Choose existing categories,
rules or files. Selections carry across lists. **Select all in list** and **Select none in
list** affect the current list only. Redacted locations cannot be selected by file.

Review the preview before selecting **Apply exclusions**. Overlapping selections count a
finding once. **Filtered out** counts findings removed by the current filters.
**Excluded by selection** counts findings covered by the applied exclusions, including
any already filtered out. **Hidden by either** counts their union. Matching findings in
closed groups still count as matches.

Use **Undo last apply** to restore the preceding exclusions or **Reset view** to clear
filters and exclusions together. Reloading also starts with no exclusions. The original
report status, total, coverage, JSON, SARIF and workflow gate stay independent of this view.
