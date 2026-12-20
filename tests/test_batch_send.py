"""batch-send: one transaction seals the batch root AND delivers each recipient their own inclusion proof memo."""

import json
from pathlib import Path

import pytest

from mor import batchsend, hashing, memo
from mor.chain import MockChain, ZecdChain, incoming_from_entries, mock_key, outgoing_from_entries
from mor.cli import main

ROOT = Path(__file__).resolve().parent.parent
DIPLOMAS = {f"diploma-{i}.txt": f"DEMO diploma {i}\nGraduate {i}\n".encode() for i in range(1, 6)}


@pytest.fixture
def sent(tmp_path):
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    d = tmp_path / "diplomas"
    d.mkdir()
    keys = {}
    for i, (name, data) in enumerate(DIPLOMAS.items(), 1):
        (d / name).write_bytes(data)
        keys[name] = tmp_path / f"grad{i}.ufvk.txt"
        keys[name].write_text(mock_key() + "\n")
    rec = tmp_path / "recipients.json"
    rec.write_text(json.dumps({n: k.read_text().strip() for n, k in keys.items()}))
    assert main(["batch-send", str(d), "--to", str(rec), "--salt", "--proofs", str(tmp_path / "proofs"), *chain]) == 0
    assert main(["export", "--ufvk-file", str(tmp_path / "chain" / "sealer.ufvk.txt"), "-o",
                 str(tmp_path / "seals.json"), *chain]) == 0
    manifest = json.loads((tmp_path / "diplomas.mor-batch.json").read_text())
    return tmp_path, chain, d, keys, manifest


def _salt(tmp, name):
    return json.loads((tmp / "proofs" / f"{name}.mor-proof.json").read_text())["salt"]


# --- memo format -------------------------------------------------------------------------


def test_full_proof_memo_round_trips_and_fits_512_bytes_up_to_1024_files():
    cs = [hashing.commit_bytes(i.to_bytes(2, "big")) for i in range(1024)]
    root = hashing.merkle_root(cs)
    for i in (0, 511, 1023):
        path = hashing.merkle_path(cs, i)
        text = batchsend.proof_memo(root, i, 1024, path)
        assert len(text.encode()) <= memo.MEMO_MAX_BYTES and "|H" not in text
        pm = batchsend.parse_proof_memo(text)
        assert pm.path == path and batchsend.check_memo(cs[i], pm) == root


def test_too_long_path_falls_back_to_compact_and_needs_the_proof_file():
    cs = [hashing.commit_bytes(i.to_bytes(2, "big")) for i in range(1025)]
    root, path = hashing.merkle_root(cs), hashing.merkle_path(cs, 7)
    text = batchsend.proof_memo(root, 7, 1025, path)
    assert len(path) == 11 and text.split("|")[4] == "H" + batchsend.path_digest(path)
    assert len(text.encode()) <= memo.MEMO_MAX_BYTES
    pm = batchsend.parse_proof_memo(text)
    assert batchsend.check_memo(cs[7], pm) is None  # no path without the proof file
    proof = {"index": 7, "size": 1025, "path": path}
    assert batchsend.check_memo(cs[7], pm, proof) == root
    assert batchsend.check_memo(cs[7], pm, {**proof, "path": path[:-1] + [path[0]]}) is None
    assert batchsend.check_memo(cs[7], pm, {**proof, "index": 8}) is None


def test_proof_memo_is_not_a_seal_and_malformed_ones_parse_to_none():
    text = batchsend.proof_memo("ab" * 32, 0, 1, [])
    assert memo.parse(text).kind == "foreign"  # never counted as a seal of the sender
    h_path = ["1c" + "00" * 31, "ab" * 32]  # a full path whose base64url starts with "H" is not the compact form
    h_text = batchsend.proof_memo("ab" * 32, 0, 3, h_path)
    assert h_text.split("|")[4].startswith("H") and batchsend.parse_proof_memo(h_text).path == h_path
    for bad in ("MOR1P|" + "ab" * 32 + "|1|1|", "MOR1P|" + "ab" * 32 + "|0|0|", "MOR1P|xyz|0|1|",
                "MOR1P|" + "ab" * 32 + "|0|2|abc", "MOR1|" + "ab" * 32 + "|B2", "", None):
        assert batchsend.parse_proof_memo(bad) is None


def test_memo_carries_no_salt_name_or_commitment(sent):
    tmp, chain, d, keys, manifest = sent
    for f, o in zip(manifest["files"], manifest["outputs"]):
        assert f["salt"] not in o["memo"] and f["commitment"] not in o["memo"] and f["name"] not in o["memo"]


# --- sending -------------------------------------------------------------------------------


