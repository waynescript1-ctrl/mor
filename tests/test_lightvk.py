"""mor verify FILE --ufvk KEY --txid T: one transaction opened with a viewing key, no wallet (mor/lightvk.py).

Offline: the raw transactions are saved (docs/receipts, tests/fixtures/proofstamp) and so is what tools/mor-vk
printed for them (tests/fixtures/lightvk). A fake mor-vk replays those outputs, so the command line is tested
end to end without Rust; the real binary is run on the same transactions when it is built (or MOR_VK is set).
"""

import json
import sys
from pathlib import Path

import pytest

from mor import lightvk
from mor.cli import main
from mor.hashing import commit_file
from mor.zots import sha256_file

ROOT = Path(__file__).resolve().parent.parent
LV = ROOT / "tests" / "fixtures" / "lightvk"
PS = ROOT / "tests" / "fixtures" / "proofstamp"
SEALER = ROOT / "proof" / "sealer.ufvk.txt"
ISSUER = PS / "issuer-testnet.ufvk"
SEAL1 = "dacf40f5e30d0ce08d5f9e69baa09e75bdd70ccfcfd6cdc9946b7ba0bf2773b4"
SEAL2 = "975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080"
PS_SINGLE = "26b5dc2ec788d1c1173ea15107bb0ac9cf9f647814a8a8854dd6e76cabc23516"
PS_BATCH = "7fb10f58913a295b79e18dd21ad272e53a1a3a825b94225f335f8e436f0fabca"
RAW = {SEAL1: ROOT / "docs/receipts/dacf40f5.tx.hex", SEAL2: ROOT / "docs/receipts/975cd7e7.tx.hex",
       PS_SINGLE: PS / "26b5dc2e.tx.hex", PS_BATCH: PS / "7fb10f58.tx.hex"}
Q4 = ROOT / "examples" / "ashyq-qor-q4"


def report(name: str) -> dict:
    return json.loads((LV / f"{name}.mor-vk.json").read_text(encoding="utf-8"))


def test_seal_1_valid_and_changed_file_not():
    f = ROOT / "proof" / "sealed-on-testnet.txt"
    r = lightvk.match(SEAL1, report("dacf40f5"), commit_file(f), sha256_file(f))
    assert r.ok and r.kind == "mor" and r.seal.startswith("MOR1|1ae63081")
    assert (r.match.pool, r.match.index, r.match.how) == ("ironwood", 0, "sent")
    bad = lightvk.match(SEAL1, report("dacf40f5"), "00" * 32, "11" * 32)
    assert not bad.ok and "another seal" in bad.reason


def test_batch_seal_with_proof():
    from mor.verify import check_proof
    doc = Q4 / "documents" / "quarterly-0-4761185.md"
    proof = json.loads((Q4 / "proofs" / "quarterly-0-4761185.md.mor-proof.json").read_text(encoding="utf-8"))
    c = commit_file(doc, proof.get("salt"))
    root = check_proof(proof, c)
    r = lightvk.match(SEAL2, report("975cd7e7"), c, sha256_file(doc), batch_root=root, batch_size=int(proof["size"]))
    assert r.ok and r.seal.endswith("|B5")
    wrong_size = lightvk.match(SEAL2, report("975cd7e7"), c, sha256_file(doc), batch_root=root, batch_size=4)
    assert not wrong_size.ok


def test_proofstamp_stamp_valid_and_edited_not():
    rep = report("26b5dc2e")
    good = PS / "proofstamp-test.txt"
    r = lightvk.match(PS_SINGLE, rep, commit_file(good), sha256_file(good))
    assert r.ok and r.kind == "zots" and r.seal == sha256_file(good)
    edited = PS / "proofstamp-test-edited.txt"
    assert not lightvk.match(PS_SINGLE, rep, commit_file(edited), sha256_file(edited)).ok


def test_other_key_and_wrong_transaction():
    f = ROOT / "proof" / "sealed-on-testnet.txt"
    r = lightvk.match(SEAL1, report("dacf40f5.other-key"), commit_file(f), sha256_file(f))
    assert not r.ok and "opens none" in r.reason
    # the source answered with another transaction than the one asked for
    r = lightvk.match(SEAL2, report("dacf40f5"), commit_file(f), sha256_file(f))
    assert not r.ok and "not " + SEAL2 in r.reason


