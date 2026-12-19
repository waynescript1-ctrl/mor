# Proof of funds: a research note (nothing here is built)

The Records & Verification page asks: *"Research a mechanism for proving a balance threshold without revealing
the balance."* Mör does not do this. This note records what we looked at and why a seal is not the answer.

## Why the tools in this repository do not prove a balance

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

## Where this could go

- An Orchard or Tachyon circuit (Halo 2, or Ragu as the Tachyon receipts post plans for v1) proving
  "these notes are unspent at anchor A and sum to at least T", with a verifier challenge.
- A weaker, honest interim: a ZIP 311 disclosure of the notes themselves to one verifier (reveals the exact
  amount to that verifier) plus a Mör seal of the verifier's signed acknowledgment, so the check is
  timestamped without being public.

References: [ZIP 311](https://zips.z.cash/zip-0311), [Receipts for Tachyon payments](https://forum.zcashcommunity.com/t/receipts-for-tachyon-payments/59555), [zreceipt](https://github.com/Cosmiq2025/zreceipt).
