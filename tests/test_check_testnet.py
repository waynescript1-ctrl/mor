"""`mor check-testnet`: the offline part runs on the repository's sealed examples; the online part refuses other wallets."""

import json
import shutil

import pytest

from mor.cli import main
from mor.testnet import check_documents, _seal_memos, ROOT

EX = ROOT / "examples" / "ashyq-qor-q4"


def test_offline_all_documents_ok_and_control_rejected(capsys):
    assert main(["check-testnet", "--offline"]) == 0
    out = capsys.readouterr().out
    assert out.count("  OK  ") == 6 and "FAIL" not in out.replace("OFFLINE FAIL", "X") and "OFFLINE OK" in out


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