@pytest.fixture
def fake_tool(tmp_path):
    """A stand-in mor-vk: reads key and raw tx from stdin like the real one, replays the saved output."""
    table = {RAW[t].read_text(encoding="utf-8").strip(): str(LV / f"{n}.mor-vk.json")
             for t, n in ((SEAL1, "dacf40f5"), (SEAL2, "975cd7e7"), (PS_SINGLE, "26b5dc2e"), (PS_BATCH, "7fb10f58"))}
    m = tmp_path / "map.json"
    m.write_text(json.dumps(table), encoding="utf-8")
    s = tmp_path / "fake_vk.py"
    s.write_text("import json,sys\nargs=sys.argv[1:]\nassert '--stdin' in args\n"
                 "key,tx=[l.strip() for l in sys.stdin.read().splitlines() if l.strip()]\n"
                 "assert key.startswith('uviewtest1')\n"
                 f"m=json.load(open({str(m)!r},encoding='utf-8'))\n"
                 "sys.stdout.write(open(m[tx],encoding='utf-8').read())\n", encoding="utf-8")
    return f'"{Path(sys.executable).as_posix()}" "{s.as_posix()}"'


def test_cli_light_verify(fake_tool, tmp_path, capsys):
    f = ROOT / "proof" / "sealed-on-testnet.txt"
    args = ["verify", "--file", str(f), "--ufvk-file", str(SEALER), "--txid", SEAL1,
            "--tx-hex", str(RAW[SEAL1]), "--vk-tool", fake_tool]
    assert main(args) == 0
    out = capsys.readouterr().out
    assert out.startswith("VALID  the Mör seal MOR1|1ae63081") and "who wrote it" in out
    changed = tmp_path / "changed.txt"
    changed.write_bytes(f.read_bytes() + b"x")
    assert main(["verify", str(changed)] + args[3:]) == 1
    assert capsys.readouterr().out.startswith("NOT VALID")
    # ProofStamp's stamp with their published key, given as text
    key = ISSUER.read_text(encoding="utf-8").strip()
    assert main(["verify", str(PS / "proofstamp-test.txt"), "--ufvk", key, "--txid", PS_SINGLE,
                 "--tx-hex", str(RAW[PS_SINGLE]), "--vk-tool", fake_tool, "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["valid"] and d["kind"] == "zots" and d["output"]["pool"] == "ironwood"
    assert key not in json.dumps(d)


def test_cli_verify_zots_light(fake_tool, capsys):
    b = PS / "batch"
    base = ["--ufvk-file", str(ISSUER), "--light", "--tx-hex", str(RAW[PS_BATCH]), "--vk-tool", fake_tool]
    for i in range(1, 5):
        assert main(["verify-zots", str(b / f"certificate-{i}.txt.proofstamp.json"),
                     "--file", str(b / f"certificate-{i}.txt")] + base) == 0
        assert "OK    viewing key (light, no wallet)" in capsys.readouterr().out
    assert main(["verify-zots", str(b / "certificate-1.txt.proofstamp.json"),
                 "--file", str(b / "certificate-2.txt")] + base) == 1


def test_fixtures_hold_no_spending_material():
    for p in list(LV.glob("*.json")) + [ISSUER]:
        t = p.read_text(encoding="utf-8")
        assert "secret-extended-key" not in t and "uskey" not in t and "zxview" not in t


def _real_tool():
    try:
        return lightvk.tool_command()
    except lightvk.LightError:
        return None


@pytest.mark.skipif(_real_tool() is None, reason="tools/mor-vk not built and MOR_VK not set")
def test_real_mor_vk_gives_the_saved_outputs():
    for txid, key, name in ((SEAL1, SEALER, "dacf40f5"), (SEAL2, SEALER, "975cd7e7"),
                            (PS_SINGLE, ISSUER, "26b5dc2e"), (PS_BATCH, ISSUER, "7fb10f58"),
                            (SEAL1, ISSUER, "dacf40f5.other-key")):
        got = lightvk.open_tx(key.read_text(encoding="utf-8").strip(), RAW[txid].read_text(encoding="utf-8"))
        assert got == report(name)
