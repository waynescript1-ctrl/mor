# Proof: real Zcash testnet transactions

Everything here ran on the public Zcash **testnet** on 2026-12-19 from one dedicated sealer wallet made only
for seals (viewing key [`proof/sealer.ufvk.txt`](proof/sealer.ufvk.txt), fingerprint `cd34007cf666d89c`,
birthday [`proof/sealer.birthday.txt`](proof/sealer.birthday.txt) = 4761985). A seal is a shielded
transaction to the wallet's own address, so an explorer shows only an ordinary shielded transaction: the
memo, and the hash in it, are readable only with the viewing key.

## The two seals

| | Seal 1: one file | Seal 2: batch of 5 documents |
|---|---|---|
| Transaction | [`dacf40f5…73b4`](https://testnet.zcashexplorer.app/transactions/dacf40f5e30d0ce08d5f9e69baa09e75bdd70ccfcfd6cdc9946b7ba0bf2773b4) | [`975cd7e7…c080`](https://testnet.zcashexplorer.app/transactions/975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080) |
| Full txid | `dacf40f5e30d0ce08d5f9e69baa09e75bdd70ccfcfd6cdc9946b7ba0bf2773b4` | `975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080` |
| Block | [4762100](https://testnet.zcashexplorer.app/blocks/4762100), 2026-12-19 10:34:10 UTC | [4762217](https://testnet.zcashexplorer.app/blocks/4762217), 2026-12-19 11:24:25 UTC |
| Memo (on chain, encrypted) | `MOR1\|1ae63081a6af993b5c00de78206e36655cfdc60b7dd872c8cbcb59a6d36a0e4d` | `MOR1\|a18fde3559484d5bfd7c31fab8ecf8b073c3b7120d560d55d3ae0638e5ae9f84\|B5` |
| What it sealed | [`proof/sealed-on-testnet.txt`](proof/sealed-on-testnet.txt) (404 bytes, sha256 = the digest in the memo) | the Merkle root of the 5 salted documents below |
| Proof files | [`proof/verify-testnet.txt`](proof/verify-testnet.txt), [`proof/seals.testnet.json`](proof/seals.testnet.json) | [`examples/ashyq-qor-q4/proofs/`](examples/ashyq-qor-q4/proofs), [`verify-testnet.txt`](examples/ashyq-qor-q4/verify-testnet.txt), [`seals.testnet.json`](examples/ashyq-qor-q4/seals.testnet.json) |

Explorer link pattern (the one the web page uses): `https://testnet.zcashexplorer.app/transactions/<txid>`
and `https://testnet.zcashexplorer.app/blocks/<height>`.

### Seal 2: the five documents (leaf order = sorted by name)

| Leaf | Document | Salted commitment (leaf input) |
|---|---|---|
| 1 | `live-run-2.audit.json`: the fund's public audit export the quarterly report is computed from | `0f8054421a9ce34a6b448a713244a10d17939680ea3ba6ebf698e42d4ac6c464` |
| 2 | `paid-report-live.books.txt`: the fund's books for the two paid AI reports | `14a8dfc78906f159dfb208a5b839c4e35b55e2acde425a459091f8a0f4e76fc8` |
| 3 | `paid-report-live.reports.txt`: the two paid AI reports delivered on testnet | `ea43c68719c105c483012b1bb815ed38f077ab5721a2f2c1f54bab37986321c2` |
| 4 | `quarterly-0-4761185.csv`: the quarterly report as a table | `195284a526e0492bd36c2ede36a32584c898acd3e478157a5e90277755e9f623` |
| 5 | `quarterly-0-4761185.md`: the quarterly report | `33c31e7452c7099d2c1d55a0e3cdd04d15d20806395de41b96f807f5c666d6fa` |

The documents are in [`examples/ashyq-qor-q4/documents/`](examples/ashyq-qor-q4/documents), the salts in
[`documents.mor-batch.json`](examples/ashyq-qor-q4/documents.mor-batch.json) (published because these
documents are public anyway). `tests/test_vectors.py::test_real_testnet_batch_is_reproduced` recomputes the
root and the memo from them.

## One more transaction on the same wallet, not a seal

[`9f76e7ed…3817`](https://testnet.zcashexplorer.app/transactions/9f76e7ed02d46e7eb6901926d2b4aaf52960d4c2c45a2acec072cfa5bce23817)
is a 0.001 TAZ test payment the sealer wallet made to pay a ZIP 321 link built by our sister project
zip321-kit. Its memo is not a `MOR1` memo and `mor` ignores it. The wallet's history also holds its 0.01 TAZ
funding. A viewing key shows all of this: that is why the wallet is used for nothing else.

## What the independent check found

[`docs/runs/independent-verify-2026-12-19.txt`](docs/runs/independent-verify-2026-12-19.txt): a new
watch-only wallet (`morindep`) built from the published viewing key alone listed the batch transaction as a
`send` and a `receive` row in block 4762217 (pool `ironwood`, the pool payments to Orchard receivers land in
on today's testnet), the 5 documents were `SEALED`, the report with its closing balance changed from
0.02000000 to 0.02100000 was `NOT FOUND`, `mor who` matched the transaction, and the wallet's own export
contained every published seal. On 2026-12-19 the one-command check below was run again through a third
wallet (`morcheck`): all 5 `OK`, the changed copy rejected.

## Re-verify

### One command

```
python -m mor check-testnet --offline     # documents + proofs against the published seal list, no network
python -m mor check-testnet               # also: a separate watch-only wallet, synced from the chain
```

Offline it prints `OK` or `FAIL` per document, plus a control (a changed copy of the report must be
rejected). The second form needs WSL2 or Linux (the helper `tools/zecd_wallet.py` installs zecd 0.11.0-rc1
after checking its sha256), creates or reuses a wallet `morcheck` (port 18332) from the published viewing key
and birthday, waits until it has found the seals (about a minute), and prints the same table from what **that
wallet** reads. It keeps a random local RPC password in `~/.mor-check/rpc.env` (outside the repository), never
prints keys, and refuses names of other wallets and any wallet that can spend. Exit code 0 = all OK.

### One document, offline

```
python -m mor verify examples/ashyq-qor-q4/documents/quarterly-0-4761185.md \
       --proof examples/ashyq-qor-q4/proofs/quarterly-0-4761185.md.mor-proof.json
```
This rebuilds the root from the document and its proof (`IN BATCH`). The tx and block it prints are the proof
maker's claim until the next step. Or open `web/index.html` and press **Verify the original**; it checks the
claim against the bundled seal list and does not read the chain.

### With your own watch-only wallet (trusts nobody)

```
export ZECD_RPC_PASSWORD=<any password you choose>
python tools/zecd_wallet.py install
python tools/zecd_wallet.py --name mywatch --port 18342 init --ufvk-file proof/sealer.ufvk.txt --birthday $(cat proof/sealer.birthday.txt)
python tools/zecd_wallet.py --name mywatch --port 18342 up       # watch-only, syncs in about a minute
python -m mor verify examples/ashyq-qor-q4/documents/quarterly-0-4761185.md \
       --proof examples/ashyq-qor-q4/proofs/quarterly-0-4761185.md.mor-proof.json \
       --ufvk-file proof/sealer.ufvk.txt --chain zecd --rpc http://127.0.0.1:18342/
python -m mor who examples/ashyq-qor-q4/documents/quarterly-0-4761185.md \
       --proof examples/ashyq-qor-q4/proofs/quarterly-0-4761185.md.mor-proof.json \
       --ufvk-file proof/sealer.ufvk.txt --chain zecd --rpc http://127.0.0.1:18342/
```
Expected: `SEALED ... existed no later than block 4762217`, then `SEALED BY the wallet with viewing-key fingerprint
cd34007cf666d89c` and `TRANSACTION MATCHES`. A birthday later than 4761985 can hide the spend (`NOT FOUND`,
fails closed): use the published one. Use a wallet name not used by another wallet of yours.

### What this does not prove

That the reports are true, who wrote them, or that the wallet belongs to a given legal entity
([SECURITY.md](SECURITY.md), rows 18 and 19).
