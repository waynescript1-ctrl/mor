"""python -m mor resources: each developer resource of the Records & Verification page, what it offers, what Mör
does with it (a command and the test that shows it), and what Mör does not do.

The command fails if any evidence is missing: an entry without a test, a test id whose file or function does
not exist, a run file that is not committed, or a txid that none of the entry's run files names. The longer
text, resource by resource, is docs/RESOURCES.md (tests/test_resources.py keeps the two in step).

  python -m mor resources            check the mapping (offline, a second)
  python -m mor resources --run      also run every mapped test with pytest
  python -m mor resources --json     the mapping as JSON
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from .explorer import default_seal_files, seals_to_check

ROOT = Path(__file__).resolve().parent.parent
STATUSES = ("USED", "PARTIAL", "COMPARED", "NOT DONE")

SEAL12 = "be4a972dbb3514dfa45a6c46364ff69c80d3b09e3551bff5ac66173284858e47"
PAYMENT = "9f76e7ed02d46e7eb6901926d2b4aaf52960d4c2c45a2acec072cfa5bce23817"
SEAL1 = "dacf40f5"
GRANT_TXIDS = ["e587969ee0537ffc4925dfe61823675632afaf5eb1e6a81d7bff287664c337d6",
               "cf6e4d3af01789d2ba90ec31aad6b9f35a882c03e11e0f7808933c0b163a1741",
               "8d4465169109be9df3c81a0ea77069def601e8ae2bd37f0e421ecdefc769e4d3"]
# The live seals `check-explorer` looks up: every mined seal of the published seal lists, each once.
LIVE_SEALS = len(seals_to_check(default_seal_files(ROOT)))

RESOURCES: list[dict[str, Any]] = [
    {"id": "zreceipt", "name": "zreceipt", "status": "USED",
     "url": "https://forum.zcashcommunity.com/t/grant-application-zreceipt-payment-disclosures-for-shielded-zcash-zip-311/58332",
     "offers": "a receipt that opens one output of a shielded transaction (value, recipient, memo), checked "
               "against the raw transaction; no spend-authority proof yet",
     "does": "receipts for 5 seals and 1 payment, built with the NU8 patch; a seal is verified from a receipt "
             "without the viewing key, and a proof of funds is shown to one verifier with it",
     "command": "python -m mor verify proof/sealed-on-testnet.txt --zreceipt docs/receipts/dacf40f5.verified.json",
     "not": "who sent the transaction (no spend authority); zreceipt's own test suite was not rerun after the patch",
     "tests": ["tests/test_records.py::test_zreceipt_disclosure_of_the_first_live_seal",
               "tests/test_records.py::test_every_zreceipt_shows_the_memo_the_seal_list_holds",
               "tests/test_funds.py::test_live_claim_checks_with_its_zreceipt"],
     "runs": ["docs/runs/grants-and-funds-2026-12-20.txt", "docs/receipts/9f76e7ed.verified.json"],
     "txids": [SEAL12, PAYMENT]},
    {"id": "zip311", "name": "ZIP-311", "status": "PARTIAL", "url": "https://zips.z.cash/zip-0311",
     "offers": "payment disclosures: txid, msg (a verifier's challenge), spends with a spend proof and a "
               "spendAuthSig over a BLAKE2b-256 'ZIP311Signed' digest, outputs with their ock; Sapling only, "
               "encodings still TODO",
     "does": "mor disclose builds the output part from zreceipts (pool, index, ock) with msg and computes the "
             "ZIP 311 digest; mor disclosure-check runs ZIP 311 step 1 (txid, unique indices), the challenge "
             "in msg and step 5 as zreceipt verify recovered it, and can tie a disclosed memo to a sealed file",
     "command": "python -m mor disclosure-check examples/proof-of-funds/zip311-disclosure.json --recovered "
                "examples/proof-of-funds/zreceipt.verified.json --challenge nonce-48d5f049c99f719c",
     "not": "spends: no spend proof, no spendAuthSig, so no disclosure here is complete under step 1, msg is "
            "unsigned and who sent is not shown; the encoding is Mör's own JSON (ZIP 311 defines none); outputs "
            "are decrypted by zreceipt, not by Mör",
     "tests": ["tests/test_disclosure.py::test_digest_uses_the_zip311_personalisation_and_covers_msg",
               "tests/test_disclosure.py::test_seal_12_outputs_disclosed_challenge_and_claim_seal_match",
               "tests/test_disclosure.py::test_wrong_challenge_missing_recovery_other_tx_and_duplicate_fail"],
     "runs": ["examples/proof-of-funds/zip311-disclosure.json", "docs/runs/grants-and-funds-2026-12-20.txt"],
     "txids": [SEAL12]},
    {"id": "selected-payment-sdk", "name": "Selected-Payment Receipts SDK", "status": "PARTIAL",
     "url": "https://forum.zcashcommunity.com/t/grant-application-zcash-selected-payment-receipts-sdk/57729",
     "offers": "a receipt format, a wallet export with a disclosure preview (output-selective), and a "
               "standalone verifier that reports output evidence, invoice matching and confirmation separately",
     "does": "mor disclose prints the preview (what the verifier learns and what not) before writing; the three "
             "reports are separate commands: output evidence (disclosure-check, verify --zreceipt), invoice "
             "matching (grant-check, a ZEC payment matched with its zreceipt), confirmation (check-explorer)",
     "command": "python -m mor disclose docs/receipts/9f76e7ed.zrcpt.txt --msg audit-2026",
     "not": "no wallet export (receipts come from zreceipt); not field-selective either; the SDK was not "
            "built, so there is nothing of it to run or compare against",
     "tests": ["tests/test_disclosure.py::test_preview_says_what_is_and_is_not_disclosed",
               "tests/test_grants.py::test_a_zec_payment_is_matched_with_its_zreceipt",
               "tests/test_explorer.py::test_cli_check_explorer_with_stubbed_network"],
     "runs": ["docs/runs/grants-and-funds-2026-12-20.txt", "docs/receipts/9f76e7ed.verified.json"],
     "txids": GRANT_TXIDS + [PAYMENT]},
    {"id": "tachyon", "name": "Tachyon Payment Receipts", "status": "PARTIAL",
     "url": "https://forum.zcashcommunity.com/t/receipts-for-tachyon-payments/59555",
     "offers": "receipts for a protocol without viewing keys: the note commitment and its opening, so a "
               "verifier recomputes cm and finds it in the bundle; v0 does not prove control of the key",
     "does": "the parts of Mör that do not need a viewing key already work from a per-output receipt: a seal "
             "verified from a receipt, a ZIP 311-style output disclosure, a proof of funds with a zreceipt",
     "command": "python -m mor verify proof/sealed-on-testnet.txt --zreceipt docs/receipts/dacf40f5.verified.json",
     "not": "no Tachyon network or note format exists to test, so cm is not recomputed; mor who, export and "
            "--ufvk-file rely on viewing keys and would have to move to receipts",
     "tests": ["tests/test_records.py::test_zreceipt_disclosure_of_the_first_live_seal",
               "tests/test_disclosure.py::test_seal_12_outputs_disclosed_challenge_and_claim_seal_match"],
     "runs": ["docs/receipts/dacf40f5.verified.json"], "txids": []},
    {"id": "zots", "name": "zOpenTimestamps", "status": "COMPARED",
     "url": "https://github.com/AbdelStark/zopentimestamps",
     "offers": "testnet file timestamping that anchors hashes in Zcash, with a compact proof and Nostr sharing",
     "does": "run on the file of seal 1: on the NU8 testnet zOTS could neither stamp nor verify; Mör verified "
             "the same file three ways",
     "command": "python -m mor check-testnet --offline",
     "not": "BLAKE3, an embeddable compact proof, Nostr, a desktop app",
     "tests": ["tests/test_readme.py::test_zopentimestamps_run_is_recorded_and_cited",
               "tests/test_check_testnet.py::test_offline_all_documents_ok_and_control_rejected"],
     "runs": ["docs/runs/zots-2026-12-20.txt"], "txids": []},
    {"id": "zproof", "name": "ZProof", "status": "PARTIAL",
     "url": "https://forum.zcashcommunity.com/t/zproof-zcash-native-r-d-project/53871",
     "offers": "a Rust library and CLI proving that data existed at or before a Zcash time reference, hashed "
               "locally, raw data not published, with a proof spec and test vectors",
     "does": "the same, built in Python and JavaScript: local hashing, only a salted hash in an encrypted memo, "
             "PROTOCOL.md with test vectors both implementations reproduce, a real testnet batch reproduced",
     "command": "python -m mor demo",
     "not": "no Rust library; no zero-knowledge proof about the data's content (only that these exact bytes "
            "existed by a block); the block time is miner-set, the height is exact",
     "tests": ["tests/test_vectors.py::test_document_hashes_plain_and_salted",
               "tests/test_vectors.py::test_real_testnet_batch_is_reproduced",
               "tests/test_vectors.py::test_browser_code_reproduces_the_vectors"],
     "runs": ["docs/runs/independent-verify-2026-12-19.txt"], "txids": []},
    {"id": "librustzcash", "name": "librustzcash", "status": "USED", "url": "https://github.com/zcash/librustzcash",
     "offers": "maintained Rust crates for Zcash transactions, keys and wallets",
     "does": "through zecd (built on it) over JSON-RPC; its crates were used directly to bring zreceipt to NU8",
     "command": "python -m mor verify FILE --ufvk-file proof/sealer.ufvk.txt --chain zecd",
     "not": "Mör does not link the crates itself; it is standard-library Python",
     "tests": ["tests/test_chain.py::test_zecd_seal_is_a_self_send_with_hex_memo",
               "tests/test_records.py::test_every_zreceipt_shows_the_memo_the_seal_list_holds"],
     "runs": ["docs/zreceipt-nu8.patch", "docs/runs/independent-verify-2026-12-19.txt"], "txids": []},
    {"id": "wallet-sdks", "name": "Zcash Wallet SDKs", "status": "NOT DONE",
     "url": "https://github.com/zcash/zcash-android-wallet-sdk",
     "offers": "wallet functionality and shielded payments on mobile (Swift, Kotlin)",
     "does": "no mobile app; mor link makes a ZIP 321 link that a mobile wallet can pay to itself to seal",
     "command": "python -m mor link LICENSE --to <your unified address> --salt",
     "not": "nothing built on the SDKs; the link was not tried from a phone",
     "tests": ["tests/test_link.py::test_link_carries_the_seal_memo",
               "tests/test_link.py::test_link_paid_by_a_stranger_is_not_a_seal"],
     "runs": [], "txids": []},
    {"id": "testnet", "name": "Zcash Testnet", "status": "USED", "url": "https://testnet.cipherscan.app/",
     "offers": "a public chain to test wallets and transactions without real ZEC",
     "does": f"{LIVE_SEALS} live seals of one published wallet, each looked up on a public explorer; seals 9 to 12 "
             "are the grant spends and the proof of funds",
     "command": "python -m mor check-explorer",
     "not": "testnet coins have no value; no mainnet seal was made",
     "tests": ["tests/test_explorer.py::test_python_explorer_check",
               "tests/test_grants.py::test_live_example_matches_its_published_seals",
               "tests/test_funds.py::test_live_claim_checks_with_its_zreceipt"],
     "runs": ["docs/runs/explorer-check-eight-seals.txt", "docs/runs/grants-and-funds-2026-12-20.txt",
              "docs/runs/pathseal-2026-12-20.txt"],
     "txids": GRANT_TXIDS + [SEAL12]},
]

_NODE = re.compile(r"^(tests/[\w/]+\.py)::(test_\w+)$")


def problems(resources: list[dict[str, Any]] | None = None, root: Path = ROOT) -> list[str]:
    """Every piece of evidence that does not exist; [] when the mapping holds."""
    resources = RESOURCES if resources is None else resources
    out = []
    for r in resources:
        rid = r.get("id", "?")
        for k in ("name", "url", "offers", "does", "command", "not"):
            if not str(r.get(k) or "").strip():
                out.append(f"{rid}: no {k}")
        if r.get("status") not in STATUSES:
            out.append(f"{rid}: status {r.get('status')!r} is not one of {', '.join(STATUSES)}")
        if not r.get("tests"):
            out.append(f"{rid}: no test")
        for node in r.get("tests", []):
            m = _NODE.match(node)
            if not m:
                out.append(f"{rid}: not a test id: {node}")
                continue
            f = root / m.group(1)
            if not f.is_file():
                out.append(f"{rid}: missing file {m.group(1)}")
            elif not re.search(rf"^def {m.group(2)}\(", f.read_text(encoding="utf-8"), re.M):
                out.append(f"{rid}: missing test {node}")
        texts = []
        for run in r.get("runs", []):
            p = root / run
            if not p.is_file():
                out.append(f"{rid}: missing run {run}")
            else:
                texts.append(p.read_text(encoding="utf-8", errors="replace"))
        for t in r.get("txids", []):
            if not any(t in x for x in texts):
                out.append(f"{rid}: txid {t[:12]} is named in none of its run files")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m mor resources", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run", action="store_true", help="also run every mapped test")
    p.add_argument("--json", action="store_true")
    a = p.parse_args(argv)
    if a.json:
        print(json.dumps(RESOURCES, ensure_ascii=False, indent=1))
    else:
        for r in RESOURCES:
            print(f"[{r['status']}] {r['name']}  {r['url']}\n  offers:  {r['offers']}\n  Mör:     {r['does']}"
                  f"\n  run:     {r['command']}\n  not:     {r['not']}")
            print("  evidence: " + ", ".join([t.split("::")[1] for t in r["tests"]] + r["runs"]
                                            + [f"tx {t[:12]}" for t in r["txids"]]))
    bad = problems()
    tests = sorted({t for r in RESOURCES for t in r["tests"]})
    if bad:
        print("\nFAIL:\n  " + "\n  ".join(bad))
        return 1
    counts = {s: sum(r["status"] == s for r in RESOURCES) for s in STATUSES}
    print(f"\nPASS: {len(RESOURCES)} resources ({', '.join(f'{n} {s}' for s, n in counts.items())}), "
          f"{len(tests)} tests, {len({x for r in RESOURCES for x in r['runs']})} run files, "
          f"{len({x for r in RESOURCES for x in r['txids']})} txids named in them")
    if a.run:
        sys.stdout.flush()
        return subprocess.call([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests], cwd=ROOT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
