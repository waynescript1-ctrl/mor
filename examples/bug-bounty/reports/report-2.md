DEMO DATA: an invented vulnerability report for an invented program; no real software is affected.

# Report to DEMO-BOUNTY

Advisory draft: GHSA-demo-9m4c-82tw (invented identifier)
Severity claimed: critical

A failed backup import in the example-wallet library leaves a temporary file that holds the
spending key in plain text. Proof of concept: a script that triggers the failed import and
prints the key from the leftover file.

Fix suggested: never write the key to disk during import.

Researcher: researcher-2 (fictional). Sealed with `mor seal report-2.md --salt`.
