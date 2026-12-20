DEMO DATA: an invented vulnerability report for an invented program; no real software is affected.

# Report to DEMO-BOUNTY

Advisory draft: GHSA-demo-7x2q-41kf (invented identifier)
Severity claimed: critical

The example-wallet library writes the unencrypted spending key to a temporary file while
importing a backup, and does not delete it when the import fails. Any local user can read it.

Steps: start an import of a backup with a wrong password, then list the temporary folder.
Fix suggested: keep the key in memory only; if a file is needed, create it with mode 600 and
remove it in a finally block.

Researcher: researcher-1 (fictional). Sealed with `mor seal report-1.md --salt` before telling anyone.
