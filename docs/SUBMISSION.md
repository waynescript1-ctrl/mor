# Mör: submission form, one page

**Category:** III, Records & Verification.

**One line:** Mör seals a file on Zcash: it proves the exact bytes existed no later than a block and have not changed since, while the file and even its hash stay private in an encrypted shielded memo.

**Repository:** this repository. **Web verifier:** [mor-seal.pages.dev](https://mor-seal.pages.dev/) (the same page as `web/index.html`). **Video:** will be added with the submission.

## What is proven, with links

Eight live seals, all from one dedicated testnet sealer wallet whose viewing key is published in [`proof/sealer.ufvk.txt`](../proof/sealer.ufvk.txt) (details and files: [PROOF.md](../PROOF.md#every-seal-of-the-wallet)):

| # | Transaction | Block | What was sealed |
|---|---|---|---|
| 1 | [`dacf40f5…73b4`](https://testnet.cipherscan.app/tx/dacf40f5e30d0ce08d5f9e69baa09e75bdd70ccfcfd6cdc9946b7ba0bf2773b4) | 4762100 | one file, `proof/sealed-on-testnet.txt` (`mor seal`) |
| 2 | [`975cd7e7…c080`](https://testnet.cipherscan.app/tx/975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080) | 4762217 | batch of 5 Ashyq Qor documents (`mor batch`) |
| 3 | [`85baacf9…f89d`](https://testnet.cipherscan.app/tx/85baacf915970db92a149750a0feb67757f2c200747417d6b3a4a8f0b369f89d) | 4762782 | batch of 7, Ashyq Qor period `2026-Q4` |
| 4 | [`664ba365…4bc7`](https://testnet.cipherscan.app/tx/664ba365f4461601a49533c48dd9bf7a53108103ee2dc1b126cd7dd050a64bc7) | 4763093 | batch of 4, the period holding one live donation |
| 5 | [`f3fc8270…6eb3`](https://testnet.cipherscan.app/tx/f3fc827004a33d5175bfec89c2ddd4ee3fa3a3d42207398482c50f2932f26eb3) | 4763167 | batch of 1, a committee's reasoning on a dispute |
| 6 | [`66a988ce…ac5a`](https://testnet.cipherscan.app/tx/66a988ce0031327c012f41d2dcca18d65027e9dddd1c9f3a16e9d88081b0ac5a) | 4763700 | salted batch of 5 demo diplomas (certificate verification) |
| 7 | [`2d0509e8…eae0`](https://testnet.cipherscan.app/tx/2d0509e8bbf9470ed7c0f009786f5aa4895f6f23a6b98e0d2d8e00bfef89eae0) | 4763705 | one salted file: a sealed submission, ON TIME |
| 8 | [`dbec1b5f…e41f`](https://testnet.cipherscan.app/tx/dbec1b5f04443ec97402605a9b2f5e967a3ff1f8d393351ec2ee52c7a8cde41f) | 4763711 | salted batch of 9: the wallet's statement, one row per leaf (selective disclosure) |

- **Proven:** these exact bytes were committed in that transaction at that block by whoever holds the spending key of the published sealer wallet; a changed byte, a proof from another batch, a false tx or block, or a moved leaf is rejected.
- **Independent check:** a new watch-only wallet built from the published viewing key alone read the seals back ([log](runs/independent-verify-2026-12-19.txt)); `python -m mor check-explorer` confirmed every transaction is mined at its stated block ([log](runs/explorer-check-2026-12-19.txt)).
- **Not proven:** that the content is true, who wrote it, who owns it, or that the wallet belongs to a given legal entity.

## Run it in one minute

Python 3.10+, no dependencies, no network:

```
python -m mor demo                       # ends with: DEMO OK: every step behaved as expected
python -m mor check-testnet --offline    # OK or FAIL for every sealed document in examples/
python -m pytest -q                      # optional: the test suite
```

Or open `web/index.html` (or the hosted page), pick a sealed report, press **Verify the original** (`SEALED`) and **Verify a changed copy** (`NOT IN BATCH`).

## Limitations

- Testnet only; mainnet is supported in code but was not run.
- The web page checks against a bundled seal list; its **Check on the chain** button confirms the transaction and block with a public explorer, but no explorer can read the encrypted memo. The check that trusts nobody is `mor verify --chain zecd` from your own watch-only wallet.
- A published viewing key shows the whole history of that wallet and cannot be revoked: use a wallet only for seals.
- A plain seal of a guessable file can be confirmed by a viewing-key holder who guesses it; use `--salt`.
- Block time is approximate (miners' clock); the block height is exact.
- A seal counts as final after 10 confirmations (`--min-conf`); a reorg is noticed only for proofs that recorded the block hash, which the published example proofs (made earlier) do not.
- No registry of named issuers: `mor who` proves "the wallet behind this key", not a legal entity.

Full list: [README, section 7](../README.md#7-project-limitations). Threats row by row: [SECURITY.md](../SECURITY.md).
