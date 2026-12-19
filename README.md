# mor — private file seals on Zcash

*mor* is Kazakh «мөр», a seal. It records that a file existed no later than a given Zcash block and has not changed since, without putting the file, or even its hash, in public view.

## 1. Team
- Name: Begzat
- Role: author: product, use cases, testnet wallets and the live run (code written with AI assistance, see section 8)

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
  3. `python -m mor verify FILE --ufvk-file KEY [--salt S]` recomputes the hash and looks for it in the memos the key holder wrote. Result: `SEALED … existed no later than block H (time T)` or `NOT FOUND` (the file changed, the salt is wrong, or this key never sealed it).
  4. `python -m mor batch DIR [--salt]` seals every file in a folder with **one** memo `MOR1|<merkle root>|B<n>` (RFC 9162 Merkle tree over the file commitments). `python -m mor prove FILE --batch MANIFEST` makes a short inclusion proof for one file, which can be checked alone.
  5. `python -m mor supersede OLD NEW` writes `MOR1|SUPERSEDE|<old>|<new>`: the sealer states that a newer version replaces an older one. Verifying the old file then reports `SUPERSEDED by …`.
  6. `python -m mor export --ufvk-file KEY -o seals.json` writes the seal list (only `MOR1` memos, nothing else from the wallet) for **web/index.html**, a static page in Kazakh, Russian and English that hashes a file inside the browser and checks it against that list. Nothing is uploaded; the page's Content-Security-Policy forbids any network connection.

  **What a seal proves, and what it does not.** A seal proves that these exact bytes existed no later than the block that mined the seal, that they have not changed since, and that the seal was made by whoever holds the spending key behind the given viewing key. **Timestamping does not prove that the content is true, who wrote it, or who owns it.** Anyone can seal a copy of someone else's file. A seal also does not prove the file did not exist earlier. `mor` prints this reminder with every result.

## 3. Zcash Integration
- **How does your project use or contribute to Zcash?**
  Every seal is a real shielded Zcash transaction (Orchard) whose encrypted 512-byte memo carries the commitment. Verification reads those memos back through a **watch-only wallet built from the sealer's UFVK alone** (`zecd init --ufvk`), so the verifier needs no seed, no spending key, and no trust in our server: there is no server.
  The rule that makes seals unforgeable: a viewing key also shows memos that *other people sent to* the sealer's address, and anyone can send any memo to a published address. `mor` accepts a memo only from a transaction **in which the sealer's wallet spent** (it has a `send` entry), which only the spending-key holder can create. A memo that merely arrived is never a seal (`tests/test_chain.py::test_memo_from_a_stranger_is_never_a_seal`).
