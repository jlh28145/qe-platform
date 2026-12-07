# Select cases by IDs and labels

Plans can select explicit `case_ids`, `include_labels`, or both. Labels are the existing case tags;
matching is exact and case-sensitive. The resolved selection is the union of explicit IDs and all
cases matching **any** included label in the same pinned Git tree. Each requested label must match
at least one case; duplicate selector labels, unknown explicit IDs and an empty selector fail with
file diagnostics. Overlap between explicit IDs and labels selects a case only once.

```yaml
schema_version: 1
kind: plan
id: labeled-smoke
title: Original fictional labeled smoke
include_labels: [smoke]
```

Add that plan beside the existing original examples, run `qe validate DIRECTORY`, then commit it
and publish `labeled-smoke` using the normal authenticated publication workflow. A working-tree
hash is a preview; publication always reads the allowlisted full Git commit. No branch name,
working-tree change, Git hook or remote reference changes an already published selection.

The snapshot retains sorted selector labels, fully resolved sorted case IDs and complete selected
case contents/digests. Later case-label changes require another commit/publication; previous plan
versions/runs remain unchanged. CLI JUnit preview uses the same resolved selection. New optional
selector metadata uses the existing schema/algorithm's canonical JSON rules. Empty include_labels
is omitted from snapshots, preserving **every original explicit-ID snapshot byte/hash**, including
the original smoke golden digest. Clients reading newly tag-selected snapshots need the updated
optional-field contract; existing explicit-plan receipts remain compatible.
