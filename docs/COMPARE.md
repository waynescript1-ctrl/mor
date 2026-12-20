# Mör next to the developer resources of Category III

Every developer resource listed on the [Records & Verification page](https://buildz.cash/category/records-verification)
(read 2026-12-20; its exact text is in [category-iii.txt](category-iii.txt)), row by row: what it does according
to its own README or post, what Mör does, and where the other one is stronger. Code was read at the commit named;
forum posts as of 2026-12-20.

## zOpenTimestamps (the closest tool)

[AbdelStark/zopentimestamps](https://github.com/AbdelStark/zopentimestamps), commit
`a83e060c2fe753657e0d7bc94895dea60da33e47` (2025-12-18), [discussion](https://forum.zcashcommunity.com/t/zopentimestamps-zcash-blockchain-timestamping/53868). Read: README, `crates/zots-zcash/src/memo.rs`,
`crates/zots-zcash/src/wallet.rs` (`verify_timestamp_tx`). Run on 2026-12-20 (2026-12-19 23:35-23:55 UTC) on
testnet, on the file Mör sealed in seal 1 (`proof/sealed-on-testnet.txt`): full log in
[runs/zots-2026-12-20.txt](runs/zots-2026-12-20.txt).

### Run side by side, same file

| | zOpenTimestamps (a83e060c) | Mör |
|---|---|---|
| Setup | `cargo build --release` failed on Windows after 197 s: `crates/ikki/src-tauri` needs `icons/icon.ico`, not in the repo; `cargo build --release -p zots-cli` then built in 63 s (rustup first installed the pinned Rust 1.88.0); a 24-word seed in `.env`; `zots wallet sync` 1 s from a recent birthday | Python 3.10+, no dependencies, no build; sealing needs a zecd wallet (`tools/zecd_wallet.py`), verifying a synced watch-only zecd wallet from the UFVK, or the UFVK and one transaction with `tools/mor-vk` (a Rust build, built in WSL), or nothing but a zreceipt file, or only the public explorer |
| Cost | 0.0016 TAZ left our sealer wallet to fund the zots wallet (0.0015 + 0.0001 fee); the stamp itself was never sent | one fee per seal, 0.0001 TAZ (the 0.0001 sent to itself comes back); verifying is free |
| Stamp the file | **failed**: the funding tx `589ad662…` (block 4764016, v6, NU8, zecd reports the output in the `ironwood` pool) is inside the scanned range, yet `zots wallet balance` stays `0 zatoshis`, so `zots stamp` stops with `Insufficient funds` | sealed earlier, seal 1 `dacf40f5…` (block 4762100) |
| Verify | **failed**: a hand-written `.zots` for seal 1, and one for the funding tx, both give `Failed to parse transaction: … "Unknown transaction format"` (`verify_timestamp_tx` parses with `BranchId::Nu6`) | `SEALED` with the published UFVK in a watch-only wallet, `DISCLOSED` from a zreceipt with no key, `MATCH` on the public explorer |
| Verifier needs | the creator's seed (`ZOTS_SEED`) and a lightwalletd; no explorer step | the UFVK and a synced watch-only zecd, or the UFVK and the txid (`tools/mor-vk`), or a zreceipt for one output, or only a public explorer (block, not memo) |
| Privacy of the stamp | memo encrypted to the stamper; plain hash, so a key holder can confirm a guessed file | memo encrypted to the sealer; with `--salt`, a guessed file cannot be confirmed |
| Failure modes seen | whole-workspace build fails on Windows; no notes seen on NU8 testnet; no v6 transaction parses; zots does not warn about the network upgrade, it reports a zero balance | none in this run; the watch-only wallet must be synced past the seal block |

What failed is the age of zots's pinned librustzcash (`9f47de6`, 2025, `orchard 0.11`) against the NU8
testnet; zreceipt hit the same upgrade and worked after a dependency bump ([below](#zreceipt)). We did not
patch zots. The rows below compare the design, as read in its code.

| | zOpenTimestamps | Mör | Stronger |
|---|---|---|---|
| What goes on chain | self-send shielded tx; memo = 8-byte magic `\x00zOTS\x00\x00\x01` + 32-byte hash, zero-padded | self-send shielded tx; text memo `MOR1\|<sha256>` (ZIP 302), `\|S` salted, `\|B<n>` batch root, `\|R<txid>` version ([PROTOCOL.md](../PROTOCOL.md)) | equal idea; both keep the hash out of public view |
| Hash | SHA-256, optional BLAKE3 | SHA-256 only | **zOTS** (two algorithms) |
| Guessable documents | plain hash: a viewing-key holder can confirm a guessed file | `--salt`: `sha256(salt‖file)`, the salt goes only to whoever checks that one file | **Mör** |
| Many files in one tx | one hash per transaction | `mor batch`: one Merkle root (RFC 9162) for N files, one proof per file (live: batches of 5, 7, 4, 1, 5 and 8) | **Mör** |
| Who may verify | the README says verification needs the creator's viewing keys; `verify_timestamp_tx` derives them from `ZOTS_SEED`, so as written the verifier needs the seed | the sealer's UFVK only, in a watch-only zecd wallet; spending keys and seed phrases are refused (`tests/test_verify.py`) | **Mör** |
| A memo someone else sent | `verify_timestamp_tx` accepts any decrypted Sapling or Orchard output whose memo holds the hash, so anyone who pays the sealer's address that memo passes | only memos of transactions the sealer's wallet spent in count (`tests/test_chain.py::test_memo_from_a_stranger_is_never_a_seal`) | **Mör** |
| Without any viewing key | not possible | one seal can be shown with a [zreceipt](#zreceipt) receipt for its output: `mor verify FILE --zreceipt D.json` ([receipts](receipts/)) | **Mör** |
| Proof file | `.zots` JSON (hash, txid, height, block time) and a compact `zots1…` CBOR+Base64 form for EXIF, git trailers, QR | `.mor.json` receipt, `.mor-proof.json` per batch file, `seals.json` list | **zOTS** (compact embeddable form) |
| Sharing proofs | publishes proofs as Nostr events | files handed out by hand | **zOTS** |
| Interfaces | CLI, TUI, native desktop app (iced) | CLI and a static web page in kk/ru/en that hashes in the browser, [mor-seal.pages.dev](https://mor-seal.pages.dev/) | different: zOTS a desktop app, Mör a page with no install |
| Wallet | built in (librustzcash client, own sync from a seed) | zecd over JSON-RPC, or any wallet that pays a ZIP 321 link (`mor link`) | **zOTS** (one binary); Mör needs zecd for automatic sealing |
| Versions, corrections | no | `--replaces TXID`, `supersede` | **Mör** |
| Deadline check | no | `verify --deadline-height H` / `--deadline T` → ON TIME / LATE | **Mör** |
| Finality, reorgs | waits for confirmation | `SEALED` after 10 confirmations, `PENDING` before, `REORGED` if the recorded block hash changed | **Mör** |
| Live evidence | Bitcoin whitepaper stamped on testnet (README screenshot); our run on 2026-12-20 could neither stamp nor verify on the NU8 testnet ([log](runs/zots-2026-12-20.txt)) | 8 seals of one published wallet, [PROOF.md](../PROOF.md) | **Mör** (works on today's testnet) |
| Tests | 31 Rust `#[test]` functions | the pytest suite ([TESTING.md](TESTING.md)) plus Node parity of the web code | — |
| Network | testnet only, mainnet discouraged | testnet run; mainnet needs `--allow-mainnet` and was not run | equal |

Both tools prove "these bytes existed by this block"; neither proves truth, authorship or ownership.

## ProofStamp (zOpenTimestamps ported to NU8)

[AlikhanZoldik/ProofStamp](https://github.com/AlikhanZoldik/ProofStamp), read on 2026-12-20 (README, `shared/src/merkle.ts`,
the files in `samples/`); its zots fork [AlikhanZoldik/zopentimestamps, branch `nu8-upgrade`](https://github.com/AlikhanZoldik/zopentimestamps/tree/nu8-upgrade)
not built. A web app (React + Node) around the zots CLI: the browser hashes the file with Web Crypto, the issuer's
server runs `zots stamp`, the user gets a `.zots` receipt, a check link and a QR code; up to 64 files share one
transaction through a Merkle tree; diplomas are the main use case. Its public demo site is a simulation (it says so
on every result); the real stamps are in its README.

**Checked with Mör's code, nothing of theirs run.** `python -m mor verify-zots` ([mor/zots.py](../mor/zots.py)) reads a
zots JSON receipt and a ProofStamp batch receipt. On 2026-12-20, with a watch-only zecd wallet made from the viewing
key they publish (`samples/issuer-testnet.ufvk`, birthday 4762300) and the public explorer
([run log](runs/zots-proofstamp-2026-12-20.txt), fixtures in `tests/fixtures/proofstamp`, `tests/test_zots.py`):

- their CLI stamp `26b5dc2e…c23516`: the file's SHA-256 matches, the transaction is mined in block 4762440 as
  recorded, and the decrypted memo is the zots memo of that hash: **VALID**; their edited sample: **NOT VALID**;
- their batch `7fb10f58…0fabca`: each of the 4 certificates leads to the root `ea4917cb…`, which the decrypted memo
  holds: **VALID** 4 of 4; certificate 2 with certificate 1's receipt: **NOT VALID**. Their tree (pair neighbours,
  carry an odd node up, `0x00`/`0x01` prefixes) gives the same root as Mör's RFC 9162 tree for every size 2 to 64
  (`test_their_tree_is_moers_tree`), so one hashing serves both;
- the same, with no wallet at all (`mor verify … --ufvk … --txid …` and `verify-zots … --light`, `tools/mor-vk`,
  `tests/test_lightvk.py`): their stamp `26b5dc2e…` and the 4 certificates of `7fb10f58…` **VALID**, the edited
  sample and certificate 2 with certificate 1's receipt **NOT VALID**; Mör's seals 1 and 2 likewise. Their
  stamp `26b5dc2e…` opens with their key's *outgoing* viewing key too (as sent, not only received), which fits
  their wallet having built it, though with a published key that is not proof;
- two findings: the batch receipts record block **4765146**, but the explorer and the wallet both have the
  transaction in **4765147** (zots writes the height itself; ProofStamp's README says heights are "as recorded");
  and in our watch-only wallet the single stamp `26b5dc2e…` shows only as *received*, with no spend by the key
  holder, while the batch shows both. Mör counts a memo as a seal only if the key holder spent in its transaction,
  because anyone can send any memo to a published address; zots's `verify_timestamp_tx` accepts any decrypted
  output (row above). `verify-zots` says which case it is.

| | ProofStamp | Mör | Stronger |
|---|---|---|---|
| Live evidence | 3 testnet stamps (2 single, 1 batch of 4), one wallet, viewing key published | 20 seals of one published wallet ([PROOF.md](../PROOF.md)); `check-explorer` 20 of 20 PASS with no wallet | **Mör** (count); both checkable from a published key |
| Upstream tool | ported zots to NU8 and added `verify --ufvk` (no seed): the fix for exactly what failed in our zots run above, public, MIT | does not use zots; reads its format (`verify-zots`) | **ProofStamp**: it repaired the category's listed tool |
| Verify with a viewing key | `zots verify --ufvk`: fetches the one transaction from lightwalletd, no wallet sync | `mor verify FILE --ufvk KEY --txid T`: fetches the one transaction (explorer, a node, or a hex file), opens it locally with `tools/mor-vk`, no wallet sync, about 1 s; also checks their stamps (`verify-zots --light`); a synced watch-only wallet only for `mor who` (authorship); or a zreceipt with no key | equal for one stamp (both say only that the memo is in the transaction, not who wrote it); **Mör** for no-key and authorship checks |
| A memo someone else sent | accepted, as in zots | refused unless the key holder spent in that transaction (`tests/test_chain.py`) | **Mör** |
| Recorded block height | written by the stamping software; off by one on their batch (above) | taken from the wallet; checked against the explorer and the block hash; `REORGED` if it changes | **Mör** |
| Many files, one tx | up to 64, RFC 6962 tree, one receipt per file | `batch`, any size, same tree; `batch-send` also delivers each file's proof to its recipient's wallet in the same transaction (live, 3 wallets) | **Mör** (delivery); equal tree |
| Guessable documents | plain SHA-256: a key holder can confirm a guessed file (their README says so) | `--salt` per file | **Mör** |
| Hashing in the browser | yes, Web Crypto | yes, Web Crypto ([mor-seal.pages.dev](https://mor-seal.pages.dev/)) | equal |
| Check without installing | check link with the receipt in the URL fragment, QR code; on the issuer's server, or with the key | static page with `Check on the chain`; always-on `/api/check` endpoint (live, [log](runs/live-api-2026-12-20.txt)) | **ProofStamp** for check links and QR; **Mör** for a public always-on checker |
| Public demo | simulated (no chain), clearly labelled | the real seals, checked live against the explorer | **Mör** |
| Beyond documents | diplomas | diplomas plus grant spends, proof of funds, a tender deadline, priority of reports, rules versions | **Mör** |
| Adversarial checks | unit tests (vitest) | `python -m mor scenarios`: 15 trap questions run as attacks, 15/15 PASS | **Mör** |
| Interface | polished web app, demo video, cited problem (46 fake diplomas in Kazakhstan, Aug 2026) | CLI plus a static kk/ru/en page | **ProofStamp** (product) |

Where ProofStamp is stronger: it fixed zots for NU8 and gave it a viewing-key verify, which helps every zots user;
its web app with check links and QR codes is the friendlier product for an employer checking a diploma. Where Mör
is stronger: 20 live seals against 3, a public checker that reads the real chain, salts, refusing a stranger's
memo, heights taken from the chain, delivery of proofs in the sealing transaction, and use cases past documents.
A ProofStamp receipt can be checked with Mör today; Mör's own seals use a text memo (`MOR1|…`) that zots does not read.

## Z-Swarm (device journals, one viewing key per room)

[Bagration-lab/z-swarm](https://github.com/Bagration-lab/z-swarm), README read on 2026-12-20 at commit
`803040f1864826dd3221b75af216e3b0d8c06fbe`; nothing of theirs was run. A black box for machines: every command to a
device is an Ed25519-signed, replay-proof 512-byte memo, every device journal is anchored as a 32-byte Merkle
root, and an auditor gets one viewing key per room, robot or greenhouse sector ("an audit opens one door, not the
whole house"). Three 3D scenes (Smart Home, Warehouse, Greenhouse) and a scripted story: who unlocked the front
door at 02:14?

| | Z-Swarm (README, 803040f1) | Mör | Stronger |
|---|---|---|---|
| Presentation | three WebGL scenes (three.js) with a 2D fallback, a director mode and teleprompter, a 3-minute video | a 20-second story at the top of [mor-seal.pages.dev](https://mor-seal.pages.dev/): the real diploma batch seal, a copy with one grade changed, VALID and REJECTED computed in the browser, links to check it elsewhere; no 3D | **Z-Swarm** |
| What is recorded | signed machine commands (INTENT) and device journal roots (COMMIT), with sequence numbers against replay | files: one salted hash or one Merkle root of N files per seal, versions chained with `--replaces` | different domains; **Z-Swarm** for commands (signatures, replay protection), which Mör does not do |
| On Zcash testnet | one anchor transaction, `bcf3f22b…09c8` (block 4761886), a text memo sent from Zkool; the interactive demo runs on a local in-memory chain whose note encryption is a model (X25519, not Pallas) | 20 seals of the published sealer wallet (PROOF.md), plus 2 department seals today, all shielded; every interaction on the page uses the real seal data | **Mör** (more live transactions; the page's verdicts come from real seals) |
| One viewing key per segment | per room/robot/sector keys, shown on the local chain (trial decryption); on testnet one wallet viewing key is published, which opens the whole wallet; the README notes a UFVK reveals its whole account, so a full deployment would use one ZIP-32 account per segment | two departments with their own wallets sealed on testnet (`faa461bf…fbbe`, `1fb112ee…b369`, block 4765899); each viewing key verifies its own seal and opens none of the other's outputs, a 2×2 matrix from `mor verify --ufvk-file --txid` ([examples/departments](../examples/departments/disclosure.json), [run log](runs/departments-2026-12-20.txt)) | **Z-Swarm** has more segments and a richer audit UI; **Mör** shows the separation on the real chain |
| Tamper and rewrite detection | edited, deleted or re-anchored journals detected and localised to a leaf, including a cover-up signed by a compromised device | a changed byte, a foreign proof, a false block, a moved leaf, a memo from a stranger rejected; 15 offline scenarios (`python -m mor scenarios`) | equal idea; **Z-Swarm** localises the edited leaf, **Mör** covers more attacks on the proof itself |
| Checking without the author's tools | `verify.py` re-checks a saved audit bundle and the anchor memo offline; reading the memo needs the wallet's viewing key in a wallet (Zkool) | `python -m mor check-explorer`: 20 of 20 seals re-checked against a public explorer with no wallet or key; `mor verify --ufvk-file KEY --txid TX` opens one transaction with a viewing key, no wallet sync (a one-time `cargo build` of `tools/mor-vk`); an always-on API, `/api/check` | **Mör** |
| Tests | `smoke_test.py`: 60 checks against the running server | 403 pytest tests (Python, the browser code in Node and in headless Chromium, the live explorer) | **Mör** in count; both test their own attack list |
| Privacy of what is anchored | memo encrypted; every record on the local chain has the same size | memo encrypted; with `--salt`, a key holder cannot confirm a guessed file | comparable |

## zreceipt

[Cosmiq2025/zreceipt](https://github.com/Cosmiq2025/zreceipt), commit `997178388def8f233a0dbc4fa768266ab0837206`
(2026-10-26), [grant discussion](https://forum.zcashcommunity.com/t/grant-application-zreceipt-payment-disclosures-for-shielded-zcash-zip-311/58332).
**Used, not only compared.** Built from source in WSL; it creates a receipt for one output from the raw
transaction and a UFVK, and verifies it by recovering the note with the output's `ock` and checking the note
commitment.

- As published it could not read today's testnet transactions: `invalid consensus branch id 0x42e13092`
  (NU8). Moving its librustzcash crates to `zcash_primitives 0.32.1` / `zcash_protocol 0.12.1` /
  `zcash_keys 0.18` / `orchard 0.17` / `sapling-crypto 0.10` and one changed call made it work:
  [zreceipt-nu8.patch](zreceipt-nu8.patch) (Cargo.lock not included; its own test suite was not rerun).
- With that build we made receipts for seal transactions of our published sealer wallet. Each opens exactly
  one output and shows its memo, the `MOR1|…` seal, without the viewing key: [receipts/](receipts/).
  `mor verify FILE --zreceipt <zreceipt verify output>` then checks the file (or its batch proof) against
  that memo; `mor check-explorer TXID` gives the block (`tests/test_records.py`).
- And for the wallet's first real payment to someone else (`9f76e7ed…`, 0.001 TAZ): the receipt shows the
  amount, recipient and memo of that payment only. That is the "payment receipts" idea of the category,
  done by zreceipt; Mör adds the sealed statement row the payment belongs to
  ([examples/statement](../examples/statement)).

| | zreceipt | Mör | Stronger |
|---|---|---|---|
| Proves | the content of one output of one transaction (value, recipient, memo) | a file existed by a block and is unchanged | different jobs |
| Needs from the verifier | the receipt and the raw transaction | the UFVK (or, with zreceipt, only a receipt) | **zreceipt** (less disclosed) |
| Who sent it | not proven (ZIP 311 spend authority not implemented, says its README) | `mor who`: only transactions the wallet spent in, via the UFVK | **Mör** for authorship |
| Mined in a block | via its server and an explorer; not when the tx is pasted | via the watch-only wallet or `check-explorer` | equal |
| Browser | WebAssembly verifier, live site | static page, hashes in the browser | equal |

## ZIP-311

[zips.z.cash/zip-0311](https://zips.z.cash/zip-0311), Draft. Payment disclosures: Sapling spends (with spend
proof and spend authorization signature) and Sapling outputs (with their outgoing cipher key); Orchard is TODO.
Mör implements the output part on top of zreceipt (which extends the output step to Orchard and Ironwood):
`mor disclose` builds a disclosure (`txid`, `msg`, each output's pool, index and `ock`) with a preview and the
ZIP 311 digest, `mor disclosure-check` runs step 1, the challenge and step 5 ([RESOURCES.md](RESOURCES.md#zip-311--partial),
`tests/test_disclosure.py`). The spend-authority half is not implemented: it is what would let a receipt also
say *who* sealed, and sign `msg`, without a viewing key; today `mor who` needs the UFVK for that.

## Selected-Payment Receipts SDK

[Grant discussion](https://forum.zcashcommunity.com/t/grant-application-zcash-selected-payment-receipts-sdk/57729)
(posted 2026-09-21; ZCG did not advance it on 2026-09-30; no code linked). Proposed: receipt format, wallet export
with a disclosure preview ("output-selective, not field-selective"), a standalone verifier reporting output
evidence, invoice matching and confirmation separately. Mör has no wallet export or preview of its own; its
verifier reports the same three things separately for seals (`DISCLOSED`, the file match, `check-explorer`).
The SDK, had it been built, would be stronger for payments; nothing of it exists to run.

## Tachyon Payment Receipts

[Discussion](https://forum.zcashcommunity.com/t/receipts-for-tachyon-payments/59555) (2026-11-23). Tachyon
removes viewing keys; a receipt would carry the note commitment and its opening so a verifier recomputes `cm`
and finds it in the bundle; v0 does not prove control of the key. Mör relies on viewing keys (UFVK) to find
seals and to say which wallet sealed; under Tachyon that part would have to move to receipts like these or to
zreceipt-style outputs. Not applicable to today's testnet; no Tachyon network exists to test against.

## ZProof

[Proposal](https://forum.zcashcommunity.com/t/zproof-zcash-native-r-d-project/53871) (2025-12-17; ZCG rejected
it on 2026-01-05; no code). Proposed: a Rust library and CLI proving that data "existed at or before a given
Zcash time reference" with local hashing and no raw data published, plus a proof spec with test vectors. Mör
is that, built: hashing is local, only a salted hash goes into an encrypted memo, and
[PROTOCOL.md](../PROTOCOL.md) has [test vectors](../tests/vectors/vectors.json) the Python and browser code
reproduce. ZProof planned Rust; Mör is Python and JavaScript.

## librustzcash

[zcash/librustzcash](https://github.com/zcash/librustzcash). Mör itself does not link it: it talks to zecd
(which is built on it) over JSON-RPC and stays standard-library Python. We used its crates directly once, to
bring zreceipt to NU8 (`zcash_primitives 0.32.1`, `zcash_protocol 0.12.1`, `zcash_keys 0.18.1`), above.

## Zcash Wallet SDKs (Swift, Kotlin)

[Swift](https://github.com/zcash/zcash-swift-wallet-sdk), [Kotlin](https://github.com/zcash/zcash-android-wallet-sdk).
Not used: Mör has no mobile app. `mor link` makes a ZIP 321 link that a mobile wallet built on these SDKs could
pay to itself to seal; we have not paid one from a phone (README, Limitations).

## Zcash Testnet

[Testnet guide](https://zcash.readthedocs.io/en/latest/rtd_pages/testnet_guide.html). Every seal in this
repository is on testnet, from one wallet whose viewing key is published: [PROOF.md](../PROOF.md).

## ShieldedBounty (a bug bounty record on Zcash)

[FlyingStraus/shieldedbounty](https://github.com/FlyingStraus/shieldedbounty), commit
`c7356e5d1592b87337e6b6ccfeb70fd5469d5d77` (2026-12-19). Read: README only; not run, its transactions not
checked. A public bug bounty board for Zcash projects: the researcher pays a deposit to the project's address
with the GitHub advisory (GHSA) ID as the memo, the project refunds valuable reports, each rules version is
dated on chain (`ZBB-RULES <version> sha256:<hash>` to the project's own address), and a site reads it all
with the project's published viewing key. Mör's `mor priority` and `mor rules-at` answer the two record
questions of the same problem: who reported first, and which rules applied then
([examples/bug-bounty](../examples/bug-bounty), [run log](runs/priority-2026-12-20.txt)).

| | ShieldedBounty (per its README) | Mör |
|---|---|---|
| The problem | Named precisely: the Zcash Community Grants bounty programme closed on 2026-05-26, Zebra does not pay for reports, retro-grant threads argue over report dates and co-reporters | The same two questions, as general tools: `priority` (first report, invention or idea) and `rules-at` (any versioned document) |
| A running service | Yes: per-project pages, live feed, "Check a GHSA" lookup, deposits and refunds (Refunded / not), demo wallets, three themes | No service for bounties: two commands and a folder; no deposit, no refund, no page for it yet |
| Money flow | A deposit and its refund are the record; spam costs the deposit | None: a seal is a self-send of 0.0001 TAZ (fee only) |
| What is public | Everything the viewing key shows: every deposit, its amount, date, GHSA ID and paying address, the refunds, the rules (its README: publishing the key "is this app's choice, so the numbers are public") | Nothing about a report: only a salted hash, inside an encrypted memo; the output of `priority` shows a file name, an 8-character commitment prefix, the transaction and the block. Rules are public on purpose; their hash is printed |
| Who decides "first" | The block of the deposit, read with the project's key | The block of the report's own seal; a changed report, a reused or copied receipt fail; with the viewing key, the memo of the named transaction must be that report's seal |
| Checked with no wallet and no key | Their README lists no transaction id; the claimed reports, refund and rules version can be checked by running their server with the keys in `projects.json` | `python -m mor priority examples/bug-bounty/reports` and `rules-at` through a public explorer, and `python -m mor check-explorer`: every seal of this repository, PASS per row |
| Rules history | Yes, on the page, with the version live at each report | `mor rules-at DIR --block N`: versions chained by `seal --replaces` (each memo names the transaction of the version before); a fork, a gap or a changed version fails |
| Tests | 7 (hashing and encoding), no CI, per its README | `tests/test_priority.py` (offline) and live tests in `tests/test_live_explorer.py` |

Where ShieldedBounty is stronger: it is a working service for the actual bounty flow (deposits, refunds,
project pages) aimed at a gap Zcash has today, with a clear story for researchers and coinholders. Mör does
not pay or refund anything. Where Mör is stronger: the report, its advisory ID, the amounts and the payer are
not visible to anyone, and every claim in the example is a transaction id anyone can check without a wallet.
The two fit together: a board like ShieldedBounty could accept a Mör seal instead of a GHSA memo, and keep the
advisory ID private until the fix is out.

## Fair Mafia: one transaction, a personal output for each

Fair Mafia (Natalidae; a Games-category project, not Category III). Read: its README as summarised in our notes on
2026-12-20; not run, its transactions not checked. Its DEAL step is one shielded transaction with N+1 outputs: a
Merkle root of the dealt roles to the game's registry, and to each player an output whose memo is that player's
own role and its Merkle proof, so a player can prove their role later without showing anyone else's.

What Mör took: the shape of that transaction. `mor batch-send` seals a batch (output 0, the usual
`MOR1|<root>|B<n>`) and, in the same transaction, sends each recipient their own inclusion proof
(`MOR1P|<root>|<index>|<n>|<path>`, [PROTOCOL.md](../PROTOCOL.md#10-batch-send-the-proof-delivered-in-the-sealing-transaction-mor1p)).
Live: three diplomas to three separate wallets in `4165d1eb…5e23`, block 4765122
([log](runs/batch-send-2026-12-20.txt)).

| | Fair Mafia (per our notes on its README) | Mör `batch-send` |
|---|---|---|
| What each output carries | the player's role and its Merkle proof | the leaf index, the batch size, the root and the Merkle path, base64url-packed: the whole path fits in 512 bytes up to 1024 files, a compact path hash above that; no file, name, salt or commitment (the sealer's published viewing key shows every output it sent) |
| How a recipient checks | reveals the role with its proof | `mor verify FILE --inbox --seals LIST` in their own wallet: the path must lead from the file (with its salt) to the root, and the sealer's own output in the same txid must carry that root, from the sealer's published seal list |
| A forged proof memo | not in our notes | anyone can send a `MOR1P` memo to anyone: without the sealer's seal of that root in that transaction it is `NOT SEALED` (`tests/test_batch_send.py::test_a_strangers_proof_memo_is_not_sealed`) |
| Live evidence and cost | 4 txids in its README | 1 txid with 3 recipients and their 3 checks in the log; the ZIP 317 fee is computed before sending (N+2 logical actions): 0.00025 TAZ for 3 recipients, as charged |
| Crash safety | not in our notes | the same intent record as `mor batch`: a rerun finds the sent transaction by its root memo and pays nothing twice |

Where Fair Mafia is ahead: the idea, and a game in which delivery and secrecy are the point. Where Mör goes
further: the root is only trusted from the sealer's own output, a recipient's check runs from their own wallet
with one command, and the memo is designed for what a published viewing key reveals.
