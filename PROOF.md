# Proof: real Zcash testnet transactions

Everything here ran on the public Zcash **testnet** on 2026-12-19 (seals 9 to 20 on 2026-12-20) from one dedicated sealer wallet made only
for seals (viewing key [`proof/sealer.ufvk.txt`](proof/sealer.ufvk.txt), fingerprint `cd34007cf666d89c`,
birthday [`proof/sealer.birthday.txt`](proof/sealer.birthday.txt) = 4761985). A seal is a shielded
transaction to the wallet's own address, so an explorer shows only an ordinary shielded transaction: the
memo, and the hash in it, are readable only with the viewing key.

## Every seal of the wallet

Eight seals, all from this wallet (the seal list exported from it after the last one is
[`proof/seals.testnet.json`](proof/seals.testnet.json), also copied into `examples/certificates/` and
`examples/statement/`; the list exported at 17:54:58 UTC after seal 5 is
[`examples/ashyq-qor-run3-dispute/seals.testnet.json`](examples/ashyq-qor-run3-dispute/seals.testnet.json);
every `seals.testnet.json` here carries the fingerprint `cd34007cf666d89c`). Seals 6 to 8 were made on
2026-12-19 after 21:00 UTC for the Category III ideas (certificates, sealed submissions, selective disclosure):

