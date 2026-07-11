## <n>) Delta Review Trace

- Prior review ID: <stable prior review identifier>
- Prior contract status: <locked / amended>
- Changed artifacts: <changed file, figure, table, result, dataset, code, or proof IDs>
- Affected claim IDs: <claim IDs re-evaluated in this delta>
- Prior open finding IDs: <all prior open finding IDs, or none>
- Resolved finding IDs: <resolved prior IDs, or none>
- New finding IDs: <new IDs, or none>
- Carried-forward finding IDs: <unchanged open prior IDs, or none>
- Stale finding IDs: <prior IDs no longer assessable, or none>
- Evidence delta: <new, removed, or changed evidence and its decision effect>

Use comma-separated stable IDs. `none` is allowed only when an ID list is truly
empty; it is forbidden for Changed artifacts, Affected claim IDs, and Evidence
delta. Partition every prior open finding exactly once into Resolved,
Carried-forward, or Stale. Resolved, New, Carried-forward, and Stale IDs must be
unique within each list and mutually exclusive across lists.
