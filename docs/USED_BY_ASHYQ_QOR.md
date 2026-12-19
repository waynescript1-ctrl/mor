# Used by Ashyq Qor

The five Ashyq Qor documents sealed in one batch on Zcash testnet, back to the [README](../README.md).
Ashyq Qor, our sister project, is a public fund on Zcash testnet: donations, votes and payouts are recounted from a viewing key, and it publishes a quarterly report and paid AI reports. The weak point of any published report is that it can be edited quietly afterwards. Mör seals the fund's documents as one batch, so a donor or an auditor who is given one report and its proof can check that this exact report is the one the fund had at that block, without receiving the others.

What was sealed, on 2026-12-19, by the same dedicated sealer wallet as above (not a fund or donor wallet):

| Document (in [`examples/ashyq-qor-q4/documents`](../examples/ashyq-qor-q4/documents)) | What it is |
|---|---|
| `quarterly-0-4761185.md`, `quarterly-0-4761185.csv` | quarterly report: incoming, decisions, payouts, flags, audit 8/8, made with `python -m tools quarterly --from-export docs/runs/live-run-2.audit.json` in ashyq-qor |
| `live-run-2.audit.json` | the fund's public audit export the report is computed from |
| `paid-report-live.reports.txt`, `paid-report-live.books.txt` | the two paid AI reports delivered on testnet and the fund's books for them |

| | |
|---|---|
| Memo | `MOR1\|a18fde3559484d5bfd7c31fab8ecf8b073c3b7120d560d55d3ae0638e5ae9f84\|B5` (Merkle root of 5 salted commitments) |
| Transaction id | `975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080` |
| Block height | **4762217** (Zcash testnet), block time 2026-12-19 11:24:25 UTC |
| Proofs | [`examples/ashyq-qor-q4/proofs`](../examples/ashyq-qor-q4/proofs): one per document, with tx and height |
| Verification log | [`examples/ashyq-qor-q4/verify-testnet.txt`](../examples/ashyq-qor-q4/verify-testnet.txt): `SEALED` for all 5, `NOT FOUND` for the report with its closing balance changed by 0.001 ZEC |
| Independent check | [`docs/runs/independent-verify-2026-12-19.txt`](runs/independent-verify-2026-12-19.txt): the same, read through a separate watch-only wallet built from the published UFVK only |
| Seal list | [`examples/ashyq-qor-q4/seals.testnet.json`](../examples/ashyq-qor-q4/seals.testnet.json) |

Check one document, offline, with nothing else:
```
python -m mor verify examples/ashyq-qor-q4/documents/quarterly-0-4761185.md \
       --proof examples/ashyq-qor-q4/proofs/quarterly-0-4761185.md.mor-proof.json
```
or open `web/index.html`, drop the document and choose its proof: the page answers "This exact document is in the sealed batch", with the leaf, the root, and the tx and height the proof records; load the seal list as well (or run `mor verify ... --ufvk-file proof/sealer.ufvk.txt --chain zecd`) to confirm the tx and height against the chain. How it was made:
```
python -m mor batch examples/ashyq-qor-q4/documents --salt --proofs examples/ashyq-qor-q4/proofs --chain zecd --rpc http://127.0.0.1:18292/
python -m mor proofs examples/ashyq-qor-q4/documents.mor-batch.json --ufvk-file proof/sealer.ufvk.txt --out examples/ashyq-qor-q4/proofs --chain zecd --rpc ...
```
Honest notes: the documents are copies (line endings normalized to LF; `examples/** -text` keeps the bytes exact in git); this first batch was sealed by hand with the commands above; three more seals followed (listed in [PROOF.md](../PROOF.md#every-seal-of-the-wallet)): two by ashyq-qor's own `python -m tools seal`, which calls Mör (its period 2026-Q4 and its live donation path), still started by a person at the end of a period, and one, the committee's dispute reasoning of its live run 3, with `mor batch` directly. The batch was then checked again through a **new watch-only wallet** made from the published viewing key alone (`morindep`, not the sealer's wallet): all 5 `SEALED`, the tampered report `NOT FOUND`, `mor who` matches the transaction, and that wallet's own export contains every published seal ([`docs/runs/independent-verify-2026-12-19.txt`](runs/independent-verify-2026-12-19.txt); the commands are the section 5 route with `--name morindep --port 18312`). Because these documents are public anyway, the batch manifest with all salts is published too ([`documents.mor-batch.json`](../examples/ashyq-qor-q4/documents.mor-batch.json)); for private documents keep the manifest private and hand out only proofs.
