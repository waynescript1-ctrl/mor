"""python -m mor demo: every feature end to end on the offline mock chain, in one command."""

from __future__ import annotations

import json
import shutil
from pathlib import Path


def _step(title: str) -> None:
    print(f"\n=== {title}")


def run_demo(out: Path) -> int:
    from .cli import main

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    chain = ["--chain", "mock", "--mock-dir", str(out / "chain")]
    key = str(out / "chain" / "sealer.ufvk.txt")
    failures = []

    def run(expect: int, *args: str) -> None:
        print(f"$ python -m mor {' '.join(args[:1] + args[1:])}")
        rc = main([*args, *chain] if args[0] != "demo" else list(args))
        if rc != expect:
            failures.append(f"{args[0]} exited {rc}, expected {expect}")

    thesis = out / "thesis_draft_v1.txt"
    thesis.write_text("Chapter 1. Groundwater salinity in the Aral basin, 2019-2026.\n", encoding="utf-8")

    _step("1. A student seals a thesis draft (only its sha256 goes on chain)")
    run(0, "seal", str(thesis))

    _step("2. Anyone with the student's viewing key verifies the untouched file")
    run(0, "verify", str(thesis), "--ufvk-file", key)

    _step("3. One changed character: verification fails")
    thesis.write_text("Chapter 1. Groundwater salinity in the Aral basin, 2019-2025.\n", encoding="utf-8")
    run(1, "verify", str(thesis), "--ufvk-file", key)

    _step("4. A guessable contract is sealed WITH a salt")
    contract = out / "contract_rent.txt"
    contract.write_text("Rent: 180000 KZT per month. Tenant: A. Seitkali.\n", encoding="utf-8")
    run(0, "seal", str(contract), "--salt")
    receipt = json.loads((out / "contract_rent.txt.mor.json").read_text(encoding="utf-8"))
    print("--- without the salt the hash on chain matches nothing:")
    run(1, "verify", str(contract), "--ufvk-file", key)
    print("--- the owner reveals the salt to the verifier:")
    run(0, "verify", str(contract), "--ufvk-file", key, "--salt", receipt["salt"])

    _step("5. A lab seals 6 notebook pages with ONE memo (Merkle batch)")
    lab = out / "lab_notebook"
    lab.mkdir()
    for i in range(1, 7):
        (lab / f"page_{i:02d}.txt").write_text(f"Day {i}: sample {i * 7} pH {6 + i / 10:.1f}\n", encoding="utf-8")
    run(0, "batch", str(lab), "--salt")
    print("--- proof for one page, checked against the chain:")
    run(0, "prove", str(lab / "page_04.txt"), "--batch", str(out / "lab_notebook.mor-batch.json"),
        "--ufvk-file", key)
    print("--- the verifier needs only the page, its proof and the viewing key:")
    run(0, "verify", str(lab / "page_04.txt"), "--ufvk-file", key, "--proof", str(lab / "page_04.txt.mor-proof.json"))

    _step("6. A charity replaces a wrong receipt: SUPERSEDE old -> new")
    r1 = out / "receipt_0001.txt"
    r1.write_text("Donation receipt 0001: 50000 KZT, school supplies\n", encoding="utf-8")
    run(0, "seal", str(r1))
    old = json.loads((out / "receipt_0001.txt.mor.json").read_text(encoding="utf-8"))["commitment"]
    r1.write_text("Donation receipt 0001: 55000 KZT, school supplies (corrected)\n", encoding="utf-8")
    from .hashing import commit_file
    run(0, "supersede", old, commit_file(r1))
    run(0, "verify", str(r1), "--ufvk-file", key)

    _step("7. Export the seal list for the offline web checker (web/index.html)")
    run(0, "export", "--ufvk-file", key, "-o", str(out / "seals.json"))

    print("\n" + ("DEMO OK: every step behaved as expected" if not failures else "DEMO FAILED: " + "; ".join(failures)))
    print(f"Files are in {out}. Open web/index.html, load {out / 'seals.json'} and drop any file from {out}.")
    return 0 if not failures else 1