| # | Transaction | Block (UTC) | Memo | What was sealed | Who used it | Files here |
|---|---|---|---|---|---|---|
| 1 | [`dacf40f5…73b4`](https://testnet.zcashexplorer.app/transactions/dacf40f5e30d0ce08d5f9e69baa09e75bdd70ccfcfd6cdc9946b7ba0bf2773b4) | 4762100 (10:34:10) | `MOR1\|1ae63081…0e4d` | one file, `proof/sealed-on-testnet.txt` | Mör's own first live seal (`mor seal`) | [`proof/`](proof) |
| 2 | [`975cd7e7…c080`](https://testnet.zcashexplorer.app/transactions/975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080) | 4762217 (11:24:25) | `MOR1\|a18fde35…9f84\|B5` | batch of 5: Ashyq Qor quarterly report (md, csv), its audit export, two paid AI reports and their books | Ashyq Qor, sealed with `mor batch` from this repository | [`examples/ashyq-qor-q4/`](examples/ashyq-qor-q4) |
| 3 | [`85baacf9…f89d`](https://testnet.zcashexplorer.app/transactions/85baacf915970db92a149750a0feb67757f2c200747417d6b3a4a8f0b369f89d) | 4762782 (15:10:11) | `MOR1\|48a672f3…c662\|B7` | batch of 7, Ashyq Qor period `2026-Q4`: quarterly report of the live round (md, csv), its audit export, public books of the paid reports, delivered report texts and their books, the ZCG replay report | Ashyq Qor's own `python -m tools seal`, which calls Mör ([SEALING.md](https://github.com/waynescript1-ctrl/ashyq-qor/blob/main/docs/SEALING.md)) | [`examples/ashyq-qor-2026-q4/`](examples/ashyq-qor-2026-q4) |
| 4 | [`664ba365…4bc7`](https://testnet.zcashexplorer.app/transactions/664ba365f4461601a49533c48dd9bf7a53108103ee2dc1b126cd7dd050a64bc7) | 4763093 (17:22:04) | `MOR1\|0ce9dd23…2573\|B4` | batch of 4, period `2026-Q4-path-live`: the fund's export holding the donation `37dad241…` (block 4763020, paid from Unstoppable KZ), the auditor's view, the quarterly report of blocks 4762253..4763084 (md, csv) | Ashyq Qor, `python -m tools seal`: step 5 of one live donation ([PATH_LIVE.md](https://github.com/waynescript1-ctrl/ashyq-qor/blob/main/docs/PATH_LIVE.md)) | [`examples/ashyq-qor-path-live/`](examples/ashyq-qor-path-live) |
| 5 | [`f3fc8270…6eb3`](https://testnet.zcashexplorer.app/transactions/f3fc827004a33d5175bfec89c2ddd4ee3fa3a3d42207398482c50f2932f26eb3) | 4763167 (17:53:48) | `MOR1\|3f4971a0…b6fa\|B1` | batch of 1: the committee's written reasoning on a donor's dispute of payout M1 (decision `uphold`) | Ashyq Qor live run 3: the committee's `RESOLVE` transaction `ac36c9bd…` (block 4763171) names this seal, and the fund's audit counts the next payout only with it ([LIVE_RUN_3.md](https://github.com/waynescript1-ctrl/ashyq-qor/blob/main/docs/LIVE_RUN_3.md)) | [`examples/ashyq-qor-run3-dispute/`](examples/ashyq-qor-run3-dispute) |
| 6 | [`66a988ce…ac5a`](https://testnet.zcashexplorer.app/transactions/66a988ce0031327c012f41d2dcca18d65027e9dddd1c9f3a16e9d88081b0ac5a) | 4763700 (21:23:59) | `MOR1\|9dc58505…9143\|B5` | salted batch of 5 diplomas of a fictional institution (DEMO DATA): certificate verification | `mor batch --salt` from this repository | [`examples/certificates/`](examples/certificates) |
| 7 | [`2d0509e8…eae0`](https://testnet.zcashexplorer.app/transactions/2d0509e8bbf9470ed7c0f009786f5aa4895f6f23a6b98e0d2d8e00bfef89eae0) | 4763705 (21:27:39) | `MOR1\|1d14472a…c5ae\|S` | one salted file, `entry.md`: a sealed submission, revealed with its receipt; ON TIME against 2026-12-20 23:59 UTC+5 | `mor seal --salt` | [`examples/sealed-submission/`](examples/sealed-submission) |
| 8 | [`dbec1b5f…e41f`](https://testnet.zcashexplorer.app/transactions/dbec1b5f04443ec97402605a9b2f5e967a3ff1f8d393351ec2ee52c7a8cde41f) | 4763711 (21:30:38) | `MOR1\|eac30370…ddb0\|B9` | salted batch of 9: the wallet's own statement (`mor statement`), one row per leaf (`mor rows`), for selective disclosure to an auditor | `mor statement`, `mor rows`, `mor batch --salt` | [`examples/statement/`](examples/statement) |

`python -m mor check-testnet --offline` checks every document of the batch seals 2 to 6 and 8 against these
lists (31 documents, one changed-copy control per batch); `tests/test_check_testnet.py` pins the eight
transactions, blocks and batch sizes, `tests/test_records.py` the diplomas, the submission and the statement.
Seals 1, 2 and 6 to 8, and the wallet's first payment, can also be shown **without the viewing key**: a
[zreceipt](https://github.com/Cosmiq2025/zreceipt) receipt for one output of each, with the raw transaction
and what `zreceipt verify` printed, is in [`docs/receipts/`](docs/receipts) ([how](docs/COMPARE.md#zreceipt)).
All eight transactions were re-checked on the public explorer after seal 8:
[`docs/runs/explorer-check-eight-seals.txt`](docs/runs/explorer-check-eight-seals.txt) (8 × MATCH).
A separate watch-only wallet built from the published viewing key alone then found every document of the six
batches, the diplomas and statement rows included: [`docs/runs/check-testnet-eight-seals.txt`](docs/runs/check-testnet-eight-seals.txt) (`ALL OK`). The documents of seals 3 to 5 are byte-for-byte copies of the files in ashyq-qor
(`docs/seals/2026-Q4/`, `docs/seals/2026-Q4-path-live/`, `docs/runs/live-run-3.mor/`); the seal lists are
the `seals.json` exported there, renamed.

## Seals 1 and 2 in detail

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

## Seals 9 to 12: grant spends and a proof of funds

Made on 2026-12-20 from the same wallet for the Category III rows "Grant expenditure verification" and
"Proof of funds" (log: [`docs/runs/grants-and-funds-2026-12-20.txt`](docs/runs/grants-and-funds-2026-12-20.txt),
each block confirmed on the explorer there). They are not in `proof/seals.testnet.json` (the list of seals 1 to 8
that `tests/test_check_testnet.py` pins); the three spend seals are in
[`examples/grant-milestone/spend-seals.testnet.json`](examples/grant-milestone/spend-seals.testnet.json).

| # | Transaction | Block (UTC) | Memo | What was sealed | Files here |
|---|---|---|---|---|---|
| 9 | [`e587969e…37d6`](https://testnet.cipherscan.app/tx/e587969ee0537ffc4925dfe61823675632afaf5eb1e6a81d7bff287664c337d6) | 4764896 (05:57:34) | `MOR1\|ef98b036…6563\|S` | spend record: demo VPS invoice, 120.00 USD, line `hardware_software` | [`examples/grant-milestone`](examples/grant-milestone) |
| 10 | [`cf6e4d3a…1741`](https://testnet.cipherscan.app/tx/cf6e4d3af01789d2ba90ec31aad6b9f35a882c03e11e0f7808933c0b163a1741) | 4764901 (06:00:02) | `MOR1\|30220875…edd2\|S` | spend record: demo review invoice, 900.00 USD, line `services` | same |
| 11 | [`8d446516…e4d3`](https://testnet.cipherscan.app/tx/8d4465169109be9df3c81a0ea77069def601e8ae2bd37f0e421ecdefc769e4d3) | 4764905 (06:02:03) | `MOR1\|8705467b…a7b7\|S` | spend record: demo timesheet, 2000.00 USD, line `compensation` | same |
| 12 | [`be4a972d…8e47`](https://testnet.cipherscan.app/tx/be4a972dbb3514dfa45a6c46364ff69c80d3b09e3551bff5ac66173284858e47) | 4764913 (06:04:26) | `MOR1\|8708c901…4349\|S` | proof-of-funds claim for challenge `nonce-48d5f049c99f719c`, in a self-send of 0.005 TAZ | [`examples/proof-of-funds`](examples/proof-of-funds) (claim, zreceipt, raw tx) |

## Seals 13 and 14: a deadline by block height

Made on 2026-12-20 for the Category III row "Sealed submissions": an invented call (`examples/tender/call.json`,
DEMO DATA) published at chain tip 4765017 with deadline block **4765021**; bid A sealed before it, bid B after
(log: [`docs/runs/tender-deadline-2026-12-20.txt`](docs/runs/tender-deadline-2026-12-20.txt)).
`python -m mor tender examples/tender` checks both through the public explorer alone: A `ON TIME`, B `LATE`.

| # | Transaction | Block (UTC) | Memo | What was sealed | Verdict for block 4765021 |
|---|---|---|---|---|---|
| 13 | [`2cf69ea2…4560`](https://testnet.cipherscan.app/tx/2cf69ea2ef747695361431d9558792e0608290f1f01b298dbce2ed8e8b7a4560) | 4765020 (06:49:36) | `MOR1\|327a9e1a…9753\|S` | [`examples/tender/bid-a.md`](examples/tender/bid-a.md), salted | ON TIME (1 block before) |
| 14 | [`f0561dd1…d5c6`](https://testnet.cipherscan.app/tx/f0561dd167a3dad3f82e96bfddd032a2bed5ac2cbcb969bdbd1d2cb8093fd5c6) | 4765026 (06:51:57) | `MOR1\|16d33454…a7a3\|S` | [`examples/tender/bid-b.md`](examples/tender/bid-b.md), salted | LATE (5 blocks after) |

## Seals 15 to 18: who reported first, and which rules applied

Made on 2026-12-20 for a bug bounty (an invented program, `examples/bug-bounty/`, DEMO DATA): rules version 1,
then a salted report of an issue, then rules version 2 naming version 1's seal (`--replaces`), then a second
salted report of the same issue (log: [`docs/runs/priority-2026-12-20.txt`](docs/runs/priority-2026-12-20.txt)).
`python -m mor priority examples/bug-bounty/reports --rules examples/bug-bounty/rules` answers through the
public explorer alone: report 1 `FIRST` under rules version 1, report 2 `SECOND` under version 2, without
printing either report, its advisory ID or its salt; `python -m mor rules-at examples/bug-bounty/rules --block N`
gives the version in force at any block. The same answers with the viewing key are in the log (step 8).

| # | Transaction | Block (UTC) | Memo | What was sealed | Answer |
|---|---|---|---|---|---|
| 15 | [`43005c79…0542`](https://testnet.cipherscan.app/tx/43005c7978cbe72ab5e7f36e3c7a09499fdd69eb31cc08cdd2c184b325ab0542) | 4765057 | `MOR1\|b43418e6…ed04` | [`examples/bug-bounty/rules/rules-v1.md`](examples/bug-bounty/rules/rules-v1.md), no salt | rules version 1, in force at blocks 4765057 to 4765061 |
| 16 | [`6f282524…1f73`](https://testnet.cipherscan.app/tx/6f282524b328cf4bc58b2fb4e61d9fb527179071b93099dbfea0ed3133e01f73) | 4765059 | `MOR1\|81a1ce8e…a5da\|S` | [`examples/bug-bounty/reports/report-1.md`](examples/bug-bounty/reports/report-1.md), salted | FIRST (rules version 1) |
| 17 | [`863bb0a7…4628`](https://testnet.cipherscan.app/tx/863bb0a78e948e0bc52bfdfe4d0b6469a75899745742757a900e1cbd8e914628) | 4765062 | `MOR1\|c4344ffd…5e7a\|R43005c79…` | [`examples/bug-bounty/rules/rules-v2.md`](examples/bug-bounty/rules/rules-v2.md), no salt, replaces seal 15 | rules version 2, in force from block 4765062 |
| 18 | [`19fa2026…4e62`](https://testnet.cipherscan.app/tx/19fa202650c44a9b9a6001be385de1e847c8a84369791e465090b184f9f34e62) | 4765069 | `MOR1\|0a944654…a720\|S` | [`examples/bug-bounty/reports/report-2.md`](examples/bug-bounty/reports/report-2.md), salted | SECOND, 10 blocks after (rules version 2) |

All eighteen seals are in [`proof/seals-all.testnet.json`](proof/seals-all.testnet.json), exported from the
wallet at 07:18:42 UTC after seal 18 (fingerprint `cd34007cf666d89c`). `python -m mor check-explorer` re-checks
every one of them on the public explorer with no wallet, one row each: 18 of 18 PASS at 07:20 UTC
([`docs/runs/priority-2026-12-20.txt`](docs/runs/priority-2026-12-20.txt), step 9; the 14-seal table before them:
[`docs/runs/explorer-table-2026-12-20.txt`](docs/runs/explorer-table-2026-12-20.txt)).

## Seal 19: one transaction seals three diplomas and delivers each graduate's proof

Made on 2026-12-20 with `python -m mor batch-send` (log: [`docs/runs/batch-send-2026-12-20.txt`](docs/runs/batch-send-2026-12-20.txt)):
one shielded transaction with the root memo to the sealer's own address and, to each of three graduates' wallets
(three fresh throwaway testnet wallets of ours, viewing keys in [`examples/batch-send/recipients/`](examples/batch-send/recipients)),
a memo `MOR1P|<root>|<index>|3|<path>` holding that diploma's Merkle path. Each graduate's wallet listed exactly one
memo, its own, and `mor verify FILE --inbox --seals proof/seals-all.testnet.json` gave `IN BATCH` and `SEALED` for
its own diploma, `NOT FOUND` for another graduate's diploma and for a diploma with one letter changed. The
proof memos are not seals: the sealer's export kept only the root.

| # | Transaction | Block (UTC) | Memo | What was sealed | Delivered |
|---|---|---|---|---|---|
| 19 | [`4165d1eb…5e23`](https://testnet.cipherscan.app/tx/4165d1ebb00aeb813b8d8bd5047312de15cc96b99da60fec095017e09ba25e23) | 4765122 (07:33:42) | `MOR1\|ccf060fe…d576\|B3` | salted batch of 3 diplomas of an invented university ([`examples/batch-send/diplomas/`](examples/batch-send/diplomas), DEMO DATA) | 3 proof memos (161, 161 and 118 bytes) to 3 wallets in the same transaction; fee 0.00025 TAZ (ZIP 317, 5 logical actions) |

The list was exported again at 07:36:00 UTC after seal 19 (19 seals); `python -m mor check-explorer` gave 19 of 19
PASS at 07:39 UTC (step 4 of the log).

## Seal 20: the spend report of the five-project path

Made on 2026-12-20 with `python -m mor grant-spend` (log: [`docs/runs/pathseal-2026-12-20.txt`](docs/runs/pathseal-2026-12-20.txt)).
It is step 5 of the five-project path of Ashyq Qor (its `docs/PATH.md` and `docs/runs/full-path-2026-12-20.txt`):
step 4 paid proposal P41 of campaign `bir-jol` in
[`c7ba0744…7f4d`](https://testnet.cipherscan.app/tx/c7ba0744048d684483cb2d23066e6fa74bab0b5a326dccda74560d51f5397f4d)
(block 4765159, 30000 zat, authorized by FROST 2 of 3), and its payout report
[`examples/ashyq-qor-full-path/payout-P41.txt`](examples/ashyq-qor-full-path/payout-P41.txt) is a copy of the fund's
file. The spend record [`payout-P41.txt.spend.json`](examples/ashyq-qor-full-path/payout-P41.txt.spend.json)
(grant `ashyq-qor/bir-jol`, line P41, 0.0003 ZEC, the report's sha256 `09ef5844…b4a2` and the payment txid) is
byte-for-byte the record the fund prepared with `--dry-run`; this run sealed it, salted. The salt is in the
receipt next to it, published on purpose so anyone can re-check.

| # | Transaction | Block (UTC) | Memo | What was sealed | Answer |
|---|---|---|---|---|---|
| 20 | [`a3f14616…66fb`](https://testnet.cipherscan.app/tx/a3f146160f7f26bdddcce2b97b91dddb087b49d298d50e42f796e15a9b3f66fb) | 4765291 (08:44:19) | `MOR1\|e9b3c847…b46e\|S` | the spend record of the P41 payout (salted) | `mor verify` with the viewing key: `SEALED`, the record unchanged since block 4765291 |

The list was exported again at 08:45:58 UTC after seal 20 (20 seals); `python -m mor check-explorer` gave 20 of 20
PASS (08:54 UTC, step 3 of the log). A seal shows the record existed unchanged by its block; it does not show
the shop's invoice is genuine (on testnet there is none: the recipient is a test wallet).

## 21 and 22: a diploma sealed, then revoked

| # | Transaction | Block (UTC) | Memo | What it is | Answer |
|---|---|---|---|---|---|
| 21 | [`9d00cbf8…fac9`](https://testnet.cipherscan.app/tx/9d00cbf855548b0514ac4596901e774a3085be43e15e82b99cc916cf3833fac9) | 4766258 (2026-12-20 15:32:44) | `MOR1\|a558d5f9…1da3` | seal of [`examples/revocation/diploma-revoked.md`](examples/revocation/diploma-revoked.md) (DEMO DATA) | `SEALED` at block 4766258 |
| 22 | [`cf5862c3…7601`](https://testnet.cipherscan.app/tx/cf5862c395988b2380096ced3b09d3149609f017bb421d78a6a2c73bbfa57601) | 4766267 (2026-12-20 15:34:25) | `MOR1\|REVOKE\|a558d5f9…1da3\|issued-in-error` | the issuer withdraws that diploma | `verify` and `who`: `REVOKED by the sealer at block 4766267`, exit 1; the five diplomas of `examples/certificates` still `SEALED`, exit 0 |

Log: [docs/runs/revoke-2026-12-20.txt](docs/runs/revoke-2026-12-20.txt). Seal list exported after both:
[`examples/revocation/seals-after-revoke.testnet.json`](examples/revocation/seals-after-revoke.testnet.json) (22 entries); the web checker
answers REVOKED for that file with it, offline (`tests/test_revoke.py`).

## Two more transactions on the same wallet, not seals

[`9f76e7ed…3817`](https://testnet.zcashexplorer.app/transactions/9f76e7ed02d46e7eb6901926d2b4aaf52960d4c2c45a2acec072cfa5bce23817)
is a 0.001 TAZ test payment the sealer wallet made to pay a ZIP 321 link built by our sister project
zip321-kit. Its memo is not a `MOR1` memo and `mor` ignores it. The wallet's history also holds its 0.01 TAZ
funding. In block 4764016 (2026-12-19 23:48:14 UTC) it also sent 0.0015 TAZ (fee 0.0001) to a throwaway zOpenTimestamps
test wallet, to try that tool on the file of seal 1:
[`589ad662…b12f`](https://testnet.zcashexplorer.app/transactions/589ad6622ca95245a9277658c750283a600dda3dd455b090d02b3cd5fb19b12f),
no memo ([docs/runs/zots-2026-12-20.txt](docs/runs/zots-2026-12-20.txt)). A viewing key shows
all of this: that is why the wallet is used for nothing else. Apart from the twenty-one seals, the revocation, these two payments
and the funding, these files record no other transaction of the wallet.

## What the independent check found

[`docs/runs/independent-verify-2026-12-19.txt`](docs/runs/independent-verify-2026-12-19.txt): a new
watch-only wallet (`morindep`) built from the published viewing key alone listed the batch transaction as a
`send` and a `receive` row in block 4762217 (pool `ironwood`, the pool payments to Orchard receivers land in
on today's testnet), the 5 documents were `SEALED`, the report with its closing balance changed from
0.02000000 to 0.02100000 was `NOT FOUND`, `mor who` matched the transaction, and the wallet's own export
contained every published seal. On 2026-12-19 the one-command check below was run again through a third
wallet (`morcheck`): all 5 `OK`, the changed copy rejected. That run covered the batch of seal 2 only; the
documents of seals 3 to 5 have not yet been checked by this command through a watch-only wallet (offline they
pass).

## Re-verify

### One command

```
python -m mor check-testnet --offline     # documents + proofs against the published seal list, no network
python -m mor check-explorer              # all 20 seal txs, one PASS/FAIL row each, per a public explorer (no wallet)
python -m mor tender examples/tender      # bid A ON TIME, bid B LATE against deadline block 4765021 (no wallet)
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
claim against the bundled seal list. Its optional **Check on the chain** button then asks a public testnet
explorer whether the transaction is mined in that block; the memo stays encrypted, so the root still rests on
the list or on the next step.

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
