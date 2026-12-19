"""Finality and reorgs (mor/finality.py): SEALED only after N confirmations, REORGED when the recorded block
was replaced. Offline: the mock chain's ``mine``/``reorg``, a stubbed zecd RPC and the recorded explorer
answers in tests/fixtures. No network.
"""

import copy
import json
from pathlib import Path

import pytest

from mor import explorer, finality
from mor.chain import MockChain, ZecdChain, outgoing_from_entries
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
FIX = json.loads((ROOT / "tests" / "fixtures" / "explorer-975cd7e7.json").read_text(encoding="utf-8"))["urls"]
TX = "975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080"
BASE = explorer.EXPLORER_API["test"]
TX_URL = f"{BASE}/api/tx/{TX}"
HASH = FIX[TX_URL][1]["blockHash"]


@pytest.fixture
def batch(tmp_path):
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    d = tmp_path / "pages"
    d.mkdir()
    for i in range(3):
        (d / f"p{i}.txt").write_text(f"page {i}")
    assert main(["batch", str(d), *chain]) == 0
    return tmp_path, chain, d, str(tmp_path / "chain" / "sealer.ufvk.txt")


def test_assess_rules():
    a = finality.assess
    assert a(None, 0, 10).state == "pending"
    assert a(100, 3, 10).state == "pending" and "3 of 10" in a(100, 3, 10).detail
    assert a(100, 10, 10).state == "final"
    rec = {"height": 100, "block_hash": "aa" * 32}
    assert a(100, 50, 10, rec, lambda h: "aa" * 32).state == "final"
    assert a(100, 50, 10, rec, lambda h: "bb" * 32).state == "reorged"
    assert a(None, 0, 10, rec, lambda h: "aa" * 32).state == "reorged"       # dropped out of the block
    assert a(104, 40, 10, rec, lambda h: "aa" * 32).state == "reorged"       # re-mined elsewhere
    assert finality.default_min_conf("zecd") == 10 and finality.default_min_conf("mock") == 1


def test_verify_pending_until_enough_confirmations(batch, capsys):
    tmp, chain, d, key = batch
    proofs = tmp / "proofs"
    assert main(["proofs", str(tmp / "pages.mor-batch.json"), "--ufvk-file", key, "--out", str(proofs), *chain]) == 0
    proof = str(proofs / "p1.txt.mor-proof.json")
    capsys.readouterr()
    args = ["verify", str(d / "p1.txt"), "--ufvk-file", key, "--proof", proof, *chain]
    assert main([*args, "--min-conf", "10"]) == 1
    out = capsys.readouterr().out
    assert out.startswith("PENDING") and "1 of 10 confirmations" in out and "SEALED" not in out.splitlines()[0]
    MockChain(tmp / "chain").mine(9)
    assert main([*args, "--min-conf", "10"]) == 0
    assert capsys.readouterr().out.startswith("SEALED")
    assert main(args) == 0                                     # mock default: 1 confirmation


def test_proof_records_block_hash_and_reorg_is_reported(batch, capsys):
    tmp, chain, d, key = batch
    proofs = tmp / "proofs"
    MockChain(tmp / "chain").mine(20)
    assert main(["proofs", str(tmp / "pages.mor-batch.json"), "--ufvk-file", key, "--out", str(proofs), *chain]) == 0
    pf = proofs / "p0.txt.mor-proof.json"
    sealed = json.loads(pf.read_text())["sealed"]
    mock = MockChain(tmp / "chain")
    assert sealed["block_hash"] == mock.block_hash(sealed["height"])
    args = ["verify", str(d / "p0.txt"), "--ufvk-file", key, "--proof", str(pf), *chain]
    assert main(args) == 0
    capsys.readouterr()

    assert mock.reorg(25) != []                                # the seal's block is replaced
    assert main(args) == 1
    out = capsys.readouterr().out
    assert out.startswith("REORGED") and "reseal" in out and "SEALED" not in out
    assert main([*args, "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["finality"]["state"] == "reorged"


def test_shallow_reorg_above_the_seal_keeps_it_sealed(batch, capsys):
    tmp, chain, d, key = batch
    proofs = tmp / "proofs"
    MockChain(tmp / "chain").mine(20)
    main(["proofs", str(tmp / "pages.mor-batch.json"), "--ufvk-file", key, "--out", str(proofs), *chain])
    MockChain(tmp / "chain").reorg(3)                          # only blocks above the seal change
    assert main(["verify", str(d / "p2.txt"), "--ufvk-file", key, "--proof",
                 str(proofs / "p2.txt.mor-proof.json"), *chain]) == 0


def test_zecd_entries_carry_block_hash_and_rpc_asks_getblockhash():
    e = [{"txid": "t1", "category": "send", "memoStr": "MOR1|" + "ab" * 32, "blockheight": 5, "status": "mined",
          "confirmations": 12, "blocktime": 1797675535, "blockhash": "cd" * 32}]
    assert outgoing_from_entries(e)[0].block_hash == "cd" * 32
    e[0].update(status="waiting", blockheight=None)
    assert outgoing_from_entries(e)[0].block_hash is None

    class Rpc:
        def call(self, method, *params):
            assert method == "getblockhash" and params == (4762217,)
            return HASH
    assert ZecdChain(Rpc()).block_hash(4762217) == HASH


def _fetch(edit=None):
    urls = copy.deepcopy(FIX)
    if edit:
        edit(urls)
    return lambda url: tuple(urls[url]) if url in urls else (404, {})


def test_explorer_final_pending_reorged():
    r = explorer.apply_finality(explorer.check(TX, 4762217, "test", _fetch()), 10, HASH)
    assert (r.ok, r.status, r.steps[-1]["id"], r.steps[-1]["status"]) == (True, "match", "final", "pass")

    def young(u):
        u[TX_URL][1]["confirmations"] = 3
    r = explorer.apply_finality(explorer.check(TX, 4762217, "test", _fetch(young)), 10)
    assert (r.ok, r.status) == (False, "pending")
    assert "3 of 10" in "\n".join(explorer.describe(r))

    r = explorer.apply_finality(explorer.check(TX, 4762217, "test", _fetch()), 10, "00" * 32)
    assert (r.ok, r.status) == (False, "reorged")
    assert "reorg replaced it" in "\n".join(explorer.describe(r))


def test_cli_check_explorer_reorg_and_pending(monkeypatch, capsys):
    monkeypatch.setattr(explorer, "http_fetch", lambda url, timeout=20.0: _fetch()(url))
    assert main(["check-explorer", TX, "--height", "4762217", "--block-hash", HASH]) == 0
    assert main(["check-explorer", TX, "--height", "4762217", "--block-hash", "00" * 32]) == 1
    assert "REORGED - RESEAL" in capsys.readouterr().out
    assert main(["check-explorer", TX, "--height", "4762217", "--min-conf", "5000"]) == 1
    assert "PENDING" in capsys.readouterr().out