def test_one_transaction_root_for_the_sealer_and_one_proof_per_recipient(sent):
    tmp, chain, d, keys, manifest = sent
    sealer = MockChain(tmp / "chain")
    rows = json.loads((tmp / "chain" / "chain.json").read_text())["txs"]
    assert {r["txid"] for r in rows} == {manifest["txid"]}
    seals = [m for m in sealer.outgoing_memos() if memo.parse(m.memo).kind != "foreign"]
    assert [m.memo for m in seals] == [manifest["memo"]]
    assert json.loads((tmp / "seals.json").read_text())["seals"][0]["kind"] == "batch"
    for name, key in keys.items():
        got = MockChain(tmp / "chain", key=key.read_text().strip()).incoming_memos()
        assert len(got) == 1 and got[0].txid == manifest["txid"]
        assert got[0].memo == next(o["memo"] for o in manifest["outputs"] if o["file"] == name)


def test_zecd_send_many_is_one_z_sendmany_with_n_plus_one_outputs():
    calls = []

    class Rpc:
        def call(self, method, *params):
            calls.append((method, params))
            return {"getnewaddress": "utest1own", "z_sendmany": "op",
                    "z_waitforoperation": {"status": "success", "result": {"txid": "cd" * 32}}}[method]

    outs = [{"address": f"utest1r{i}", "memo": f"MOR1P|{i}", "amount_zat": 1000} for i in range(3)]
    assert ZecdChain(Rpc()).send_many("MOR1|" + "ab" * 32 + "|B3", outs, amount_zat=10_000) == "cd" * 32
    (src, recipients), = [p for m, p in calls if m == "z_sendmany"]
    assert src == "ANY_ORCHARD" and [r["address"] for r in recipients] == ["utest1own", "utest1r0", "utest1r1", "utest1r2"]
    assert bytes.fromhex(recipients[2]["memo"]).decode() == "MOR1P|1" and recipients[1]["amount"] == 0.00001


def test_recipient_sees_receive_rows_only_and_sealer_sees_its_send_rows():
    e = [{"txid": "t1", "category": "receive", "memoStr": "MOR1P|x", "blockheight": 5, "status": "mined",
          "confirmations": 3, "blocktime": 1797675535},
         {"txid": "t2", "category": "send", "memoStr": "mine", "blockheight": 6, "status": "mined", "confirmations": 2},
         {"txid": "t2", "category": "receive", "memoStr": "mine", "blockheight": 6, "status": "mined", "confirmations": 2}]
    assert [m.txid for m in incoming_from_entries(e)] == ["t1"]
    assert [m.txid for m in outgoing_from_entries(e)] == ["t2"]


def test_recipients_file_checks(tmp_path):
    names = ["a.txt", "b.txt"]
    addr = "utest1" + "q" * 60
    f = tmp_path / "r.json"
    f.write_text(json.dumps({"a.txt": addr, "b.txt": addr}))
    with pytest.raises(ValueError, match="same address"):
        batchsend.load_recipients(f, names)
    f.write_text(json.dumps({"a.txt": addr}))
    with pytest.raises(ValueError, match="missing"):
        batchsend.load_recipients(f, names)
    f.write_text(json.dumps({"a.txt": addr, "b.txt": "tmXYZ"}))
    with pytest.raises(ValueError, match="transparent"):
        batchsend.load_recipients(f, names)
    f.write_text(json.dumps({"recipients": [{"file": "a.txt", "address": addr}, {"file": "b.txt", "address": addr[:-1] + "p"}]}))
    assert len(batchsend.load_recipients(f, names)) == 2


def test_fee_is_zip317_for_n_plus_two_actions():
    assert batchsend.zip317_fee(3) == 25_000 and batchsend.zip317_fee(0) == 10_000


def test_dry_run_sends_nothing(tmp_path, capsys):
    d = tmp_path / "d"
    d.mkdir()
    (d / "x.txt").write_bytes(b"x")
    rec = tmp_path / "r.json"
    rec.write_text(json.dumps({"x.txt": mock_key()}))
    assert main(["batch-send", str(d), "--to", str(rec), "--dry-run", "--mock-dir", str(tmp_path / "c")]) == 0
    assert "dry run" in capsys.readouterr().out and not (tmp_path / "c" / "chain.json").exists()


# --- the recipient's check -------------------------------------------------------------------


def test_each_recipient_verifies_their_own_diploma_from_their_wallet(sent, capsys):
    tmp, chain, d, keys, manifest = sent
    for name, key in keys.items():
        capsys.readouterr()
        assert main(["verify", str(d / name), "--salt", _salt(tmp, name), "--inbox", str(key),
                     "--seals", str(tmp / "seals.json"), *chain]) == 0
        out = capsys.readouterr().out
        assert "IN BATCH" in out and "SEALED" in out and "same transaction" in out


