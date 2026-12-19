"""Who sealed it: the organization's published viewing key confirms the seal is in its wallet (offline, mock chain)."""

import io
import json

from mor.cli import main
from mor.verify import key_fingerprint, parse_viewing_key

ORG_KEY = "uviewmock1" + "ab" * 24
OTHER_KEY = "uviewmock1" + "cd" * 24


def setup(tmp_path):
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    keyfile = tmp_path / "chain" / "sealer.ufvk.txt"
    (tmp_path / "chain").mkdir()
    keyfile.write_text(ORG_KEY + "\n")
    doc = tmp_path / "report.txt"
    doc.write_bytes(b"annual report")
    assert main(["seal", str(doc), *chain]) == 0
    return chain, keyfile, doc


def test_org_wallet_confirms(tmp_path, capsys):
    chain, keyfile, doc = setup(tmp_path)
    capsys.readouterr()
    assert main(["who", str(doc), "--ufvk-file", str(keyfile), "--org", "Example Fund", *chain,
                 "--receipt", str(tmp_path / "report.txt.mor.json")]) == 0
    out = capsys.readouterr().out
    assert "SEALED BY" in out and "Example Fund" in out and "TRANSACTION MATCHES" in out
    assert key_fingerprint(ORG_KEY) in out
    assert ORG_KEY not in out and "ab" * 24 not in out  # the key itself is never printed
    assert "does not show" in out and "spending key" in out


def test_pasted_key_and_stdin(tmp_path, capsys, monkeypatch):
    chain, _, doc = setup(tmp_path)
    assert main(["who", str(doc), "--ufvk", ORG_KEY, *chain]) == 0
    monkeypatch.setattr("sys.stdin", io.StringIO(ORG_KEY + "\n"))
    assert main(["who", str(doc), "--ufvk", "-", *chain]) == 0
    assert ORG_KEY not in capsys.readouterr().out


def test_another_wallet_is_not_the_sealer(tmp_path, capsys):
    chain, _, doc = setup(tmp_path)
    capsys.readouterr()
    assert main(["who", str(doc), "--ufvk", OTHER_KEY, *chain]) == 1
    assert "NOT CONFIRMED" in capsys.readouterr().out


def test_changed_document_not_confirmed(tmp_path):
    chain, keyfile, doc = setup(tmp_path)
    doc.write_bytes(b"annual report!")
    assert main(["who", str(doc), "--ufvk-file", str(keyfile), *chain]) == 1


def test_named_transaction_must_match(tmp_path, capsys):
    chain, keyfile, doc = setup(tmp_path)
    capsys.readouterr()
    assert main(["who", str(doc), "--ufvk-file", str(keyfile), "--txid", "ee" * 32, *chain]) == 1
    assert "TRANSACTION DIFFERS" in capsys.readouterr().out


def test_received_memo_does_not_make_a_seal(tmp_path):
    """A stranger paying the org's address with a MOR1 memo is not the org sealing it."""
    from mor import hashing, memo
    from mor.chain import MockChain
    d = tmp_path / "chain"
    org = MockChain(d, key=ORG_KEY)
    doc = tmp_path / "x.txt"
    doc.write_bytes(b"forged by a stranger")
    org.receive(memo.seal_memo(hashing.commit_file(doc)))
    assert main(["who", str(doc), "--ufvk", ORG_KEY, "--chain", "mock", "--mock-dir", str(d)]) == 1


def test_batch_proof_with_org_key(tmp_path, capsys):
    chain, keyfile, _ = setup(tmp_path)
    d = tmp_path / "pages"
    d.mkdir()
    for i in range(3):
        (d / f"p{i}.txt").write_text(f"page {i}")
    assert main(["batch", str(d), "--salt", "--proofs", str(tmp_path / "pr"), *chain]) == 0
    manifest = json.loads((tmp_path / "pages.mor-batch.json").read_text())
    proof = tmp_path / "pr" / "p1.txt.mor-proof.json"
    capsys.readouterr()
    assert main(["who", str(d / "p1.txt"), "--ufvk-file", str(keyfile), "--proof", str(proof), *chain]) == 0
    out = capsys.readouterr().out
    assert "SEALED BY" in out and "TRANSACTION MATCHES" in out and manifest["root"] in out


def test_spending_keys_and_missing_key_refused(tmp_path, capsys):
    chain, _, doc = setup(tmp_path)
    capsys.readouterr()
    for bad in ("secret-extended-key-main1qqqqqq", "abandon ability able about above absent absorb abstract absurd abuse access accident"):
        assert main(["who", str(doc), "--ufvk", bad, *chain]) == 2
        err = capsys.readouterr()
        assert bad not in err.out and bad not in err.err
    assert main(["who", str(doc), *chain]) == 2
    try:
        parse_viewing_key("nonsense")
    except ValueError:
        pass
    else:
        raise AssertionError
