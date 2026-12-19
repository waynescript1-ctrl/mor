import json

import pytest

from mor import hashing
from mor.cli import main, open_chain
from mor.chain import ChainError


@pytest.fixture
def env(tmp_path):
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    doc = tmp_path / "doc.txt"
    doc.write_bytes(b"lab notebook day 1\n")
    return tmp_path, chain, doc, str(tmp_path / "chain" / "sealer.ufvk.txt")


def test_seal_verify_change(env, capsys):
    tmp, chain, doc, key = env
    assert main(["seal", str(doc), *chain]) == 0
    receipt = json.loads((tmp / "doc.txt.mor.json").read_text())
    assert receipt["commitment"] == hashing.commit_file(doc) and receipt["salt"] is None
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 0
    assert "SEALED" in capsys.readouterr().out
    doc.write_bytes(b"lab notebook day 1 \n")
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 1


def test_salted_needs_the_salt(env):
    tmp, chain, doc, key = env
    assert main(["seal", str(doc), "--salt", *chain]) == 0
    receipt = tmp / "doc.txt.mor.json"
    salt = json.loads(receipt.read_text())["salt"]
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 1
    assert main(["verify", str(doc), "--ufvk-file", key, "--salt", "00" * 32, *chain]) == 1
    assert main(["verify", str(doc), "--ufvk-file", key, "--salt", salt, *chain]) == 0
    assert main(["verify", str(doc), "--ufvk-file", key, "--receipt", str(receipt), *chain]) == 0


def test_other_key_sees_nothing(env, tmp_path):
    tmp, chain, doc, key = env
    main(["seal", str(doc), *chain])
    other = tmp_path / "other.ufvk.txt"
    other.write_text("uviewmock1" + "11" * 24)
    assert main(["verify", str(doc), "--ufvk-file", str(other), *chain]) == 1


def test_batch_prove_verify(env):
    tmp, chain, doc, key = env
    d = tmp / "pages"
    (d / "sub").mkdir(parents=True)
    for i in range(5):
        (d / f"p{i}.txt").write_text(f"page {i}")
    (d / "sub" / "x.txt").write_text("nested")
    assert main(["batch", str(d), "--salt", *chain]) == 0
    manifest = json.loads((tmp / "pages.mor-batch.json").read_text())
    assert manifest["size"] == 6 and manifest["memo"].endswith("|B6")
    assert main(["prove", str(d / "sub" / "x.txt"), "--batch", str(tmp / "pages.mor-batch.json"),
                 "--ufvk-file", key, *chain]) == 0
    proof = d / "sub" / "x.txt.mor-proof.json"
    assert main(["verify", str(d / "sub" / "x.txt"), "--ufvk-file", key, "--proof", str(proof), *chain]) == 0
    p = json.loads(proof.read_text())
    assert p["salt"] == next(f["salt"] for f in manifest["files"] if f["name"] == "sub/x.txt")
    (d / "p0.txt").write_text("page 0 edited")
    assert main(["prove", str(d / "p0.txt"), "--batch", str(tmp / "pages.mor-batch.json"), *chain]) == 1
    assert main(["verify", str(d / "sub" / "x.txt"), "--ufvk-file", key, "--proof",
                 str(proof), "--salt", "00" * 32, *chain]) == 1


def test_supersede_and_export(env):
    tmp, chain, doc, key = env
    main(["seal", str(doc), *chain])
    old = hashing.commit_file(doc)
    doc.write_text("corrected")
    new = hashing.commit_file(doc)
    assert main(["supersede", old, new, *chain]) == 0
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 0
    out = tmp / "seals.json"
    assert main(["export", "--ufvk-file", key, "-o", str(out), *chain]) == 0
    doc_ = json.loads(out.read_text())
    assert doc_["format"] == "mor-seals/1"
    assert [s["kind"] for s in doc_["seals"]] == ["file", "supersede"]


def test_export_leaves_foreign_memos_out(env):
    tmp, chain, doc, key = env
    from mor.chain import MockChain
    c = MockChain(tmp / "chain")
    c.seal("private note: rent paid to A.")
    main(["seal", str(doc), *chain])
    out = tmp / "s.json"
    main(["export", "--ufvk-file", key, "-o", str(out), *chain])
    assert "rent" not in out.read_text()


def test_dry_run_sends_nothing(env):
    tmp, chain, doc, key = env
    assert main(["seal", str(doc), "--dry-run", *chain]) == 0
    assert not (tmp / "chain" / "chain.json").exists()


def test_errors_exit_2(env, capsys):
    tmp, chain, doc, key = env
    assert main(["verify", str(tmp / "missing"), "--ufvk-file", key, *chain]) == 2
    assert main(["supersede", "aa" * 32, "aa" * 32, *chain]) == 2


def test_mainnet_needs_flag(monkeypatch):
    import argparse

    from mor import cli

    class Fake:
        name = "zecd"
        def network(self):
            return "main"

    monkeypatch.setattr(cli.ZecdChain, "from_env", classmethod(lambda cls, *a: Fake()))
    a = argparse.Namespace(chain="zecd", rpc=None, env_file=None, allow_mainnet=False, mock_dir=".")
    with pytest.raises(ChainError):
        open_chain(a)
    a.allow_mainnet = True
    assert open_chain(a).network() == "main"


def test_demo_runs(tmp_path, capsys):
    assert main(["demo", "--out", str(tmp_path / "demo")]) == 0
    assert "DEMO OK" in capsys.readouterr().out
    assert (tmp_path / "demo" / "seals.json").exists()