- **Which Zcash tools, libraries or protocols does it use?**
  - [zecd](https://github.com/zecrocks/zecd) 0.11.0-rc1 (Bitcoin-Core-style JSON-RPC wallet server, light client over the public `testnet.zec.rocks` lightwalletd): `z_sendmany`, `z_waitforoperation`, `getnewaddress`, `z_listtransactions`, `getblockchaininfo`, `getwalletinfo`.
  - Shielded memos (ZIP 302 text memos), Unified Addresses and Unified Full Viewing Keys (ZIP 316), Orchard.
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
  - Python 3.10+ (CI matrix 3.10, 3.12, 3.13; developed on 3.13 under Windows 11).
  - For the live mode only: zecd 0.11.0-rc1 on Linux or WSL2 (no Docker needed); `tools/zecd_wallet.py install` downloads it and checks its sha256. A sealing wallet needs a little testnet ZEC (0.0001 per seal for the fee).
  - For the web-parity tests only: Node 18+.
- **Dependencies:** none at runtime (standard library). `pytest` for the tests.
- **Installation steps:**
  ```
  git clone <this repository> mor && cd mor
  pip install pytest          # only to run the tests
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
  python -m mor verify thesis.pdf --ufvk-file sealer.ufvk.txt --salt <64 hex>
  python -m mor batch lab_notebook/ --salt             # writes lab_notebook.mor-batch.json (private: salts)
  python -m mor prove lab_notebook/page_04.txt --batch lab_notebook.mor-batch.json --ufvk-file sealer.ufvk.txt
  python -m mor verify page_04.txt --ufvk-file sealer.ufvk.txt --proof page_04.txt.mor-proof.json
  python -m mor supersede <old hash> <new hash>
  python -m mor export --ufvk-file sealer.ufvk.txt -o seals.json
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

## 6. Testing
- **Steps to test the project:**
  ```
  python -m pytest -q
  python -m mor demo
  ```
  GitHub Actions (`.github/workflows/ci.yml`) runs both on Python 3.10, 3.12 and 3.13 with Node 20.
- **Expected results:** `92 passed`, and the demo ends with `DEMO OK: every step behaved as expected`. The tests cover: the memo grammar (strict, no case folding, ZIP 302 non-text memos ignored); salted and streamed hashing; Merkle proofs for every leaf of trees of size 1–33 and 100, and tampered proofs (other content, position, size, path) failing; zecd reply shapes taken from real testnet output (self-send rows, the watch-only shape, a stranger's memo rejected, expired and unmined transactions); the CLI end to end on the mock chain (a different key sees nothing, wrong salt fails, the export leaves non-seal memos out, mainnet needs a flag); and the browser code (`web/mor.js`, run under Node) giving the same hashes, roots, memo parsing and verdicts as the Python code, including on the real testnet seal list.

### Proof (live testnet)
One real seal, made on 2026-12-19 from a dedicated zecd testnet sealer wallet (funded with 0.01 TAZ) to its own address and verified through a separate **watch-only** zecd wallet created from the viewing key alone:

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

## 7. Project Limitations
- **Incomplete features:**
  - Sealing goes through zecd's RPC. Any wallet that can send a memo to its own address can make a valid seal by hand (`MOR1|<sha256>`), but there is no mobile-wallet flow or ZIP 321 link yet.
  - Verification needs a watch-only wallet synced from the sealer's wallet birthday (`tools/zecd_wallet.py init`). There is no hosted verifier, on purpose.
  - The web page checks against an exported seal list; it does not read the chain itself. Whoever hands you `seals.json` could hand you a fake one, so the page is a convenience for people who trust the exporter. For a check that trusts nobody, run `mor verify` against your own watch-only wallet.
  - Mainnet is supported in code but was not run; only testnet was exercised (one live seal).
- **Known issues:**
  - Block time is set by miners within consensus limits, so "no later than" time is approximate (normally minutes, at most a couple of hours); the block height is exact.
  - The viewing key shows the whole history of the wallet and cannot be revoked: use a wallet only for seals. Our published testnet key belongs to a fresh wallet made only for this demo (`tools/zecd_wallet.py create`); it shows its 0.01 TAZ funding and its seals, nothing else.
  - A watch-only wallet whose birthday is later than the notes the sealer spent cannot see the spend, so `mor` cannot tell the seal from an incoming memo and answers `NOT FOUND` (it fails closed). We hit this ourselves; use the birthday published with the key.
  - A plain (unsalted) seal of a guessable file lets a viewing-key holder confirm a guess. Use `--salt` for anything guessable.
  - A supersede record does not delete anything: the old seal stays valid forever, and `verify` shows both.
  - Each seal costs the network fee (0.0001 ZEC); use `batch` for many files.
  - The mock chain is a JSON file for demos and tests; it is not Zcash.

## 8. Existing work and AI assistance
- **Existing work.** The zecd JSON-RPC client, the `z_sendmany` + `z_waitforoperation` send flow and the ZIP 302 memo decoding are copied and trimmed from our earlier project **ashyq-qor** (a donation-transparency tool on Zcash testnet, built before this event; files `core/chain_zecd.py`, `core/memo.py`). `tools/zecd_wallet.py` is adapted from its `infra/wsl_wallets.py` (same zecd release and checksum). The live seal was made by a fresh sealer wallet created for mor; only its 0.01 TAZ of funding came from a testnet wallet of that earlier project. Each reused piece names its origin in its docstring. Everything else (the seal format, salted commitments, Merkle batches and proofs, supersede records, the authorship rule, the CLI, the web checker, the tests) was written for mor.
- **AI assistance.** Code, tests and this README were written with Claude (Anthropic) as a coding assistant, directed and reviewed by the author. The live testnet run was executed on the author's machine.
