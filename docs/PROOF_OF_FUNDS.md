# Proof of funds: what Mör does today, and what a full mechanism needs

The Records & Verification page asks: *"Research a mechanism for proving a balance threshold without revealing
the balance."* Mör ships an honest interim with existing tools (`mor funds-claim`, `mor funds-check`,
[`mor/funds.py`](../mor/funds.py), `tests/test_funds.py`), run live on testnet below, and this note records
what it does not prove and what a zero-knowledge version needs.

## What is built: a threshold shown to one verifier, nothing public

1. The **verifier** chooses a fresh challenge (random text) and a threshold T.
2. The **prover** runs `mor funds-claim --min T --challenge C --verifier NAME`. It writes a claim file
   (threshold, challenge, verifier, network) and seals it with a salt in a **self-send worth exactly T**. To send
   T to itself the wallet must spend notes worth at least T plus the fee in that transaction. On chain there is
   only a shielded transaction; the memo (a salted hash) is encrypted to the wallet.
3. The prover hands the verifier, privately: the claim, its seal receipt (the salt), and either
   - a **zreceipt** of the one output carrying the seal (ZIP 311 output disclosure): the verifier sees that
     output's value, recipient and memo, nothing else of the wallet: `mor funds-check CLAIM --receipt R
     --challenge C --zreceipt D.json`, and the block with `mor check-explorer TXID`; or
   - the wallet's **viewing key**: `mor funds-check CLAIM --receipt R --challenge C --ufvk-file KEY --chain zecd`
     also shows that this wallet itself spent in that transaction, at the cost of the verifier seeing the
     wallet's whole history.

`funds-check` says **FUNDS SHOWN** only if the output's memo is the salted seal of this claim, its value is at
least the threshold, the claim carries the verifier's challenge (no replay of an old claim to a new verifier),
and, with the viewing key, the wallet spent in the transaction (funds sent *to* it by someone else do not count).
A smaller output, another challenge, another salt or an edited claim fails (`tests/test_funds.py`).

**Proven, to that verifier:** a transaction mined at block H, made after the challenge existed, created an
output worth at least T that carries a seal of this claim; whoever made it controlled at least T + fee at H.

**Not proven:** that the funds are still held after H (the output can be spent in the next block; ask for a
recent H or a second claim later); the full balance (only "at least T"); with a zreceipt only, who sent the
transaction (zreceipt has no spend-authority proof yet, so someone else holding T could have made it); that the
wallet belongs to the prover rather than someone lending it (true of any proof of funds). The exact threshold T
is revealed to the verifier, which is the point of a threshold claim; the balance above it is not.

### Live on testnet, 2026-12-20

[examples/proof-of-funds](../examples/proof-of-funds), log [runs/grants-and-funds-2026-12-20.txt](runs/grants-and-funds-2026-12-20.txt).
The verifier's challenge `nonce-48d5f049c99f719c` (played by us for a fictional verifier) and a threshold of
0.005 TAZ; the published sealer wallet sealed the claim in a self-send of exactly 500000 zat:
[`be4a972d…8e47`](https://testnet.cipherscan.app/tx/be4a972dbb3514dfa45a6c46364ff69c80d3b09e3551bff5ac66173284858e47),
block 4764913. `funds-check` says FUNDS SHOWN with the zreceipt of that one output
([zreceipt.verified.json](../examples/proof-of-funds/zreceipt.verified.json): value 500000 zat, the seal memo)
and with the viewing key (the wallet itself spent in it); another verifier's challenge, or the claim edited to
a higher threshold, fails. Here the claim, salt and zreceipt are published so anyone can re-check; in real use
they go to the verifier only, and the chain shows nothing but a shielded transaction. This wallet's viewing key
is public for the demo, so its balance is not secret here; the mechanism does not depend on that.

## Why a viewing key, a seal or a receipt alone does not prove a balance

- **A viewing key shows too much and proves too little.** A UFVK reveals every transaction of the wallet (the
  thing the category wants to avoid), and it shows notes received, not that they are still unspent at a given
  block unless the verifier syncs the wallet's nullifiers too. It also cannot show that the holder does not
  control other wallets, so it can prove "at least X here", never "only X".
- **A seal proves a file existed, not a fact about money.** Sealing a balance statement proves only that the
  statement existed unchanged by a block; its content is the sealer's claim.
- **A payment receipt (ZIP 311 outputs, zreceipt) proves one output's value**, not that it is still unspent.

## What a real mechanism needs

1. **A statement over unspent notes at an anchor**: for a chosen block, the prover knows notes whose
   commitments are in that block's note commitment tree and whose nullifiers are not yet in the nullifier set,
   with values summing to at least the threshold T.
2. **A zero-knowledge proof of it**: the circuit takes the notes, their Merkle paths to the public anchor,
   their spending (or nullifier-deriving) keys, and outputs only `sum ≥ T` and the anchor. Non-membership of
   nullifiers is the hard part: Zcash light clients do not hold the nullifier set, so either the prover proves
   non-membership against an accumulator someone maintains, or the proof reveals the nullifiers (then anyone
   watching the chain later sees when those notes are spent, a privacy cost).
3. **Freshness and no reuse**: bind the proof to a verifier's challenge (ZIP 311 already has an optional
   challenge message) so a proof cannot be replayed to a second verifier as new, and to a recent anchor.
4. **Spend authority**: the proof must show the prover can spend the notes (as ZIP 311's spend authorization
   signature does for one spend), otherwise anyone handed note openings could prove someone else's funds.

## Where this could go (beyond the interim above)

- An Orchard or Tachyon circuit (Halo 2, or Ragu as the Tachyon receipts post plans for v1) proving
  "these notes are unspent at anchor A and sum to at least T", with a verifier challenge.
- The interim above, built: a self-send worth the threshold that seals a challenge-bound claim, disclosed to
  one verifier with a zreceipt of that output or the viewing key. A ZIP 311 spend-authority proof in zreceipt
  would let the zreceipt route also show who sent it.

References: [ZIP 311](https://zips.z.cash/zip-0311), [Receipts for Tachyon payments](https://forum.zcashcommunity.com/t/receipts-for-tachyon-payments/59555), [zreceipt](https://github.com/Cosmiq2025/zreceipt).