def test_a_recipient_cannot_use_someone_elses_memo(sent, capsys):
    tmp, chain, d, keys, manifest = sent
    names = list(keys)
    # graduate 1's wallet holds only graduate 1's proof: graduate 2's diploma finds nothing there
    assert main(["verify", str(d / names[1]), "--salt", _salt(tmp, names[1]), "--inbox", str(keys[names[0]]),
                 *chain]) == 1
    assert "NOT FOUND" in capsys.readouterr().out


def test_changed_diploma_or_wrong_salt_fails(sent, tmp_path, capsys):
    tmp, chain, d, keys, manifest = sent
    name = next(iter(keys))
    forged = tmp_path / "forged.txt"
    forged.write_bytes(DIPLOMAS[name].replace(b"Graduate", b"Graduatf"))
    assert main(["verify", str(forged), "--salt", _salt(tmp, name), "--inbox", str(keys[name]), *chain]) == 1
    assert main(["verify", str(d / name), "--salt", "00" * 32, "--inbox", str(keys[name]), *chain]) == 1


def test_tampered_memo_fails(sent):
    tmp, chain, d, keys, manifest = sent
    name, out = manifest["files"][0]["name"], manifest["outputs"][0]["memo"]
    root, idx, size, path = out.split("|")[1:]
    flipped = path[:5] + ("A" if path[5] != "A" else "B") + path[6:]
    for bad in (f"MOR1P|{root}|{idx}|{size}|{flipped}", f"MOR1P|{root}|{int(idx) + 1}|{size}|{path}",
                f"MOR1P|{'0' * 64}|{idx}|{size}|{path}"):
        assert main(["verify", str(d / name), "--salt", _salt(tmp, name), "--memo", bad]) == 1
    assert main(["verify", str(d / name), "--salt", _salt(tmp, name), "--memo", out, "--txid", manifest["txid"],
                 "--seals", str(tmp / "seals.json")]) == 0


def test_a_strangers_proof_memo_is_not_sealed(sent, capsys):
    """Anyone can send a MOR1P memo for a root of their own: without the sealer's seal of it in that tx it fails."""
    tmp, chain, d, keys, manifest = sent
    name = manifest["files"][0]["name"]
    c = manifest["files"][0]["commitment"]
    fake_root = hashing.merkle_root([c, "ee" * 32])
    fake = batchsend.proof_memo(fake_root, 0, 2, hashing.merkle_path([c, "ee" * 32], 0))
    stranger = MockChain(tmp / "chain", key=mock_key())
    txid = stranger.send_many(memo.batch_memo(fake_root, 2), [{"address": keys[name].read_text().strip(),
                                                                "memo": fake, "amount_zat": 1}])
    capsys.readouterr()
    assert main(["verify", str(d / name), "--salt", _salt(tmp, name), "--memo", fake, "--txid", txid]) == 0  # in batch...
    assert main(["verify", str(d / name), "--salt", _salt(tmp, name), "--memo", fake, "--txid", txid,
                 "--seals", str(tmp / "seals.json")]) == 1  # ...but not the sealer's batch
    assert "NOT SEALED" in capsys.readouterr().out


def test_proof_file_carries_the_delivered_memo(sent):
    tmp, chain, d, keys, manifest = sent
    for f, o in zip(manifest["files"], manifest["outputs"]):
        p = json.loads((tmp / "proofs" / f"{f['name']}.mor-proof.json").read_text())
        assert p["proof_memo"] == o["memo"] and p["txid"] == manifest["txid"]


# --- the live run ----------------------------------------------------------------------------

LIVE = ROOT / "examples" / "batch-send"


def test_live_batch_send_files_check_offline():
    """The testnet run of docs/runs/batch-send-2026-12-20.txt: every diploma checks against the memo its
    graduate received, and the root is the published sealer's seal in that same transaction."""
    manifest = json.loads((LIVE / "diplomas.mor-batch.json").read_text(encoding="utf-8"))
    seals = json.loads((ROOT / "proof" / "seals-all.testnet.json").read_text(encoding="utf-8"))
    assert batchsend.anchor(seals, manifest["txid"], manifest["root"], manifest["size"])
    for f, o in zip(manifest["files"], manifest["outputs"]):
        c = hashing.commit_file(LIVE / "diplomas" / f["name"], f["salt"])
        assert batchsend.check_memo(c, batchsend.parse_proof_memo(o["memo"])) == manifest["root"]
    run = (ROOT / "docs" / "runs" / "batch-send-2026-12-20.txt").read_text(encoding="utf-8")
    assert manifest["txid"] in run
