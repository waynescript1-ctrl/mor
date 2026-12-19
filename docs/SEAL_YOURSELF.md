# Seal your own file, from your own wallet

Everything in the README was sealed by one wallet, ours. This page is for everyone else: you seal a file
from **your** wallet, and later you (or anyone you give your viewing key to) check it. You need nothing from
us: no account, no server, no key of ours. Back to the [README](../README.md).

A seal is a shielded payment **from your wallet to your own address** whose memo is `MOR1|<sha256 of the
file>` (or of a salt and the file). The value comes back to you; only the network fee is spent. Nobody else
can make a seal in your name: a memo counts only from a transaction your wallet spent in, and only your
spending key can make one ([PROTOCOL.md](../PROTOCOL.md), [SECURITY.md](../SECURITY.md) row 08).

## What you need

* Python 3.10+ and this repository (`git clone https://github.com/waynescript1-ctrl/mor.git && cd mor`; no `pip install` needed).
* A Zcash wallet with a few thousandths of ZEC (testnet TAZ to try it) that can **pay a ZIP 321 link** (a
  `zcash:` URI or its QR code) **to one of its own unified addresses**, with a memo.
* For others to check your seals: the wallet's **unified full viewing key** (UFVK, `uview1…` or
  `uviewtest1…`) and its **birthday height**. If your wallet cannot show its UFVK, use path B below.

## Path A: any wallet, with a payment link (2 minutes)

1. Copy a **unified address of your own wallet** (receive screen; `u1…` on mainnet, `utest1…` on testnet).
2. Make the link. `--salt` is recommended: without it, anyone holding your viewing key could confirm a guess
   of a predictable file.

   ```
   python -m mor link thesis.pdf --to <your own unified address> --salt
   ```

   It prints the commitment, the memo and a `zcash:<address>?amount=0.0001&memo=<base64url>` link, and writes
   `thesis.pdf.mor.json`: your receipt. **The receipt holds the salt: keep it; without it nobody, you
   included, can show this file was sealed.** The link is a standard ZIP 321 request and passes the parser
   of zip321-kit, our sister project (`tests/test_seal_yourself.py`).
3. Open the link (or paste it, or scan it as a QR code) **in the same wallet that owns the address** and send.
   Paid from any other wallet, the same link is a stranger's memo and never counts as your seal
   (`tests/test_link.py::test_link_paid_by_a_stranger_is_not_a_seal`). Note the transaction id your wallet
   shows.
4. When it is mined (about a minute or two on testnet), check that the transaction is on the chain:

   ```
   python -m mor check-explorer <txid>
   ```

   On testnet this asks a public explorer (CipherScan) and prints the block it is in. This proves the
   transaction exists and is mined at that block. It cannot show the memo, which is encrypted; that is
   what the viewing key is for (step 5). The explorer sees your IP address and the transaction id.

That is the seal. Nothing else was published: on the chain it is an ordinary shielded transaction.

## Path B: your own zecd sealer wallet (Linux or WSL2)

If your wallet cannot pay its own address or cannot show its UFVK, make a wallet only for seals. The helper
installs zecd (it checks its sha256), keeps the seed inside Linux/WSL (never printed) and writes the UFVK and
birthday you will hand to verifiers:

```
export ZECD_RPC_PASSWORD=<a password you choose for your local wallet>
python tools/zecd_wallet.py install
python tools/zecd_wallet.py --name myseal --port 18292 create --ufvk-out my.ufvk.txt --birthday-out my.birthday.txt
python tools/zecd_wallet.py --name myseal --port 18292 up
```

Fund the wallet's address with a little TAZ (a testnet faucet), then seal directly:

```
python -m mor seal thesis.pdf --salt --chain zecd --rpc http://127.0.0.1:18292/
```

## 5. Verify, with your viewing key only

A verifier, you included, needs the file, your UFVK, your wallet's birthday height and, for a salted seal,
the salt (or your receipt). Save the UFVK as one line in `my.ufvk.txt`. Use the birthday your wallet shows
(restore or backup info), or any height before the block where your wallet first received the funds it spent
in the seal: a later birthday hides your spend and the answer is `NOT FOUND` (it fails closed, never a false
yes).

```
export ZECD_RPC_PASSWORD=<a password you choose for your local wallet>
python tools/zecd_wallet.py install
python tools/zecd_wallet.py --name mywatch --port 18342 init --ufvk-file my.ufvk.txt --birthday <birthday height>
python tools/zecd_wallet.py --name mywatch --port 18342 up
python -m mor verify thesis.pdf --ufvk-file my.ufvk.txt --receipt thesis.pdf.mor.json --chain zecd --rpc http://127.0.0.1:18342/
python -m mor who thesis.pdf --ufvk-file my.ufvk.txt --receipt thesis.pdf.mor.json --txid <txid> --chain zecd --rpc http://127.0.0.1:18342/
```

`verify` prints `SEALED … existed no later than block H`; `who` confirms the seal is a transaction the
wallet behind `my.ufvk.txt` spent in, and that it is the `<txid>` you noted. The watch-only wallet holds no
seed and cannot spend.

To let someone check in a browser instead, export your seal list and give them the page with it:

```
python -m mor export --ufvk-file my.ufvk.txt -o seals.json --chain zecd --rpc http://127.0.0.1:18342/
```

They open [mor-seal.pages.dev](https://mor-seal.pages.dev/) (or `web/index.html`), load `seals.json`, drop the
file, paste the salt, and may press **Check on the chain** to confirm the transaction and block with a public
explorer. The page trusts `seals.json` for the memo; for a check that trusts nobody, they run step 5
themselves.

## What your seal proves, and what it does not

* **Proves:** these exact bytes existed no later than block H, unchanged since, and the seal was made by
  whoever holds the spending key behind your viewing key.
* **Does not prove:** that the content is true, who wrote it, who owns it, or that the key is yours (that
  rests on where people got the key from, for example your own website).
* **Privacy:** your viewing key shows your wallet's **whole** history (amounts and memos) to whoever holds it
  and cannot be revoked. Give it only to verifiers, or seal from a wallet (or account) used for nothing else.

## Try the whole flow offline first

Every command above has a mock-chain twin that needs no wallet and no network: add
`--chain mock --mock-dir .mor-mock` (the mock wallet's viewing key is `.mor-mock/sealer.ufvk.txt`).
`tests/test_seal_yourself.py` runs this flow (link, pay it from the owner's wallet, verify, who, export, a
stranger's payment rejected) and checks that every `python -m mor` command on this page still parses.
What was **not** done: we have not paid a `mor link` from a mobile wallet; our live seals came from zecd.
