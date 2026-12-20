# mor — private file seals on Zcash

[![ci](https://github.com/waynescript1-ctrl/mor/actions/workflows/ci.yml/badge.svg)](https://github.com/waynescript1-ctrl/mor/actions/workflows/ci.yml)

**For anyone who issues a document that must not change later, and anyone who has to trust it:** universities, grant funds, tender committees, bug-bounty programs, the people who hire or sign. An applicant shows a diploma with one grade changed; a counterparty swears the contract you signed said something else. *mor* (Kazakh «мөр», a seal) records in a shielded Zcash transaction that a file existed no later than a given block and has not changed since, without putting the file, or even its hash, in public view. The real file checks as `VALID`; a copy with one changed character does not.

**Check it yourself in 1 command** (Python 3.10+, nothing to install, no Rust build, works offline):
```
python -m mor scenarios
```
15 attacks a doubting verifier would try (a changed byte, someone else's wallet, a swapped salt, a backdated proof, a tampered explorer answer, …), each run offline; the last line is
`15/15 PASS (offline); live: 3 not run (add --live; skipped without network)`. For the full seal → verify → forge → reject cycle: `python -m mor demo` ends with `DEMO OK: every step behaved as expected`.

**Three things you can check today**
- **20 real seals on Zcash testnet**, each a shielded transaction, for example the diploma batch [`66a988ce…ac5a`](https://testnet.cipherscan.app/tx/66a988ce0031327c012f41d2dcca18d65027e9dddd1c9f3a16e9d88081b0ac5a) at block 4763700. `python -m mor check-explorer` re-checks every one against a public explorer, no wallet, key or node: `20 of 20 PASS` ([log](docs/runs/pathseal-2026-12-20.txt); re-run 2026-12-20, 20 of 20 again).
- **A live page and an API:** [mor-seal.pages.dev](https://mor-seal.pages.dev/) checks a file or a [diploma](https://mor-seal.pages.dev/#certificate) in the browser, nothing uploaded; [`/api/check?txid=e587969e…`](https://mor-seal.pages.dev/api/check?txid=e587969ee0537ffc4925dfe61823675632afaf5eb1e6a81d7bff287664c337d6) answers `"verdict": "MATCH"` as JSON ([`functions/`](functions/_lib/check.js)).
- **One transaction, one viewing key, no wallet sync (needs the Rust helper):** build it once with `cd tools/mor-vk && cargo build --release` (or point `MOR_VK` at a built binary); without it this check stops with `ERROR mor-vk is not built`, exit 2. Then `python -m mor verify --file proof/sealed-on-testnet.txt --ufvk-file proof/sealer.ufvk.txt --txid dacf40f5e30d0ce08d5f9e69baa09e75bdd70ccfcfd6cdc9946b7ba0bf2773b4` fetches only tx [`dacf40f5…73b4`](https://testnet.cipherscan.app/tx/dacf40f5e30d0ce08d5f9e69baa09e75bdd70ccfcfd6cdc9946b7ba0bf2773b4), opens its outputs on your machine with [`tools/mor-vk`](tools/mor-vk) (official `orchard` / `sapling-crypto` crates). The same check verifies the stamps another project, ProofStamp, published, and rejects their edited copy ([log](docs/runs/lightvk-2026-12-20.txt)).

**Category:** III Records & Verification ([what is asked → where it is](#category-iii-what-is-asked--where-it-is-in-mör)) · [Existing work and AI assistance](#9-existing-work-and-ai-assistance) · Docs: [PROOF.md](PROOF.md) (every transaction) · [PROTOCOL.md](PROTOCOL.md) · [SECURITY.md](SECURITY.md) · [docs/SEAL_YOURSELF.md](docs/SEAL_YOURSELF.md)

---

![Looping preview of the mor-seal.pages.dev page: a sealed report checks as SEALED, a copy with one changed number as NOT IN BATCH, then on the Certificate tab the real diploma is VALID and a forged copy with one grade changed is NOT IN BATCH](docs/screens/preview.gif)

*mor* records that a file existed no later than a given Zcash block and has not changed since, without putting the file, or even its hash, in public view.

**Check our 20 real testnet seals yourself, with no wallet, no key and no node** (Python 3.10+, nothing to install):
```
python -m mor check-explorer
```
One read-only request pair per seal to a public testnet explorer, one `PASS`/`FAIL` row per seal: the transaction exists, is mined in the canonical chain at the block our seal lists state, that block lists it, and it has 10+ confirmations. Exit code 0 only if every row passes ([run log, 20 of 20 PASS](docs/runs/pathseal-2026-12-20.txt), section 3). A deadline by block height: `python -m mor tender examples/tender` checks two sealed bids against the call's deadline block 4765021 and answers `ON TIME` for one and `LATE` for the other, the same way ([log](docs/runs/tender-deadline-2026-12-20.txt)). Who reported first, without showing what: `python -m mor priority examples/bug-bounty/reports` ranks two sealed reports of one issue `FIRST` and `SECOND` by block and prints neither report, and `python -m mor rules-at examples/bug-bounty/rules --block N` names the rules version in force at any block ([log](docs/runs/priority-2026-12-20.txt)).

> **Found in Zcash.** Mör's seals were re-read with zcash-devtool, which showed that `inspect` does not print the Ironwood pool of NU8 transactions (row D1); Mör has no upstream finding of its own.
> Every finding of the five tools, with before and after and evidence: [ashyq-qor.pages.dev/#/findings](https://ashyq-qor.pages.dev/#/findings) ([FINDINGS.md](https://github.com/waynescript1-ctrl/ashyq-qor/blob/main/docs/FINDINGS.md)).

## Quickstart (under a minute)

**Get it.** Python 3.10+, nothing to install: the virtual environment only makes `python` the same command everywhere.

Ubuntu / Debian / macOS:
```sh
git clone https://github.com/waynescript1-ctrl/mor.git
cd mor
python3 -m venv .venv && . .venv/bin/activate   # "ensurepip is not available": sudo apt install python3-venv
python -m mor demo
```

Windows (PowerShell or cmd, one line at a time):
```
git clone https://github.com/waynescript1-ctrl/mor.git
cd mor
py -m venv .venv
.venv\Scripts\activate
python -m mor demo
```
If PowerShell says running scripts is disabled, run `Set-ExecutionPolicy -Scope Process Bypass` and activate again. All commands below assume the activated environment.

1. **Open `web/index.html`** in any browser (double-click it; no server, no network). Under "Try it on real sealed documents", pick one of the five Ashyq Qor reports sealed in testnet tx `975cd7e7…c080`, block **4762217**, and press **Verify the original**: `SEALED`, leaf, root and block, step by step. Then press **Verify a changed copy**: the page changes one number in memory (for the quarterly report, the closing balance 0.02000000 → 0.02100000) and answers `NOT IN BATCH`, with the changed line and the leaf and root that no longer match. Below it, **Try to cheat** runs five more attempts (a changed character, a proof from another batch, a false tx and block, a moved leaf, seals from a wallet that is not the organization's) through the same check, and each is rejected with its reason. After a passing check, **Check on the chain** (optional, one click) asks a public testnet explorer whether that transaction is mined in that block ([what it proves](#what-the-chain-button-proves)).
   The same page is hosted at [mor-seal.pages.dev](https://mor-seal.pages.dev/) (a static copy of `python -m mor site`; it makes no network request until that button is pressed).
2. **Run `python -m mor demo`** (Python 3.10+, no dependencies): seal, verify, change one character and fail, salted seal, batch and proof, supersede, export. It ends with `DEMO OK: every step behaved as expected`.
3. **Read the independent check**, [`docs/runs/independent-verify-2026-12-19.txt`](docs/runs/independent-verify-2026-12-19.txt): a new watch-only wallet built from the published viewing key alone finds the seal memo in block 4762217, all 5 documents `SEALED`, the changed report `NOT FOUND`.
4. **Re-check it yourself on the chain**: `python -m mor check-explorer` asks a public testnet explorer whether each seal transaction of the published seal lists is mined at its stated block ([log](docs/runs/explorer-check-2026-12-19.txt)). `python -m mor check-testnet --offline` prints `OK` or `FAIL` for each sealed document in `examples/` (no network); without `--offline` it also builds a separate watch-only wallet from the published viewing key and checks the same documents against what that wallet reads from Zcash testnet (WSL2/Linux; see [PROOF.md](PROOF.md)).
5. **Check a diploma**: open the page's **Certificate** tab ([mor-seal.pages.dev/#certificate](https://mor-seal.pages.dev/#certificate), or `web/index.html#certificate`). Give a diploma (its file or pasted text) and the seal it names (the transaction id `66a988ce…`, its first 8 characters, or the zreceipt [`docs/receipts/66a988ce.zrcpt.txt`](docs/receipts/66a988ce.zrcpt.txt)), plus the proof or salt that came with it: the page hashes it in the browser and answers `VALID` (for `diploma-02.md` with its proof: place 2 of 5, block 4763700) or `NOT IN BATCH`. **Load the real diploma** loads the one picked in **Example** (the first, diploma 1 of 5, unless you pick another). **Load a forged copy** changes one digit of the grade in memory and is rejected. Nothing is uploaded; the same check runs with the network off.
6. **Install it on a phone or computer**: served over HTTPS the page installs as an app (iPhone and iPad: Safari → Share → **Add to Home Screen**; Android and desktop Chrome or Edge: **Install**) and then opens without a network. What is kept on the device and what was really tested: [docs/DEVICES.md](docs/DEVICES.md).
7. **Seal your own file, from your own wallet**: [docs/SEAL_YOURSELF.md](docs/SEAL_YOURSELF.md). `python -m mor link LICENSE --to utest1y28lfjqqce8f6uurmlheazhftwkplamz2vdmvt2evkpdymd5lzh4eaawn5zqv9l0d99smzgx4fm4nd07d73k5vkdvqmdjq9d6ycnl8jg --salt` prints a ZIP 321 link (this example address is Ashyq Qor's testnet wallet; put your own wallet's unified address there to seal for real); pay it from your wallet to itself, and you or anyone you give your viewing key to verifies it. Nothing of ours is involved: not our wallet, not our key, not a server.

**More detail.** [PROTOCOL.md](PROTOCOL.md): the memo format byte by byte, hashing, proof file, versions, who-sealed check, with [test vectors](tests/vectors/vectors.json) that the code reproduces exactly. [SECURITY.md](SECURITY.md): what a dishonest sealer or organization can try, row by row, with the test that covers it or an honest "not prevented". [PROOF.md](PROOF.md): every real testnet transaction with explorer links, what it sealed, and how to re-verify offline and with a watch-only wallet.

| Start | Original verified | Changed copy rejected |
|---|---|---|
| ![Web page, desktop](docs/screens/desktop-1-start.png) | ![Original verified, desktop](docs/screens/desktop-2-original-sealed.png) | ![Changed copy rejected, desktop](docs/screens/desktop-3-changed-copy-rejected.png) |
| ![Web page, mobile](docs/screens/mobile-1-start.png) | ![Original verified, mobile](docs/screens/mobile-2-original-sealed.png) | ![Changed copy rejected, mobile](docs/screens/mobile-3-changed-copy-rejected.png) |

Certificate mode and installing, on a desktop (1366 px) and a phone-sized screen (390 px, headless Chromium with an iPhone user agent, not a real phone; [docs/DEVICES.md](docs/DEVICES.md)):

| | Diploma checked: VALID | Forged copy: NOT IN BATCH | Install hint |
|---|---|---|---|
| Desktop | ![Certificate mode on a desktop: diploma 2 of 5 VALID, with its hash, the batch root, seal 66a988ce and block 4763700](docs/screens/desktop-6-certificate-valid.png) | ![Certificate mode on a desktop: the same diploma with the grade changed, NOT IN BATCH, with the reason](docs/screens/desktop-7-certificate-forged.png) | Chrome and Edge show their own Install button |
| Phone | ![Certificate mode on a phone-sized screen: diploma VALID, details stacked in one column](docs/screens/mobile-6-certificate-valid.png) | ![Certificate mode on a phone-sized screen: forged diploma NOT IN BATCH](docs/screens/mobile-7-certificate-forged.png) | ![Install hint on an iPhone-sized screen: in Safari tap Share, then Add to Home Screen; a Not now button; below it the two tabs, Check a sealed file and Certificate](docs/screens/mobile-5-install-hint-iphone.png) |

### Check it yourself: command → what you should see

| Command | What you should see |
|---|---|
| `python -m mor demo` | ends with `DEMO OK: every step behaved as expected` |
| `python -m mor check-testnet --offline` | one `OK` line per sealed document in `examples/`, a rejected `CONTROL changed copy` per batch, and last `OFFLINE OK` |
| `python -m mor verify examples/certificates/documents/diploma-02.md --proof examples/certificates/proofs/diploma-02.md.mor-proof.json` | `IN BATCH`, `leaf 2 of 5 of batch root 9dc58505…`, `the proof says: root sealed in tx 66a988ce… at block 4763700`; exit code 0 |
| `python -m mor site` | `web/example.js regenerated; 39 file(s) -> dist/site` (on Windows `dist\site`) |
| open `dist/site/index.html#certificate`, press **Load the real diploma**, then **Load a forged copy** | `VALID` (diploma 1 of 5, the first in **Example**; block 4763700), then `NOT IN BATCH` |
| open `dist/site/index.html#grants` (or [mor-seal.pages.dev/#grants](https://mor-seal.pages.dev/#grants)), press **Check the milestone report**, **Edit one invoice**, **Check as the verifier**, **Check with another verifier's challenge** | `MATCHED` (seals 9 to 11, each linked to testnet.cipherscan.app), `MISMATCH` (the edited invoice's sha256 differs, total 2120.00 ≠ 3020.00), `FUNDS SHOWN` (0.005 TAZ at block 4764913, seal 12), `NOT SHOWN`; in Kazakh, Russian and English, with the same command line under each result |
| `python -m http.server -d dist/site 8000`, open `http://localhost:8000/#certificate` | the same page; once loaded it registers its service worker, and with the network off a reload still opens and checks |
| `python -m mor check-explorer` (needs the internet) | a table with one row per seal of the published seal lists (20), each `PASS`, and last `20 of 20 PASS`; exit code 0. `--steps` prints every step instead |
| `python -m mor tender examples/tender` (needs the internet) | `bid-a.md … ON TIME` (block 4765020), `bid-b.md … LATE` (block 4765026, 5 after the deadline block 4765021), `2 entries: ON TIME 1, LATE 1`; exit code 0 |
| `curl "https://mor-seal.pages.dev/api/check?txid=e587969ee0537ffc4925dfe61823675632afaf5eb1e6a81d7bff287664c337d6"` (the always-on checker, [`functions/`](functions/_lib/check.js); also `POST /api/check {"sha256", "proof"}` and `/api/health`; on the page, **Check online over the network** next to **Check on the chain**) | JSON with `"verdict": "MATCH"` and the same `OK` lines as `mor check-explorer`; a changed document `NOT IN BATCH`, an unknown one `NOT FOUND`; the memo shown is the published one, never read from the chain. Run locally with `npx wrangler pages dev dist/site` against live testnet: [log](docs/runs/live-api-2026-12-20.txt) |
| `python -m mor priority examples/bug-bounty/reports --rules examples/bug-bounty/rules` (needs the internet) | `report-1.md … FIRST` (block 4765059, `rules in force: version 1`), `report-2.md … SECOND` (block 4765069, 10 after, `version 2`), `2 reports: 2 ranked`; no report text, advisory ID or salt in the output; exit code 0 |
| `python -m mor rules-at examples/bug-bounty/rules --block 4765060` (needs the internet) | `version 1 … in force from block 4765057 to block 4765061`, `version 2 … replaces version 1`, then `at block 4765060: VERSION 1 (rules-v1.md)` and its sha256; with `--block 4765070`, `VERSION 2`; exit code 0 |
| `python -m mor resources` | each listed resource with `[USED]`, `[PARTIAL]`, `[COMPARED]` or `[NOT DONE]`, what Mör does (a command and its tests) and what not; last `PASS: 9 resources (3 USED, 4 PARTIAL, 1 COMPARED, 1 NOT DONE), …`; exit code 1 if a test it names is missing |
| `python -m mor disclosure-check examples/proof-of-funds/zip311-disclosure.json --recovered examples/proof-of-funds/zreceipt.verified.json --challenge nonce-48d5f049c99f719c` | `OUTPUTS DISCLOSED` (ironwood output 1 of seal 12, 500000 zat), then the line that it is not a complete ZIP 311 disclosure (no spend) |
| `python -m mor scenarios` | 15 trap questions (a changed byte, a stranger's wallet, a swapped salt, a lying explorer, …), each attack run offline; last `15/15 PASS (offline)`; exit code 0 ([below](#check-it-yourself-15-trap-questions)) |
| `python -m mor attacks` | a table of 28 named tampering tricks, each `CAUGHT` (attack) or `OK` (honest case), then `random (seed 20261220): 32/32 honest files verify OK, 32/32 single-byte edits CAUGHT`; last `… 64/64 random checks: PASS`; exit code 0 ([below](#named-tampering-tricks-every-lie-caught-no-honest-file-accused)) |
| `python -m pytest -q` (after `python -m pip install pytest`) | `445 passed` (see [Testing](#6-testing) for setups that skip some) |

### Check it yourself: 15 trap questions

```
python -m mor scenarios
```

The questions a doubting verifier asks, each answered by running the attack on the offline mock chain or against a recorded explorer answer, and checking the verdict and exit code: the file changed by one byte after sealing; a seal from someone else's wallet; a receipt whose transaction carries another hash; a real seal shown with another file; a swapped salt; a transaction that does not exist; too few confirmations; backdating; the same file sealed twice; a memo cut short; a swapped receipt in `priority` and `rules-at`; one file of a `batch-send` swapped; another wallet's viewing key (or a spending key); `check-explorer` against a tampered explorer answer; garbage sent to `/api/check`. It ends with `15/15 PASS (offline)` in about a second (without Node, scenario 15 is `SKIP`, with the reason). `--live` adds three read-only checks against the public explorer and the online checker, `SKIP` without network; `-v` prints every check. Each question with its command, expected verdict and the attack it runs, the honest limits (a seal shows "no later than", never "not before"; `check-explorer` trusts the explorer it asks), and the two bugs the scenarios found and that are fixed: [docs/SCENARIOS.md](docs/SCENARIOS.md).

### Named tampering tricks: every lie caught, no honest file accused

```
python -m mor attacks
```

Each trick builds its case on the offline mock chain (single seals with receipts, a sealed batch of 5 files with Merkle proofs, a second department's wallet) and runs the same `verify` / `who` a verifier would. An attack counts as `CAUGHT` only when the verifier rejects it (`NOT FOUND`, `NOT CONFIRMED`, `TRANSACTION DIFFERS`, `REORGED`, exit 1) or flags it (`SUPERSEDED`); an honest case counts as `OK` only when it still verifies. Then N random files (default 32, `--n`) are sealed as one batch and each must verify with its own proof, and one random bit of one random byte of each is flipped and must be caught (fixed `--seed`). Exit code 0 only if every attack is caught and no honest case is flagged; a crash or an error is a failure. About 3 seconds; `tests/test_attacks.py` runs each trick as its own test and checks that a missed attack or a false alarm fails the run. The output, as it prints:

```
28 named tricks (23 attacks, 5 honest cases), each run offline against mor verify / who on the mock chain

  #  trick                                        verifier must say        result
  1  original file, its own receipt               SEALED                   OK     (honest)
  2  file renamed, bytes unchanged                SEALED                   OK     (honest)
  3  batch file with its own proof                SEALED                   OK     (honest)
  4  batch file renamed and moved                 SEALED                   OK     (honest)
  5  same content sealed again later              SEALED, earliest block   OK     (honest)
  6  one byte changed (12 500 000 -> 92 500 000)  NOT FOUND                CAUGHT (attack)
  7  one bit flipped (O -> o)                     NOT FOUND                CAUGHT (attack)
  8  last byte cut off (truncated)                NOT FOUND                CAUGHT (attack)
  9  one byte appended                            NOT FOUND                CAUGHT (attack)
 10  line endings LF -> CRLF                      NOT FOUND                CAUGHT (attack)
 11  content emptied, name kept                   NOT FOUND                CAUGHT (attack)
 12  swapped with another sealed file             NOT FOUND                CAUGHT (attack)
 13  salt of another seal                         NOT FOUND                CAUGHT (attack)
 14  sealed by another department's key           NOT FOUND                CAUGHT (attack)
 15  forged receipt memo, real txid               NOT CONFIRMED            CAUGHT (attack)
 16  receipt pointed at another real txid         TRANSACTION DIFFERS      CAUGHT (attack)
 17  invented txid                                TRANSACTION DIFFERS      CAUGHT (attack)
 18  replayed old version as current              SUPERSEDED               CAUGHT (attack)
 19  proof backdated to an earlier block          REORGED                  CAUGHT (attack)
 20  batch file: one byte changed                 NOT FOUND                CAUGHT (attack)
 21  Merkle proof of another leaf                 NOT FOUND                CAUGHT (attack)
 22  another leaf's proof, own salt               NOT FOUND                CAUGHT (attack)
 23  proof index moved to another slot            NOT FOUND                CAUGHT (attack)
 24  proof leaf count changed (5 -> 6)            NOT FOUND                CAUGHT (attack)
 25  one hash of the Merkle path edited           NOT FOUND                CAUGHT (attack)
 26  batch reordered, new root                    NOT FOUND                CAUGHT (attack)
 27  file removed from batch, new root            NOT FOUND                CAUGHT (attack)
 28  outsider file added to batch                 NOT FOUND                CAUGHT (attack)

random (seed 20261220): 32/32 honest files verify OK, 32/32 single-byte edits CAUGHT

23/23 attacks CAUGHT, 5/5 honest cases OK, 64/64 random checks: PASS
```

### If it does not run

- **`python` is not found**: on Windows use `py`, on Ubuntu or macOS `python3`; inside the activated `.venv` `python` works everywhere.
- **`ensurepip is not available`** when making the venv (Debian, Ubuntu): `sudo apt install python3-venv`, then make it again.
- **PowerShell: running scripts is disabled**: `Set-ExecutionPolicy -Scope Process Bypass`, then `.venv\Scripts\activate` again.
- **`No module named pytest`**: `python -m pip install pytest` (only the tests need it).
- **Tests are skipped**: the web-parity tests need Node 18+ (`node --version`); the browser tests need `python -m pip install playwright` and `python -m playwright install chromium` (on Linux add `--with-deps`).
- **Port 8000 is busy**: give another one, `python -m http.server -d dist/site 8123`, and open that port.
- **The page offers no install**: browsers install only pages served over HTTPS or from `localhost`, not a file opened from disk; use the hosted page or the `http.server` line above. Firefox does not install web apps at all.
- **`HTTP 401 Unauthorized` from `mor verify --chain zecd`**: another zecd wallet already uses the name or port; see the note under [Running the Project](#5-running-the-project).

**Who uses it first.** A public fund publishing its quarterly reports: Ashyq Qor, our sister project, seals each report batch so anyone holding one report and its proof can check it is the version the fund had at that block. The same check fits anyone who must later prove a document existed unchanged: a diploma, a contract, meeting minutes.

![Mör poster: what it is, the three-step check, the live testnet transaction and block, and its place in a five-tool path](docs/mor-poster.svg)

> **What is proven, and what is not.**
> *Proven:* these exact bytes were committed in tx `975cd7e7…c080` at block 4762217 by whoever holds the spending key of the sealer wallet whose viewing key is published in [`proof/sealer.ufvk.txt`](proof/sealer.ufvk.txt); a changed byte, a foreign proof, a false tx or block, or a moved leaf is rejected.
> *Not proven:* that the content is true, who wrote it, who owns it, that the wallet belongs to a given legal entity, or that nothing else was sealed elsewhere.
> *Trust:* the web page checks the document against the proof and a bundled seal list. Its optional **Check on the chain** button confirms with a public explorer that the transaction is mined at that block, but no explorer can read the encrypted memo, so the page still trusts the list for *which root* the transaction carries, as far as you trust whoever gave it to you. `python -m mor verify … --chain zecd` from your own watch-only wallet trusts nobody.

> **Accountable privacy.** Zcash lets people stay private while what must be accountable can be proven.
> Mör proves that an exact document existed at a block, without publishing the document. It is the last of
> five tools on one path (zip321-kit, Unstoppable KZ, Zingo × ZNS, Ashyq Qor, Mör): [docs/ACCOUNTABLE_PRIVACY.md](docs/ACCOUNTABLE_PRIVACY.md).

## 1. Team
- Name: Begzat
- Role: author: product, use cases, testnet wallets and the live run (code written with AI assistance, see section 9)

## 2. Project Description
- **What problem does your project solve?**
  People need to show that a document existed at some point and has not been edited since: a student's thesis draft before a plagiarism dispute, a lab's notebook pages before a patent or priority question, a signed contract, a charity's receipts before an audit. Notaries and paid timestamp services cost money and keep a copy or a record of who used them. Public-chain timestamping (OpenTimestamps on Bitcoin, for example) is free of that, but the hash is public: anyone can see that *you* sealed *something*, and a hash of a guessable document (a form letter, a grade sheet, a rent contract with a few likely amounts) can be confirmed by anyone who guesses the content.
- **Who is it for?**
  - Students: seal each thesis draft; later prove which version existed when, without showing the text to anyone but the committee.
  - Labs: seal a whole folder of notebook pages with one transaction and prove a single page later.
  - Two parties to a contract: seal the signed PDF with a salt; only someone given the salt can confirm it.
  - Charities: seal receipts as they are issued; donors or auditors given the viewing key check any receipt; a corrected receipt is linked to the wrong one with a supersede record.
- **How does it work?**
  1. `python -m mor seal FILE [--salt]` computes `sha256(file)` (or `sha256(salt || file)` with a random 32-byte salt kept by the owner) and sends a **shielded transaction from the sealer to the sealer's own address** with the memo `MOR1|<hash>` (`MOR1|<hash>|S` if salted). The value comes back to the sealer; only the network fee (0.0001 ZEC) is spent.
  2. The sealer gives a verifier three things: the file, the wallet's **Unified Full Viewing Key (UFVK)**, and, for a salted seal, the salt.
  3. `python -m mor verify FILE --ufvk-file KEY [--salt S]` recomputes the hash and looks for it in the memos the key holder wrote. Result: `SEALED … existed no later than block H (time T)` or `NOT FOUND` (the file changed, the salt is wrong, or this key never sealed it). **One seal, no wallet:** `python -m mor verify FILE --ufvk KEY --txid T` fetches only that transaction and opens its outputs on your machine with [`tools/mor-vk`](tools/mor-vk) (official `orchard` / `sapling-crypto` crates; `cargo build --release` once): `VALID` or `NOT VALID` in about a second, for Mör seals and for zots/ProofStamp stamps (`verify-zots … --light`); it does not show who wrote the memo, `mor who` does (`tests/test_lightvk.py`).
  4. `python -m mor batch DIR --salt --proofs OUT` seals every file in a folder with **one** memo `MOR1|<merkle root>|B<n>` (RFC 9162 Merkle tree over salted file commitments) and writes one inclusion proof per file. Once the seal is mined, `python -m mor proofs MANIFEST --ufvk-file KEY` records its transaction, block height and time in every proof. Each document is then handed out with its own proof and checked alone (`mor verify FILE --proof P`, or the web page); the proof shows nothing about the other documents of the batch. `python -m mor prove FILE --batch MANIFEST` makes the proof for a single file.
     **Seal and deliver in one transaction:** `python -m mor batch-send DIR --to recipients.json --salt` sends ONE shielded transaction with N+1 outputs: the root memo to the sealer itself, and to each recipient's unified address a memo `MOR1P|<root>|<index>|<n>|<path>` with that file's own Merkle path (up to 1024 files the whole path fits in the 512-byte memo; larger batches get a compact form, the path's hash, with the path in the `.mor-proof.json`). Each graduate's wallet decrypts only its own output, and checks the diploma with `python -m mor verify FILE --salt S --inbox --seals proof/seals-all.testnet.json --chain zecd --rpc THEIR_WALLET`: `IN BATCH`, then `SEALED` only if the sealer's own output in that same transaction carries the root (a proof memo from anyone else is `NOT SEALED`). Live: three diplomas to three separate wallets in [`4165d1eb…5e23`](https://testnet.cipherscan.app/tx/4165d1ebb00aeb813b8d8bd5047312de15cc96b99da60fec095017e09ba25e23) (block 4765122, fee 0.00025 TAZ), each wallet held one memo and verified its own diploma, not another's ([log](docs/runs/batch-send-2026-12-20.txt), `tests/test_batch_send.py`). The idea of one transaction with a personal output per participant comes from Fair Mafia ([COMPARE.md](docs/COMPARE.md#fair-mafia-one-transaction-a-personal-output-for-each)).
  5. **No zecd? Seal from any wallet with a link.** A seal is only a payment to yourself with a memo, so `python -m mor link FILE --to <your own unified address> [--salt]` prints a ZIP 321 link, `zcash:<address>?amount=0.0001&memo=<base64url of MOR1|<hash>>`, and writes the receipt. Open or scan it in the wallet that owns that address and send: the value comes back, only the fee is spent, and `mor verify` finds it like any other seal. Paid by anyone else, the same link is a stranger's memo and never counts (`tests/test_link.py`). The link shows the commitment to whoever sees it, so keep it on your own device. Step by step, with verification by your own key: [docs/SEAL_YOURSELF.md](docs/SEAL_YOURSELF.md).
  6. `python -m mor supersede OLD NEW` writes `MOR1|SUPERSEDE|<old>|<new>`: the sealer states that a newer version replaces an older one. Verifying the old file then reports `SUPERSEDED by …`.
     **Revoke** a record that must no longer be accepted, with no replacement (a diploma issued in error, a cancelled certificate): `python -m mor revoke <commitment> [--reason issued-in-error]` writes `MOR1|REVOKE|<commitment>[|<reason>]` from the sealer's wallet. `verify` and `who` then still show where the file was sealed, add `REVOKED by the sealer at block H … do not accept it as valid`, and exit 1; the web checker shows the same red verdict in all three languages. A batch leaf is revoked by its own commitment, so one diploma of a batch can be withdrawn and the other four stay valid. Only memos the sealer's wallet spent in count, so nobody else can revoke a seal by sending a memo to the sealer's address; a revocation mined before the seal, or not mined yet (`REVOCATION PENDING`), does not count. Live on testnet: [docs/runs/revoke-2026-12-20.txt](docs/runs/revoke-2026-12-20.txt) (`tests/test_revoke.py`).
  7. `python -m mor export --ufvk-file KEY -o seals.json` writes the seal list (only `MOR1` memos, nothing else from the wallet) for **web/index.html**, a static page in Kazakh, Russian and English that hashes a file inside the browser and checks it against that list. Nothing is uploaded; the page's Content-Security-Policy allows one host only, a public testnet explorer, which the page asks only when **Check on the chain** is pressed (it sends the transaction id, never the file, salt or proof).

  8. **Crash-safe and reorg-aware.** `seal` and `batch` write an intent record before sending, so a rerun after a crash finds the transaction in the wallet's sent list instead of paying twice (`tests/test_crash_safe.py`); `verify` says `SEALED` only after 10 confirmations (`--min-conf`), `PENDING` before, and `REORGED` (reseal) if a proof's recorded block hash is no longer at that height (`tests/test_finality.py`).

  **What a seal proves, and what it does not.** A seal proves that these exact bytes existed no later than the block that mined the seal, that they have not changed since, and that the seal was made by whoever holds the spending key behind the given viewing key. **Timestamping does not prove that the content is true, who wrote it, or who owns it.** Anyone can seal a copy of someone else's file. A seal also does not prove the file did not exist earlier. `mor` prints this reminder with every result.

### Category III: what is asked → where it is in Mör
Every idea and developer resource of the [Records & Verification page](https://buildz.cash/category/records-verification), quoted exactly (page text saved on 2026-12-20 in [docs/category-iii.txt](docs/category-iii.txt); `tests/test_readme.py` checks the quotes, one row each). Seals 6 to 8 below were made for this table on the published sealer wallet ([PROOF.md](PROOF.md#every-seal-of-the-wallet)), and on 2026-12-20 four more for the grant and proof-of-funds rows ([PROOF.md](PROOF.md#seals-9-to-12-grant-spends-and-a-proof-of-funds)) and two for a deadline by block height ([PROOF.md](PROOF.md#seals-13-and-14-a-deadline-by-block-height)). Side by side with every resource, and where the others are stronger: [docs/COMPARE.md](docs/COMPARE.md). `python -m mor resources` prints each resource, what Mör does with it (a command and its test) and what not, and fails if a test it names is missing ([docs/RESOURCES.md](docs/RESOURCES.md)).

A competing zots-based project, ProofStamp, checked with Mör's own code (`python -m mor verify-zots`: the stamps of their published receipts, one single and one batch of 4, VALID with their published viewing key) and compared row by row, including where it is stronger: [docs/COMPARE.md](docs/COMPARE.md#proofstamp-zopentimestamps-ported-to-nu8).

One viewing key per department, live: a Registrar and a Finance wallet each sealed one document (block 4765899); each key verifies its own seal with `mor verify --ufvk-file --txid` and opens nothing in the other's transaction ([examples/departments](examples/departments/disclosure.json), [run log](docs/runs/departments-2026-12-20.txt)). Next to Z-Swarm, which shows per-room keys in 3D on a local chain: [docs/COMPARE.md](docs/COMPARE.md#z-swarm-device-journals-one-viewing-key-per-room).

| Asked (quoted) | Where it is, with evidence | Status |
|---|---|---|
| **Payment receipts**: “Generate and verify evidence of an individual shielded payment.” | Done with the listed resource zreceipt, not by Mör's own code: as published it could not read NU8 testnet transactions; with its librustzcash crates updated ([patch](docs/zreceipt-nu8.patch)) it made a receipt for the sealer wallet's 0.001 TAZ payment `9f76e7ed…` that opens that one output only (amount, recipient, memo), verified against the raw transaction ([docs/receipts/9f76e7ed.verified.json](docs/receipts/9f76e7ed.verified.json)). The same receipts show a seal without the viewing key: `mor verify FILE --zreceipt …` (`tests/test_records.py`) | done with zreceipt; who paid is not proven (no ZIP 311 spend-authority proof) |
| **Expense verification**: “Let employees submit evidence of purchases without revealing unrelated transactions.” | `mor statement` (one CSV row per transaction of a wallet), `mor rows` (one file per row), `mor batch --salt`: the employee hands over only the purchase rows, each with its proof, plus a zreceipt for the payment. Live: row 4 of [examples/statement](examples/statement) is the payment `9f76e7ed…`, sealed in `dbec1b5f…` (block 4763711); `tests/test_records.py` ties it to the receipt's txid and amount | done, live; the statement is our sealer wallet's, not a real employee's |
| **Selective financial disclosure**: “Export information about selected transactions for an auditor.” | The same flow: the auditor receives rows 1 and 4 of the 9 and their [proofs](examples/statement/proofs); each verifies alone, a changed amount fails, a proof names no other row (`tests/test_records.py::test_disclose_two_rows_to_an_auditor`). Here all 9 rows are published so anyone can re-check | done, live |
| **Document verification**: “Build a document registration interface using existing timestamping tools.” | `mor seal` / `verify` / `batch`, the web page ([mor-seal.pages.dev](https://mor-seal.pages.dev/)), 20 live seals ([PROOF.md](PROOF.md)), an independent watch-only check ([log](docs/runs/independent-verify-2026-12-19.txt)); compared row by row with zOpenTimestamps ([COMPARE.md](docs/COMPARE.md#zopentimestamps-the-closest-tool)) | done, live |
| **Grant expenditure verification**: “Match disclosed payments against approved project expenses.” | The grantee seals one record per spend (`mor grant-spend`: grant, budget line, amount, sha256 of the invoice; salted). The reviewer's `mor grant-check` says MATCHED only if every invoice is the file its sealed record names, every record was sealed by the grantee's wallet, each line stays within its approved amount, no invoice is claimed twice and the sealed amounts add up to the reported total; a spend paid in ZEC is matched with a zreceipt of the payment (tested on `9f76e7ed…`). Live: [examples/grant-milestone](examples/grant-milestone), a demo milestone with the budget fields of the Zcash Community Grants form, three spends sealed in [`e587969e…`](https://testnet.cipherscan.app/tx/e587969ee0537ffc4925dfe61823675632afaf5eb1e6a81d7bff287664c337d6) (block 4764896), [`cf6e4d3a…`](https://testnet.cipherscan.app/tx/cf6e4d3af01789d2ba90ec31aad6b9f35a882c03e11e0f7808933c0b163a1741) (4764901), [`8d446516…`](https://testnet.cipherscan.app/tx/8d4465169109be9df3c81a0ea77069def601e8ae2bd37f0e421ecdefc769e4d3) (4764905): MATCHED offline and with the viewing key; an edited invoice, a changed total, an unapproved line, a line over budget, a double claim, another grant's or another wallet's spend each fail (`tests/test_grants.py`, [run log](docs/runs/grants-and-funds-2026-12-20.txt)). Ashyq Qor also ties milestone payouts to sealed reports ([GOVERNANCE_FIT.md](https://github.com/waynescript1-ctrl/ashyq-qor/blob/main/docs/GOVERNANCE_FIT.md), `975cd7e7…`) | done, live (demo grant and invoices); a seal shows a record existed by its block, not that the invoice is genuine |
| **Certificate verification**: “Allow institutions to issue certificates that recipients can independently verify.” | [examples/certificates](examples/certificates): 5 diplomas of a fictional institution in one salted batch, [`66a988ce…`](https://testnet.zcashexplorer.app/transactions/66a988ce0031327c012f41d2dcca18d65027e9dddd1c9f3a16e9d88081b0ac5a) (block 4763700). Each graduate checks their own with its proof, offline or in the web page's Certificate mode (diploma + txid or [zreceipt](docs/receipts/66a988ce.zrcpt.txt) → VALID / NOT IN BATCH, in the browser, `tests/test_certificate.py`, `tests/test_browser.py`); `mor who` confirms the issuer's published wallet sealed it; a proof shows no other graduate (`tests/test_records.py`). `mor batch-send` also delivers each graduate's proof into their own wallet in the sealing transaction: live, 3 diplomas to 3 wallets in `4165d1eb…` (block 4765122), each verified from its own wallet ([log](docs/runs/batch-send-2026-12-20.txt), `tests/test_batch_send.py`) | done, live (demo data) |
| **Sealed submissions**: “Record commitments to competition entries before a deadline.” | Commit: `mor seal entry --salt` (only a salted hash, in an encrypted memo). Reveal: hand over the file and its receipt; `mor verify … --deadline-height H` or `--deadline T` answers ON TIME or LATE. Live: [examples/sealed-submission](examples/sealed-submission), [`2d0509e8…`](https://testnet.zcashexplorer.app/transactions/2d0509e8bbf9470ed7c0f009786f5aa4895f6f23a6b98e0d2d8e00bfef89eae0) (block 4763705), ON TIME for 2026-12-20 23:59 UTC+5 (`tests/test_records.py`). A whole call at once, with no wallet: `mor tender DIR` takes the entries and receipts handed in and the call's deadline block, and answers ON TIME, LATE, PENDING or FAIL per entry through a public explorer; live in [examples/tender](examples/tender), bid A sealed in [`2cf69ea2…`](https://testnet.cipherscan.app/tx/2cf69ea2ef747695361431d9558792e0608290f1f01b298dbce2ed8e8b7a4560) (block 4765020) is ON TIME and bid B in [`f0561dd1…`](https://testnet.cipherscan.app/tx/f0561dd167a3dad3f82e96bfddd032a2bed5ac2cbcb969bdbd1d2cb8093fd5c6) (block 4765026) is LATE for deadline block 4765021; a changed bid, an unknown or reused transaction fail (`tests/test_tender.py`, `tests/test_live_explorer.py`, [run log](docs/runs/tender-deadline-2026-12-20.txt)) Who sealed first, without showing what: `mor priority DIR` ranks salted reports (a bug report, an invention, an idea) FIRST, SECOND, … or TIE by block, printing no text, advisory ID or salt; `mor rules-at DIR --block N` tells which sealed version of the rules was in force at a block (versions chained with `seal --replaces`). Live in [examples/bug-bounty](examples/bug-bounty): report 1 in [`6f282524…`](https://testnet.cipherscan.app/tx/6f282524b328cf4bc58b2fb4e61d9fb527179071b93099dbfea0ed3133e01f73) (block 4765059) is FIRST under rules version 1 ([`43005c79…`](https://testnet.cipherscan.app/tx/43005c7978cbe72ab5e7f36e3c7a09499fdd69eb31cc08cdd2c184b325ab0542), block 4765057), report 2 in [`19fa2026…`](https://testnet.cipherscan.app/tx/19fa202650c44a9b9a6001be385de1e847c8a84369791e465090b184f9f34e62) (block 4765069) is SECOND under version 2 ([`863bb0a7…`](https://testnet.cipherscan.app/tx/863bb0a78e948e0bc52bfdfe4d0b6469a75899745742757a900e1cbd8e914628), block 4765062); a changed report, a copied receipt, or with the viewing key a receipt naming another transaction fail (`tests/test_priority.py`, [run log](docs/runs/priority-2026-12-20.txt), [next to ShieldedBounty](docs/COMPARE.md#shieldedbounty-a-bug-bounty-record-on-zcash)) | done, live; without the viewing key the explorer cannot read the memo, so the entry-to-transaction link rests on the receipt |
| **Proof of funds**: “Research a mechanism for proving a balance threshold without revealing the balance.” | Built as an honest interim and researched beyond it ([docs/PROOF_OF_FUNDS.md](docs/PROOF_OF_FUNDS.md)): the verifier picks a challenge and a threshold T; `mor funds-claim` seals a claim carrying that challenge in a self-send worth exactly T, which the wallet can only make if it controls at least T + fee; `mor funds-check` shows it to that verifier alone with a zreceipt of the one output (value and memo, nothing else of the wallet) or with the viewing key (also: the wallet itself spent). Nothing is public: the chain shows a shielded transaction. Live: [examples/proof-of-funds](examples/proof-of-funds), 0.005 TAZ in [`be4a972d…`](https://testnet.cipherscan.app/tx/be4a972dbb3514dfa45a6c46364ff69c80d3b09e3551bff5ac66173284858e47) (block 4764913): FUNDS SHOWN both ways; another verifier's challenge or a raised threshold fails (`tests/test_funds.py`, [run log](docs/runs/grants-and-funds-2026-12-20.txt)) | done, live, as a threshold shown to one verifier at one block: not that the funds are still held later, not the full balance, and with a zreceipt alone not who sent it; the zero-knowledge version is research only |
| **zreceipt**: “Explore an experimental payment-disclosure implementation and its current verification limits, including incomplete spend-authority proofs.” | Built and used: receipts for 5 seals and 1 payment, with the raw transactions ([docs/receipts/](docs/receipts)); the NU8 fix ([patch](docs/zreceipt-nu8.patch)); limits in [COMPARE.md](docs/COMPARE.md#zreceipt) | used |
| **ZIP-311**: “Read the draft specification for disclosing selected shielded spends and outputs.” | Output part built on the zreceipts: `mor disclose` makes a disclosure (`txid`, `msg` = the verifier's challenge, each output's pool, index and `ock`) with a preview of what it reveals and the ZIP 311 BLAKE2b-256 digest; `mor disclosure-check` runs step 1, the challenge and step 5 as zreceipt recovered it. On seal 12: `OUTPUTS DISCLOSED`, 500000 zat, the memo is the claim's seal ([zip311-disclosure.json](examples/proof-of-funds/zip311-disclosure.json), `tests/test_disclosure.py`, [RESOURCES.md](docs/RESOURCES.md#zip-311--partial)) | partial: no spend proof or `spendAuthSig`, so no disclosure is complete under step 1 and `msg` is unsigned; the encoding is Mör's own (ZIP 311 has none) |
| **Selected-Payment Receipts SDK**: “Explore a proposed SDK for payment-specific evidence, disclosure previews and independent verification.” | The disclosure preview is `mor disclose`; the SDK's three separate reports are `mor disclosure-check` / `verify --zreceipt` (output evidence), `mor grant-check` with a zreceipt of the payment (invoice matching) and `mor check-explorer` (confirmation) (`tests/test_disclosure.py`, `tests/test_grants.py`, [RESOURCES.md](docs/RESOURCES.md#selected-payment-receipts-sdk--partial)) | partial: no wallet export, not field-selective; the SDK has no code to run |
| **Tachyon Payment Receipts**: “Explore a proposal for payment receipts in Tachyon's evolving payment protocol.” | What Mör proves from one output's receipt, without a viewing key, already works: a seal (`mor verify FILE --zreceipt`), an output disclosure, a proof of funds (`tests/test_records.py`, [RESOURCES.md](docs/RESOURCES.md#tachyon-payment-receipts--partial), [COMPARE.md](docs/COMPARE.md#tachyon-payment-receipts)) | partial: no Tachyon network to test on, `cm` is not recomputed; `mor who` and `export` need viewing keys |
| **zOpenTimestamps**: “Build on experimental, testnet-only file timestamping tools that anchor hashes to the Zcash blockchain.” | Run on 2026-12-20 on the file of seal 1 ([log](docs/runs/zots-2026-12-20.txt)): on the NU8 testnet zOTS sees no funds sent to it and parses no current (v6) transaction, so it could neither stamp nor verify; Mör verified the same file three ways (viewing key, zreceipt without a key, public explorer). The zOTS CLI builds (`-p zots-cli`; the whole workspace fails on Windows). Row by row at commit `a83e060c…` ([COMPARE.md](docs/COMPARE.md#zopentimestamps-the-closest-tool)): zOTS is stronger in BLAKE3, a compact embeddable proof, Nostr sharing and a desktop app; Mör in salts, batches, refusing a stranger's memo, verifying with a viewing key or a zreceipt instead of a seed | compared; run, failed on NU8 |
| **ZProof**: “Read a research proposal for proving data existence and integrity without revealing the underlying data.” | Mör builds what it proposed (local hashing, only a salted hash in an encrypted memo, a spec with [test vectors](tests/vectors/vectors.json) that Python and the browser reproduce, `tests/test_vectors.py`) ([RESOURCES.md](docs/RESOURCES.md#zproof--partial), [COMPARE.md](docs/COMPARE.md#zproof)) | partial: no Rust library, no zero-knowledge statement about the content |
| **librustzcash**: “Explore maintained Rust libraries for Zcash transactions, keys and wallet development.” | Mör talks to zecd (built on it) over JSON-RPC; its crates were used directly to bring zreceipt to NU8 ([patch](docs/zreceipt-nu8.patch)) | used through zecd and zreceipt |
| **Zcash Wallet SDKs**: “Implement wallet functionality and shielded payments on mobile.” | No mobile app; `mor link` makes a ZIP 321 link a mobile wallet could pay to itself, not tried from a phone ([COMPARE.md](docs/COMPARE.md#zcash-wallet-sdks-swift-kotlin)) | not done |
| **Zcash Testnet**: “Test wallet functionality and transactions without spending real ZEC.” | 21 live seals and one revocation of one published wallet ([PROOF.md](PROOF.md)), seals 1 to 8 checked offline by `python -m mor check-testnet --offline`, 9 to 12 by `grant-check` and `funds-check`, 13 to 18 by `tender`, `priority` and `rules-at`, 19 (a `batch-send` to three wallets) by each recipient's `verify --inbox` (offline in `tests/test_batch_send.py`), 20 (a `grant-spend` record of the P41 payout) by `mor verify` with the viewing key ([log](docs/runs/pathseal-2026-12-20.txt)); all 20 by `check-explorer` with no wallet | used, live |

Also in Mör beyond the page: versions of a record (`seal --replaces TXID`, `tests/test_versions.py`), corrections (`supersede`), who sealed it (`mor who`, `tests/test_who.py`), finality and reorgs (`tests/test_finality.py`). **Timestamping does not prove truth, authorship or ownership**; Mör prints this with every result.

## 3. Zcash Integration
- **How does your project use or contribute to Zcash?**
  Every seal is a real shielded Zcash transaction to the sealer's own Orchard receiver (`z_sendmany` from `ANY_ORCHARD`). On today's testnet (NU8, after NU6.3) zecd reported the first two seal transactions in the **Ironwood** pool, which is where payments to Orchard receivers land now (`pool=ironwood` in [`docs/runs/independent-verify-2026-12-19.txt`](docs/runs/independent-verify-2026-12-19.txt)). Its encrypted 512-byte memo carries the commitment. Verification reads those memos back through a **watch-only wallet built from the sealer's UFVK alone** (`zecd init --ufvk`), so the verifier needs no seed, no spending key, and no trust in our server: there is no server.
  The rule that makes seals unforgeable: a viewing key also shows memos that *other people sent to* the sealer's address, and anyone can send any memo to a published address. `mor` accepts a memo only from a transaction **in which the sealer's wallet spent** (it has a `send` entry), which only the spending-key holder can create. A memo that merely arrived is never a seal (`tests/test_chain.py::test_memo_from_a_stranger_is_never_a_seal`).
- **Which Zcash tools, libraries or protocols does it use?**
  - [zecd](https://github.com/zecrocks/zecd) 0.11.0-rc1 (Bitcoin-Core-style JSON-RPC wallet server, light client over the public `testnet.zec.rocks` lightwalletd): `z_sendmany`, `z_waitforoperation`, `getnewaddress`, `z_listtransactions`, `getblockchaininfo`, `getwalletinfo`.
  - Shielded memos (ZIP 302 text memos), Unified Addresses and Unified Full Viewing Keys (ZIP 316), Orchard receivers (Ironwood pool on current testnet).
  - Python standard library only (`hashlib`, `urllib`); the web page uses only the browser's `crypto.subtle`.
- **What information remains private, if applicable?**
  - The file never leaves the owner's machine; only its hash is committed.
  - **The hash itself is not public either.** It sits in an encrypted shielded memo; a chain observer sees a shielded transaction and nothing else, not the hash, not the amount, not that it is a seal. (On a transparent chain the hash would be public forever.)
  - With `--salt`, even someone holding the viewing key cannot confirm a guessed file without the salt, which the owner reveals only to the person who should verify that one file.
  - In a salted batch each file has its own salt; a proof for one file carries only that file's salt and sibling hashes, which reveal nothing about the other files.
- **Who can access this information, if applicable?**
  - Holders of the sealer's UFVK see the seal memos (hashes, heights, times) **and every other transaction of that wallet** (amounts, memos). A UFVK cannot be revoked. So: **use a dedicated wallet (or account) only for seals**, and give its UFVK only to verifiers. Our testnet demo publishes the viewing key of its dedicated sealer wallet on purpose.
  - Holders of a salt can confirm the one file it belongs to.
  - Nobody else can see anything.

## 4. Installation
- **Prerequisites:**
  - Python 3.10+ (CI matrix: Ubuntu, Windows and macOS × Python 3.10, 3.12, 3.13; developed on 3.13 under Windows 11).
  - For the live mode only: zecd 0.11.0-rc1 on Linux or WSL2 (no Docker needed); `tools/zecd_wallet.py install` downloads it and checks its sha256. A sealing wallet needs a little testnet ZEC (0.0001 per seal for the fee).
  - For the web-parity tests only: Node 18+. For the browser tests only: Playwright and its Chromium (`python -m pip install playwright`, `python -m playwright install chromium`).
- **Dependencies:** none at runtime (standard library). `pytest` for the tests.
- **Installation steps:**
  ```
  git clone https://github.com/waynescript1-ctrl/mor.git
  cd mor
  python3 -m venv .venv && . .venv/bin/activate    # Windows: py -m venv .venv, then .venv\Scripts\activate
  python -m pip install pytest                     # only to run the tests
  ```

## 5. Running the Project
- **Configuration requirements:**
  - Offline (default): nothing. `--chain mock` stores a pretend chain in `.mor-mock/`.
  - Live: `--chain zecd --rpc http://127.0.0.1:<port>/`, RPC password in the environment variable `ZECD_RPC_PASSWORD` or in a file given with `--env-file` (it is read, never printed). The wallet's network is checked: mainnet is refused unless `--allow-mainnet` is given, and a testnet key is refused against a mainnet wallet.
- **Commands to run the project:**
  **One command, offline, whole flow** (seal, verify, change one character and fail, salted seal, batch of 6 pages and a proof, supersede, export for the web page):
  ```
  python -m mor demo
  ```
  Then open `web/index.html` in a browser, load `demo-out/seals.json`, and drop any file from `demo-out/` (for `contract_rent.txt` paste the salt from `demo-out/contract_rent.txt.mor.json`; for a lab page add its `.mor-proof.json`).

  Individual commands (add `--chain zecd --rpc URL` for the live chain):
  ```
  python -m mor seal thesis.pdf --salt                 # writes thesis.pdf.mor.json (receipt; holds the salt)
  python -m mor link thesis.pdf --to utest1y28lfjqqce8f6uurmlheazhftwkplamz2vdmvt2evkpdymd5lzh4eaawn5zqv9l0d99smzgx4fm4nd07d73k5vkdvqmdjq9d6ycnl8jg --salt   # the same seal as a ZIP 321 link; your own wallet's address in place of this testnet one
  python -m mor verify thesis.pdf --ufvk-file sealer.ufvk.txt --salt <64 hex>
  python -m mor batch lab_notebook/ --salt             # writes lab_notebook.mor-batch.json (private: salts)
  python -m mor prove lab_notebook/page_04.txt --batch lab_notebook.mor-batch.json --ufvk-file sealer.ufvk.txt
  python -m mor verify page_04.txt --ufvk-file sealer.ufvk.txt --proof page_04.txt.mor-proof.json
  python -m mor supersede <old hash> <new hash>
  python -m mor revoke <hash> --reason issued-in-error   # withdrawn: verify and who answer REVOKED, exit 1
  python -m mor seal thesis_v2.pdf --replaces <txid of the thesis_v1 seal>   # a new version: verify says "version 2"
  python -m mor who thesis_v2.pdf --ufvk-file org.ufvk.txt --org "Example Fund" --receipt thesis_v2.pdf.mor.json
  python -m mor export --ufvk-file sealer.ufvk.txt -o seals.json
  python -m mor site                                   # static page + sealed example -> dist/site/, ready to upload
  python -m mor statement -o statement.csv --chain zecd --rpc URL   # one row per transaction of the wallet
  python -m mor rows statement.csv --out rows/         # one file per row; then batch rows/ --salt, hand out rows
  python -m mor verify entry.zip --receipt entry.zip.mor.json --ufvk-file org.ufvk.txt --deadline 2026-12-20T18:59:00Z
  python -m mor verify thesis.pdf --zreceipt verified.json   # no viewing key: a zreceipt for the seal's output
  python -m mor grant-spend invoice.pdf --grant G-1 --line services --amount 900.00   # grantee: seal one spend
  python -m mor grant-check examples/grant-milestone/report.json --seals examples/grant-milestone/spend-seals.testnet.json   # reviewer
  python -m mor funds-claim --min 0.005 --challenge <verifier's nonce> --verifier "Example Bank"   # prover
  python -m mor funds-check funds-claim.json --receipt funds-claim.json.mor.json --challenge <nonce> --zreceipt verified.json
  ```
  Exit codes: 0 sealed/ok, 1 not found or changed, 2 error.

  **Live verification of our testnet seal with nothing but the public viewing key** (Linux/WSL2):
  ```
  export ZECD_RPC_PASSWORD=<any password you choose for your local wallet>
  python tools/zecd_wallet.py install
  python tools/zecd_wallet.py init --ufvk-file proof/sealer.ufvk.txt --birthday $(cat proof/sealer.birthday.txt)
  python tools/zecd_wallet.py up                      # watch-only, RPC 127.0.0.1:18282; syncs in about a minute
  python -m mor verify proof/sealed-on-testnet.txt --ufvk-file proof/sealer.ufvk.txt --chain zecd --rpc http://127.0.0.1:18282/
  ```
  The helper names its wallet `morwatch` and uses port 18282. If you already have a zecd wallet with that name or port, add `--name <other> --port <other>` before the subcommand (`init`, `up`, `down`) and give the same port in `--rpc`; otherwise the verify step ends with `HTTP 401 Unauthorized`.

## 6. Testing
- **Steps to test the project:**
  ```
  python -m pytest -q
  python -m mor demo
  ```
  GitHub Actions (`.github/workflows/ci.yml`) runs both on Ubuntu, Windows and macOS with Python 3.10, 3.12 and 3.13, Node 20 and Playwright's Chromium.
- **Expected results:** `pytest` ends with `445 passed` and no failures (`444 passed, 1 skipped` where no zip321-kit checkout or install is present, as in CI: that test runs zip321-kit's parser; where Playwright or its Chromium is missing, the 13 browser tests are skipped too: `431 passed, 14 skipped`, or `432 passed, 13 skipped` when zip321-kit is present; with neither Playwright nor the Rust `tools/mor-vk` build (the common setup), `431 passed, 14 skipped` when zip321-kit is present and `430 passed, 15 skipped` without it; the 12 live tests (marker `live`: 11 in `tests/test_live_explorer.py`, 1 in `tests/test_scenarios.py`) ask the public testnet explorer about our real seals and are skipped when it cannot be reached, with `MOR_NO_NETWORK=1`, or with `-m "not live"` ([their run](docs/runs/live-tests-2026-12-20.txt)); one test in `tests/test_lightvk.py` runs the Rust `tools/mor-vk` and is skipped where it is not built and `MOR_VK` is unset (one more skipped; the other light-check tests replay its saved output); every other test runs offline; `tests/test_readme.py` checks these numbers against the collected tests), and the demo ends with `DEMO OK: every step behaved as expected`. What the tests cover: [docs/TESTING.md](docs/TESTING.md).

### Proof (live testnet)
The first of the wallet's twenty-one live seals and one revocation (all of them in [PROOF.md](PROOF.md#every-seal-of-the-wallet)), made on 2026-12-19 from a dedicated zecd testnet sealer wallet (funded with 0.01 TAZ) to its own address and verified through a separate **watch-only** zecd wallet created from the viewing key alone:

| | |
|---|---|
| Sealed file | [`proof/sealed-on-testnet.txt`](proof/sealed-on-testnet.txt) (404 bytes) |
| Commitment (sha256) | `1ae63081a6af993b5c00de78206e36655cfdc60b7dd872c8cbcb59a6d36a0e4d` |
| Memo | `MOR1\|1ae63081a6af993b5c00de78206e36655cfdc60b7dd872c8cbcb59a6d36a0e4d` |
| Transaction id | `dacf40f5e30d0ce08d5f9e69baa09e75bdd70ccfcfd6cdc9946b7ba0bf2773b4` |
| Block height | **4762100** (Zcash testnet), block time 2026-12-19 10:34:10 UTC |
| Sealer's viewing key | [`proof/sealer.ufvk.txt`](proof/sealer.ufvk.txt) (testnet UFVK of a fresh wallet made only for seals, birthday in [`proof/sealer.birthday.txt`](proof/sealer.birthday.txt)) |
| Verification log | [`proof/verify-testnet.txt`](proof/verify-testnet.txt): `SEALED` for the file, `NOT FOUND` for a copy with one letter changed |
| Exported seal list | [`proof/seals.testnet.json`](proof/seals.testnet.json): load it in `web/index.html` with the sealed file |

On a block explorer the transaction is an ordinary shielded transaction: the memo and the hash are not visible without the viewing key.

### Used by Ashyq Qor
Ashyq Qor, our sister fund on Zcash testnet, used the same sealer wallet for four batch seals on 2026-12-19, one proof per document:

| Seal | Block | Documents | What for |
|---|---|---|---|
| `975cd7e7…c080` | 4762217 | 5 | quarterly report (md, csv), audit export, two paid AI reports and their books; sealed with `mor batch` ([docs/USED_BY_ASHYQ_QOR.md](docs/USED_BY_ASHYQ_QOR.md)) |
| `85baacf9…f89d` | 4762782 | 7 | the fund's period `2026-Q4`, sealed by its own `python -m tools seal`, which calls Mör |
| `664ba365…4bc7` | 4763093 | 4 | period `2026-Q4-path-live`: the fund's export holding one live donation (tx `37dad241…`, block 4763020, paid from Unstoppable KZ), the auditor's view and the quarterly report; step 5 of [PATH_LIVE.md](https://github.com/waynescript1-ctrl/ashyq-qor/blob/main/docs/PATH_LIVE.md) |
| `f3fc8270…6eb3` | 4763167 | 1 | the committee's reasoning on a donor's dispute; the committee's `RESOLVE` transaction `ac36c9bd…` (block 4763171) names this seal and the next payout counts only with it ([LIVE_RUN_3.md](https://github.com/waynescript1-ctrl/ashyq-qor/blob/main/docs/LIVE_RUN_3.md)) |

Every document and proof is in `examples/` and is checked by `python -m mor check-testnet --offline`. Ashyq Qor's `python -m tools seal` calls Mör (as a library, or Mör's command line), but someone runs it at the end of a period: there is no schedule.

Where Mör sits on the path of one donation:

![Path of one donation: payment link checked (zip321-kit), paid from a wallet in tenge terms (Unstoppable KZ), recipient name verified (Zingo × ZNS), fund books, votes, audit and paid AI report (Ashyq Qor), documents sealed with a proof (Mör)](docs/path-of-money.svg)

## 7. Project Limitations
- **Incomplete features:**
  - Sealing from zecd is automatic (`mor seal`). From any other wallet, `mor link` gives a ZIP 321 link, but the person must open it in the wallet that owns the address and send it; we checked the link with zip321-kit's parser, not by paying it from a mobile wallet. A wallet that refuses to pay its own address cannot seal this way.
  - Verification needs a watch-only wallet synced from the sealer's wallet birthday (`tools/zecd_wallet.py init`). The web page, local or hosted, is a static file; there is no verifier server, on purpose.
  - <a id="what-the-chain-button-proves"></a>The web page checks against an exported seal list. Its optional **Check on the chain** button (and `python -m mor check-explorer`) asks the public CipherScan testnet API whether the transaction exists, is mined in the canonical chain and sits in the block the proof states, and whether that block lists it. That rules out an invented transaction or a false block. It cannot rule out a forged list that pairs a real transaction with another root, because the memo is encrypted and no explorer can read it; and it trusts the explorer's answer. The explorer sees your IP address and the transaction id. Testnet only. For a check that trusts nobody, run `mor verify` against your own watch-only wallet.
  - Mainnet is supported in code but was not run; only testnet was exercised (twenty-one live seals and one revocation: two files, ten salted files, two versions of a rules file, six batches of 5, 7, 4, 1, 5 and 9 documents and one `batch-send` of 3 diplomas; [PROOF.md](PROOF.md#every-seal-of-the-wallet)).
  - A batch proof checked without a seal list or a viewing key proves only that the document is a leaf of the proof's root; the tx and height in the proof are the proof maker's claim until the seal list or `mor verify --ufvk-file` confirms them. The page labels them that way.
  - In an unsalted batch, the sibling hashes in a proof let someone who guesses a neighbouring document confirm the guess; use `--salt` for batches you hand out piece by piece.
  - Showing a seal without the viewing key relies on zreceipt, a separate Rust tool: we ran it with its librustzcash crates updated for NU8 ([patch](docs/zreceipt-nu8.patch); its own tests were not rerun after the update), and `mor verify --zreceipt` trusts that tool's output for the memo. A zreceipt shows one output's memo, value and recipient (for a seal, the sealer's own address), not who sent it, and not the block: `mor check-explorer` gives that.
  - Statement rows (`mor statement`, `mor rows`) disclose rows of the wallet's own statement; they show the row was in the statement sealed at a block, not that the statement lists every transaction. For the payment itself use a zreceipt. Proof of funds (`funds-claim`, `funds-check`) shows a verifier that the wallet controlled at least T at one block; it does not show the funds are still there afterwards or the full balance, and the threshold T itself is revealed to that verifier ([what is and is not proven](docs/PROOF_OF_FUNDS.md)). Grant checks (`grant-check`) prove the spend records were sealed and add up; the invoices in `examples/grant-milestone` are invented, and a seal cannot show an invoice is genuine.
  - The certificates in `examples/certificates` are demo data of a fictional institution sealed by our sealer wallet; a real issuer publishes its own sealer wallet's viewing key on its own site.
- **Known issues:**
  - Block time is set by miners within consensus limits, so "no later than" time is approximate (normally minutes, at most a couple of hours); the block height is exact.
  - The viewing key shows the whole history of the wallet and cannot be revoked: use a wallet only for seals. Our published testnet key belongs to a fresh wallet made only for this demo (`tools/zecd_wallet.py create`); it shows its 0.01 TAZ funding, its seals, and one 0.001 TAZ test payment it made on 2026-12-19 to pay a link built by our sister project zip321-kit (tx `9f76e7ed02d46e7eb6901926d2b4aaf52960d4c2c45a2acec072cfa5bce23817`; its memo is not a seal and `mor` ignores it), and one 0.0015 TAZ payment in block 4764016 (2026-12-19 23:48:14 UTC) that funded a throwaway zOpenTimestamps test wallet (tx `589ad6622ca95245a9277658c750283a600dda3dd455b090d02b3cd5fb19b12f`, no memo; [log](docs/runs/zots-2026-12-20.txt)), nothing else.
  - A watch-only wallet whose birthday is later than the notes the sealer spent cannot see the spend, so `mor` cannot tell the seal from an incoming memo and answers `NOT FOUND` (it fails closed). We hit this ourselves; use the birthday published with the key.
  - A plain (unsalted) seal of a guessable file lets a viewing-key holder confirm a guess. Use `--salt` for anything guessable.
  - **Who sealed it: what `mor who` proves and what it does not.** An organization publishes the viewing key (UFVK) of its dedicated sealer wallet on its own website. Anyone loads it into a watch-only wallet (never a spending key; `mor` refuses spending keys and seed phrases and never prints a key, only a 16-hex fingerprint). `mor who` then confirms that the seal is in that wallet's history **as a transaction the wallet spent in**: a memo that merely arrived at the organization's address does not count, because anyone can send one. So it proves the seal was made by whoever controls that wallet's spending key, and that the transaction a receipt or proof names is the one found. It does **not** prove that the key belongs to the organization (that depends on where you got the key: its own site over HTTPS, not a copy someone forwarded), that a particular person or the board approved the seal, that the key holder still controls the wallet, or anything about the content. A published UFVK also lets everyone read that wallet's whole history, so it must be a wallet used only for seals. The web page cannot read the chain: its key field only checks that the pasted key's fingerprint is the one written in the loaded seal list, which is itself unsigned; the chain check is the command line.
  - **Versions** are claims by the sealer: `--replaces` links a new seal to an earlier transaction, and `verify` shows only links present in the sealer's wallet history. An older version is marked SUPERSEDED only once a mined newer seal naming it is known; it still proves it existed by its own block, and nothing stops a sealer from sealing a different "version 2" later, so the chain shows what the key holder declared, not which version is legally in force.
  - A supersede record does not delete anything: the old seal stays valid forever, and `verify` shows both.
  - A revocation is the sealer's statement, not a court's: it shows that the key holder withdrew the record at a block, not why. It cannot be undone on chain (sealing the same bytes again does not clear it; issue a new document instead), and a stolen spending key could revoke genuine records, so a verifier still checks where the viewing key was published. The reason code is public: never put personal data in it.
  - Each seal costs the network fee (0.0001 ZEC); use `batch` for many files.
  - The mock chain is a JSON file for demos and tests; it is not Zcash.

## 8. Demo

- **Link to your video presentation:** a short recorded walkthrough of this demo, linked below.

  Video: VIDEO_LINK

- **Link to your application:** the web verifier is a static page, `web/index.html`, hosted at [mor-seal.pages.dev](https://mor-seal.pages.dev/) (Certificate mode: [#certificate](https://mor-seal.pages.dev/#certificate)); it installs as an app on phones and computers ([docs/DEVICES.md](docs/DEVICES.md)). To open it locally, double-click the file (or open it in any browser): it carries the five sealed Ashyq Qor documents for the one-click check above, and it hashes your own file inside the browser and checks it against a seal list, with no network connection unless you press **Check on the chain**. `python -m mor site` writes `dist/site/` (the page, the bundled example, the documents and proofs), which can be uploaded to any static host as it is; nothing is deployed by the command.

**Try it in 60 seconds** (Python 3, no dependencies):

```
python -m mor demo
```

The demo ends with `DEMO OK: every step behaved as expected`. Then open `web/index.html`, load `demo-out/seals.json`, and drop any file from `demo-out/`. To check a real sealed Ashyq Qor document with its proof:

```
python -m mor verify examples/ashyq-qor-q4/documents/quarterly-0-4761185.md \
    --proof examples/ashyq-qor-q4/proofs/quarterly-0-4761185.md.mor-proof.json
```

## 9. Existing work and AI assistance
- **Existing work.** The zecd JSON-RPC client, the `z_sendmany` + `z_waitforoperation` send flow and the ZIP 302 memo decoding are copied and trimmed from our earlier project **ashyq-qor** (a donation-transparency tool on Zcash testnet, built before this event; files `core/chain_zecd.py`, `core/memo.py`). `tools/zecd_wallet.py` is adapted from its `infra/wsl_wallets.py` (same zecd release and checksum). The live seal was made by a fresh sealer wallet created for mor; only its 0.01 TAZ of funding came from a testnet wallet of that earlier project. Each reused piece names its origin in its docstring. For the Category III rows we also used [zreceipt](https://github.com/Cosmiq2025/zreceipt) (MIT, by Cosmiq2025) unchanged except for the dependency update in [docs/zreceipt-nu8.patch](docs/zreceipt-nu8.patch); only its outputs (receipts and what it verified) are in this repository. `tools/mor-vk` builds on the Zcash crates `orchard` 0.17.0, `sapling-crypto` 0.10.0 and `zcash_keys` 0.18.1, each licensed `MIT OR Apache-2.0` (their Cargo.toml; versions pinned in `tools/mor-vk/Cargo.lock`), used unchanged as dependencies. Everything else (the seal format, salted commitments, Merkle batches and proofs, supersede records, the authorship rule, the CLI, the web checker, the tests) was written for mor.
- **AI assistance.** Code, tests and this README were written with Claude (Anthropic) as a coding assistant, directed and reviewed by the author. The live testnet run was executed on the author's machine.
