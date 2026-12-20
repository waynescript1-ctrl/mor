"""python -m mor resources: every resource has a test, and the command fails when evidence is missing."""

import re
from pathlib import Path

from mor import resources
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
DOC = (ROOT / "docs" / "RESOURCES.md").read_text(encoding="utf-8")
PAGE = (ROOT / "docs" / "category-iii.txt").read_text(encoding="utf-8")


def test_mapping_holds_and_command_passes(capsys):
    assert resources.problems() == []
    assert main(["resources"]) == 0
    out = capsys.readouterr().out
    assert "PASS: 9 resources (3 USED, 4 PARTIAL, 1 COMPARED, 1 NOT DONE)" in out


def test_command_fails_without_a_test_or_with_a_missing_one(capsys):
    entry = dict(resources.RESOURCES[1])
    assert resources.problems([{**entry, "tests": []}]) == ["zip311: no test"]
    bad = resources.problems([{**entry, "tests": ["tests/test_disclosure.py::test_not_there"]}])
    assert bad == ["zip311: missing test tests/test_disclosure.py::test_not_there"]
    assert resources.problems([{**entry, "runs": ["docs/runs/none.txt"]}])[0] == "zip311: missing run docs/runs/none.txt"
    assert "txid 000000000000 is named in none" in resources.problems([{**entry, "txids": ["0" * 64]}])[0]
    assert resources.problems([{**entry, "status": "DONE"}])[0].startswith("zip311: status 'DONE'")


def test_every_resource_of_the_page_is_mapped_and_documented():
    names = [r["name"] for r in resources.RESOURCES]
    assert len(names) == 9
    for n in names:
        assert n in PAGE, n
        assert n in DOC, n
    for r in resources.RESOURCES:
        if r["status"] == "PARTIAL":
            assert f"## {r['name']} — PARTIAL" in DOC
            section = DOC.split(f"## {r['name']} — PARTIAL", 1)[1].split("\n## ", 1)[0]
            for part in ("**What it offers.**", "**What Mör does.**", "**What it does not do.**"):
                assert part in section, (r["name"], part)


def test_partial_commands_in_the_doc_run(capsys, monkeypatch):
    monkeypatch.chdir(ROOT)
    assert main(["disclosure-check", "examples/proof-of-funds/zip311-disclosure.json", "--recovered",
                 "examples/proof-of-funds/zreceipt.verified.json", "--challenge", "nonce-48d5f049c99f719c"]) == 0
    assert main(["verify", "proof/sealed-on-testnet.txt", "--zreceipt", "docs/receipts/dacf40f5.verified.json"]) == 0
    assert re.search(r"OUTPUTS DISCLOSED", capsys.readouterr().out)
