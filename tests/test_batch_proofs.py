"""Batch proofs handed out one per document: each verifies alone and says nothing about the others."""

import json
from pathlib import Path

import pytest

from mor import hashing
from mor.cli import main

DOCS = {
    "report.md": b"# Quarterly report\nRaised 0.0502 ZEC, spent 0.0302 ZEC.\n",
    "report.csv": b"section,amount_zat\nincoming,5000000\n",
    "paid/reports.txt": b"nonce: AAAA\nstatus: delivered\n",
    "paid/books.txt": b"revenue: 0.002 ZEC\n",
    "source.json": b'{"rows": []}\n',
}


@pytest.fixture
def batch(tmp_path):
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    d = tmp_path / "fund-q4"
    for name, data in DOCS.items():
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_bytes(data)
    assert main(["batch", str(d), "--salt", "--proofs", str(tmp_path / "proofs"), *chain]) == 0
    manifest = tmp_path / "fund-q4.mor-batch.json"
    key = str(tmp_path / "chain" / "sealer.ufvk.txt")
    return tmp_path, chain, d, manifest, key


def _proof(tmp, name, sub="proofs"):
    return tmp / sub / (name.replace("/", "__") + ".mor-proof.json")


def test_one_proof_per_file_each_verifies_alone(batch):
    tmp, chain, d, manifest, key = batch
    assert sorted(p.name for p in (tmp / "proofs").iterdir()) == sorted(
        n.replace("/", "__") + ".mor-proof.json" for n in DOCS)
    for name in DOCS:
        proof = str(_proof(tmp, name))
        assert main(["verify", str(d / name), "--proof", proof]) == 0  # offline, no key
        assert main(["verify", str(d / name), "--proof", proof, "--ufvk-file", key, *chain]) == 0


def test_proofs_command_records_where_the_root_was_sealed(batch, capsys):
    tmp, chain, d, manifest, key = batch
    assert main(["proofs", str(manifest), "--ufvk-file", key, "--out", str(tmp / "sealed"), *chain]) == 0
    p = json.loads(_proof(tmp, "report.md", "sealed").read_text())
    assert p["sealed"]["height"] is not None and p["sealed"]["txid"] == json.loads(manifest.read_text())["txid"]
    capsys.readouterr()
    assert main(["verify", str(d / "report.md"), "--proof", str(_proof(tmp, "report.md", "sealed"))]) == 0
    assert f"block {p['sealed']['height']}" in capsys.readouterr().out


def test_tamper_one_byte_fails(batch):
    tmp, chain, d, manifest, key = batch
    proof = str(_proof(tmp, "report.md"))
    data = bytearray(DOCS["report.md"])
    data[10] ^= 0x01
    (d / "report.md").write_bytes(bytes(data))
    assert main(["verify", str(d / "report.md"), "--proof", proof]) == 1
    assert main(["verify", str(d / "report.md"), "--proof", proof, "--ufvk-file", key, *chain]) == 1


def test_tampered_proof_fails(batch):
    tmp, chain, d, manifest, key = batch
    good = json.loads(_proof(tmp, "report.csv").read_text())
    for field, value in [("index", (good["index"] + 1) % len(DOCS)), ("size", len(DOCS) + 1),
                         ("path", [good["path"][0][:-1] + ("0" if good["path"][0][-1] != "0" else "1")]
                          + good["path"][1:]),
                         ("root", "00" * 32), ("salt", "00" * 32)]:
        bad = tmp / f"bad-{field}.json"
        bad.write_text(json.dumps({**good, field: value}))
        assert main(["verify", str(d / "report.csv"), "--proof", str(bad)]) == 1, field
    # a proof for one document does not vouch for another
    assert main(["verify", str(d / "report.md"), "--proof", str(_proof(tmp, "report.csv"))]) == 1


def test_a_proof_reveals_nothing_about_the_other_files(batch):
    tmp, chain, d, manifest, key = batch
    m = json.loads(manifest.read_text())
    for entry in m["files"]:
        text = _proof(tmp, entry["name"]).read_text()
        proof = json.loads(text)
        assert proof["file"] == entry["name"] and proof["salt"] == entry["salt"]
        assert set(proof) <= {"format", "file", "commitment", "salt", "index", "size", "path", "root", "memo", "txid",
                              "sealed"}
        for other in m["files"]:
            if other is entry:
                continue
            assert other["name"] not in text  # not the name
            assert other["salt"] not in text  # not the salt
            assert other["commitment"] not in text  # not the salted commitment
            assert hashing.commit_bytes(DOCS[other["name"]]) not in text  # not the plain hash of the content
        # and every element of the path is a Merkle node hash, not some file's data
        assert all(len(h) == 64 for h in proof["path"])


EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "ashyq-qor-q4"


def test_ashyq_qor_example_sealed_on_testnet(tmp_path):
    """examples/ashyq-qor-q4: five public fund documents, one testnet seal, one proof each."""
    seals = json.loads((EXAMPLE / "seals.testnet.json").read_text())
    batch_seal = next(s for s in seals["seals"] if s["kind"] == "batch")
    docs = sorted((EXAMPLE / "documents").iterdir())
    assert len(docs) == batch_seal["leaves"] == 5
    for doc in docs:
        proof_path = EXAMPLE / "proofs" / (doc.name + ".mor-proof.json")
        proof = json.loads(proof_path.read_text())
        assert proof["root"] == batch_seal["digest"] and proof["sealed"]["height"] == batch_seal["height"]
        assert proof["sealed"]["txid"] == batch_seal["txid"]
        assert main(["verify", str(doc), "--proof", str(proof_path)]) == 0
        changed = tmp_path / doc.name
        changed.write_bytes(doc.read_bytes() + b" ")
        assert main(["verify", str(changed), "--proof", str(proof_path)]) == 1


def test_web_checker_accepts_file_and_proof_without_a_seal_list(batch, tmp_path):
    import shutil
    if not shutil.which("node"):
        pytest.skip("node not installed")
    from test_web import run_node
    tmp, chain, d, manifest, key = batch
    assert main(["proofs", str(manifest), "--ufvk-file", key, "--out", str(tmp / "sealed"), *chain]) == 0
    tampered = tmp / "tampered.md"
    tampered.write_bytes(DOCS["report.md"].replace(b"0.0502", b"0.0503"))
    job = {"commits": [], "paths": [], "memos": [], "checks": [], "proofOnly": [
        {"file": str(d / "report.md"), "proof": str(_proof(tmp, "report.md", "sealed"))},
        {"file": str(tampered), "proof": str(_proof(tmp, "report.md", "sealed"))},
        {"file": str(d / "report.csv"), "proof": str(_proof(tmp, "report.md", "sealed"))},
    ]}
    out = run_node(job, tmp_path)
    height = json.loads(_proof(tmp, "report.md", "sealed").read_text())["sealed"]["height"]
    assert out["proofOnly"] == [{"inBatch": True, "height": height}, {"inBatch": False, "height": None},
                                {"inBatch": False, "height": None}]
