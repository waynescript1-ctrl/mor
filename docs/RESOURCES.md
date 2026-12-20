# Resources: what each offers, what Mör does with it, what it does not

The developer resources of the [Records & Verification page](https://buildz.cash/category/records-verification)
(page text in [category-iii.txt](category-iii.txt)). The same mapping, with the test for every claim, is
`python -m mor resources` ([mor/resources.py](../mor/resources.py)): it prints every resource and fails if an
entry has no test, a named test or run file does not exist, or a txid is named in none of its run files.
`python -m mor resources --run` also runs those tests. Status: **USED** (Mör runs on it), **PARTIAL** (part of
what it offers is built and tested here, the rest is listed as not done), **COMPARED**, **NOT DONE**.

This page goes deeper on the four PARTIAL ones. Side-by-side tables: [COMPARE.md](COMPARE.md).

## ZIP-311 — PARTIAL

**What it offers.** [ZIP 311](https://zips.z.cash/zip-0311) (Draft) defines a payment disclosure: `txid`, `msg`
(for example a verifier's challenge), `transparentInputs`, `saplingSpends` (each with a Sapling spend proof
and a `spendAuthSig` over `digest = BLAKE2b-256("ZIP311Signed" || coinType, unsignedPaymentDisclosure)`) and
`saplingOutputs` (each an `index` and the `ock` that recovers it). The verifier checks the structure
(step 1: txid, unique indices in range, at least one spend or transparent input), the signatures and proofs
(steps 2 to 4) and recovers each output (step 5). Orchard is a TODO, and so are the encodings.

**What Mör does.** [mor/disclosure.py](../mor/disclosure.py), two commands:

```
python -m mor disclose examples/proof-of-funds/zreceipt.zrcpt.txt --msg nonce-48d5f049c99f719c -o zip311-disclosure.json
python -m mor disclosure-check examples/proof-of-funds/zip311-disclosure.json \
    --recovered examples/proof-of-funds/zreceipt.verified.json --challenge nonce-48d5f049c99f719c \
    --file examples/proof-of-funds/funds-claim.json --salt <the salt in funds-claim.json.mor.json>
```

- `disclose` turns zreceipt receipts (each is `(txid, pool, index, ock)`, the ZIP 311 output fields) into one
  disclosure with `msg`, prints a **preview** of what the verifier will learn (that output's value, recipient
  and memo) and what not (the other outputs, every spend, the balance, other transactions, any key), and the
  ZIP 311 digest: BLAKE2b-256 with the personalisation `"ZIP311Signed"` + SLIP-44 coin type (1 on testnet,
  133 on mainnet, 4 bytes little-endian).
- `disclosure-check` runs step 1 (one transaction, unique output indices), compares `msg` with the challenge,
  takes step 5 from what `zreceipt verify` recovered from the raw transaction, and with `--file` says whether
  a disclosed memo is the Mör seal of that file. On seal 12
  ([`be4a972d…`](https://testnet.cipherscan.app/tx/be4a972dbb3514dfa45a6c46364ff69c80d3b09e3551bff5ac66173284858e47),
  block 4764913) it answers `OUTPUTS DISCLOSED`: ironwood output 1, 500000 zat, the memo is the seal of the
  proof-of-funds claim, `msg` is the verifier's challenge. The committed disclosure:
  [examples/proof-of-funds/zip311-disclosure.json](../examples/proof-of-funds/zip311-disclosure.json).
- Tests: `tests/test_disclosure.py` (the digest with its personalisation and that it covers `msg` and the
  coin type; another challenge, a missing recovery, an output of another transaction, a duplicated index, a
  disclosure with spends, another file: each fails).

**What it does not do.** Spends: there is no spend proof and no `spendAuthSig`, so under ZIP 311 step 1 none of
these disclosures is complete, `msg` is not signed (anyone holding the file can change it; that is why
`mor funds-claim` puts the challenge inside the sealed claim), and the disclosure does not show who sent the
transaction. The encoding is Mör's own canonical JSON, because ZIP 311 defines none; another implementation
would compute another digest. Outputs are Ironwood/Orchard, which ZIP 311 does not cover yet. Mör does not
decrypt outputs or parse the raw transaction itself: zreceipt does (step 5), and `mor check-explorer` gives
the block. Every result line says this.

## Selected-Payment Receipts SDK — PARTIAL

**What it offers.** A [grant proposal](https://forum.zcashcommunity.com/t/grant-application-zcash-selected-payment-receipts-sdk/57729)
(not advanced by ZCG on 2026-09-30; no code): a receipt format, a wallet export with a **disclosure preview**
("output-selective, not field-selective"), and a standalone verifier that reports **output evidence**,
**invoice matching** and **confirmation** separately.

**What Mör does.** The preview is `mor disclose` (above): it lists what the receiver of the file will see and
what stays hidden before anything is written. The three reports are separate commands with separate tests:

| SDK report | Mör | Test |
|---|---|---|
| Output evidence | `mor disclosure-check`, `mor verify FILE --zreceipt V.json` | `tests/test_disclosure.py`, `tests/test_records.py` |
| Invoice matching | `mor grant-check REPORT --seals S`: each invoice is the file its sealed record names, within the approved line; a ZEC payment is matched with the zreceipt of the payment (`9f76e7ed…`) | `tests/test_grants.py::test_a_zec_payment_is_matched_with_its_zreceipt` |
| Confirmation | `mor check-explorer TXID --height H` | `tests/test_explorer.py` |

**What it does not do.** No wallet export: receipts come from zreceipt. Not field-selective either (an output
is shown whole: value, recipient and memo). Nothing of the SDK exists to run against.

## Tachyon Payment Receipts — PARTIAL

**What it offers.** A [proposal](https://forum.zcashcommunity.com/t/receipts-for-tachyon-payments/59555) for a
protocol without viewing keys: a receipt carries a note commitment and its opening, so the verifier recomputes
`cm` and finds it in the bundle; v0 does not prove control of the key.

**What Mör does.** Everything Mör proves from a per-output receipt keeps working when viewing keys go away:
a seal verified from a receipt (`python -m mor verify proof/sealed-on-testnet.txt --zreceipt
docs/receipts/dacf40f5.verified.json`, `tests/test_records.py::test_zreceipt_disclosure_of_the_first_live_seal`),
the output disclosure above, and the proof of funds with a zreceipt (`tests/test_funds.py`).

**What it does not do.** There is no Tachyon network or note format to test against, so no `cm` is recomputed
here. `mor who`, `mor export` and every `--ufvk-file` route rely on viewing keys and would have to move to
receipts; authorship would then need a spend-authority proof, which neither ZIP 311 outputs nor Tachyon v0
receipts give.

## ZProof — PARTIAL

**What it offers.** A [research proposal](https://forum.zcashcommunity.com/t/zproof-zcash-native-r-d-project/53871)
(rejected by ZCG on 2026-01-05; no code): a Rust library and CLI proving that data existed at or before a
Zcash time reference, hashed locally, without publishing the data, with a proof spec and test vectors.

**What Mör does.** That, in Python and JavaScript: hashing is local, only a salted hash goes into an encrypted
memo, [PROTOCOL.md](../PROTOCOL.md) is the spec, and [tests/vectors/vectors.json](../tests/vectors/vectors.json)
are reproduced by the Python code and the browser code, including a real testnet batch
(`tests/test_vectors.py`). `python -m mor demo` runs the whole flow offline.

**What it does not do.** No Rust library. No zero-knowledge statement about the content (Mör proves that exact
bytes existed by a block, not a property of them). The block height is exact; the block time is set by miners.

## The other five

| Resource | Status | Mör | Test |
|---|---|---|---|
| zreceipt | USED | receipts for 5 seals and 1 payment, NU8 patch, seals and a proof of funds without a viewing key | `tests/test_records.py`, `tests/test_funds.py` |
| zOpenTimestamps | COMPARED | run on the file of seal 1, could neither stamp nor verify on NU8 ([log](runs/zots-2026-12-20.txt)) | `tests/test_readme.py::test_zopentimestamps_run_is_recorded_and_cited` |
| librustzcash | USED | through zecd, and directly for the zreceipt NU8 patch | `tests/test_chain.py` |
| Zcash Wallet SDKs | NOT DONE | no mobile app; `mor link` gives a ZIP 321 link a mobile wallet can pay to itself | `tests/test_link.py` |
| Zcash Testnet | USED | 20 seals of one published wallet, each looked up on a public explorer | `tests/test_explorer.py`, `tests/test_grants.py`, `tests/test_funds.py` |
