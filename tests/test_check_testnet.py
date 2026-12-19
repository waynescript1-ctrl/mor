"""`mor check-testnet`: the offline part runs on the repository's sealed examples; the online part refuses other wallets."""

import json
import shutil

import pytest

from mor.cli import main
from mor.testnet import check_documents, _seal_memos, ROOT

EX = ROOT / "examples" / "ashyq-qor-q4"


from mor.testnet import example_dirs
from mor.verify import key_fingerprint, read_viewing_key

# every live seal of the published sealer wallet: txid prefix -> (block, kind, leaves, example folder or None)
LIVE_SEALS = {
    "dacf40f5": (4762100, "file", None, None),                     # proof/sealed-on-testnet.txt
    "975cd7e7": (4762217, "batch", 5, "ashyq-qor-q4"),
    "85baacf9": (4762782, "batch", 7, "ashyq-qor-2026-q4"),
    "664ba365": (4763093, "batch", 4, "ashyq-qor-path-live"),
    "f3fc8270": (4763167, "batch", 1, "ashyq-qor-run3-dispute"),
    "66a988ce": (4763700, "batch", 5, "certificates"),          # five demo diplomas
    "2d0509e8": (4763705, "salted", None, None),                  # examples/sealed-submission/entry.md
    "dbec1b5f": (4763711, "batch", 9, "statement"),             # the wallet's own statement, one row per leaf
}


def test_offline_all_documents_ok_and_control_rejected(capsys):
    assert main(["check-testnet", "--offline"]) == 0
    out = capsys.readouterr().out
    # 5 + 7 + 4 + 1 + 5 + 9 documents, and one changed-copy control per folder
    assert out.count("  OK  ") == 31 + 6 and out.count("CONTROL changed copy") == 6
    assert "FAIL" not in out.replace("OFFLINE FAIL", "X") and "OFFLINE OK" in out


def test_one_folder_with_dir(capsys):
    assert main(["check-testnet", "--offline", "--dir", "examples/ashyq-qor-q4"]) == 0
    assert capsys.readouterr().out.count("  OK  ") == 6


def test_every_example_is_a_batch_seal_of_the_published_wallet():
    published = key_fingerprint(read_viewing_key(ROOT / "proof" / "sealer.ufvk.txt"))
    folders = {d.name: d for d in example_dirs()}
    assert set(folders) == {v[3] for v in LIVE_SEALS.values() if v[3]}
    latest = max(folders.values(), key=lambda d: json.loads((d / "seals.testnet.json").read_text())["exported_at"])
    for d in folders.values():
        assert json.loads((d / "seals.testnet.json").read_text())["viewing_key_sha256"] == published
    seals = json.loads((latest / "seals.testnet.json").read_text())["seals"]
    assert {s["txid"][:8]: (s["height"], s["kind"], s["leaves"]) for s in seals} == \
        {k: v[:3] for k, v in LIVE_SEALS.items()}
    for prefix, (height, _, leaves, folder) in LIVE_SEALS.items():
        if folder:
            proofs = list((folders[folder] / "proofs").glob("*.mor-proof.json"))
            assert len(proofs) == leaves
            for pf in proofs:
                sealed = json.loads(pf.read_text())["sealed"]
                assert sealed["txid"].startswith(prefix) and sealed["height"] == height


def test_a_changed_path_live_document_fails(tmp_path, capsys):
    ex = tmp_path / "ex"
    shutil.copytree(ROOT / "examples" / "ashyq-qor-path-live", ex)
    p = ex / "documents" / "quarterly-4762253-4763084.csv"
    p.write_bytes(p.read_bytes() + b"x")
    assert main(["check-testnet", "--offline", "--dir", str(ex)]) == 1
    assert "FAIL  quarterly-4762253-4763084.csv" in capsys.readouterr().out


def test_a_document_changed_on_disk_fails(tmp_path, capsys):
    ex = tmp_path / "ex"
    shutil.copytree(EX, ex)
    p = ex / "documents" / "paid-report-live.books.txt"
    p.write_bytes(p.read_bytes().replace(b"revenue: 0.002 ZEC", b"revenue: 0.009 ZEC"))
    assert main(["check-testnet", "--offline", "--dir", str(ex)]) == 1
    assert "FAIL  paid-report-live.books.txt" in capsys.readouterr().out


def test_a_seal_list_without_the_batch_fails(tmp_path):
    ex = tmp_path / "ex"
    shutil.copytree(EX, ex)
    doc = json.loads((ex / "seals.testnet.json").read_text())
    doc["seals"] = [s for s in doc["seals"] if s["kind"] != "batch"]
    (ex / "seals.testnet.json").write_text(json.dumps(doc))
    rows = check_documents(ex, _seal_memos(ex / "seals.testnet.json"), "x")
    assert [r.ok for r in rows if not r.name.startswith("CONTROL")] == [False] * 5


def test_online_refuses_other_wallets_before_touching_anything(capsys):
    assert main(["check-testnet", "--name", "fund2"]) == 2
    out = capsys.readouterr().out
    assert "belongs to another wallet" in out and "OFFLINE OK, ONLINE NOT DONE" in out
