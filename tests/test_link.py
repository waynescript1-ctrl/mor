"""`mor link`: a ZIP 321 payment link that makes the same seal from any wallet that pays itself."""

import base64
import json
from urllib.parse import parse_qsl, urlsplit

import pytest

from mor import hashing, memo
from mor.chain import MockChain
from mor.cli import main, zip321_link

UA = "utest1" + "qpzry9x8gf2tvdw0s3jn54khce6mua7l" * 3  # bech32 charset only; shape check, not a real address


def _decode(uri: str) -> tuple[str, dict[str, str]]:
    u = urlsplit(uri)
    assert u.scheme == "zcash" and "#" not in uri
    return u.path, dict(parse_qsl(u.query, keep_blank_values=True))


def _memo(b64: str) -> str:
    assert "=" not in b64 and "+" not in b64 and "/" not in b64  # base64url, no padding (ZIP 321)
    return base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4)).decode("utf-8")


def test_link_carries_the_seal_memo(tmp_path, capsys):
    doc = tmp_path / "thesis.txt"
    doc.write_bytes(b"draft 3\n")
    assert main(["link", str(doc), "--to", UA]) == 0
    out = capsys.readouterr().out
    uri = next(line for line in out.splitlines() if line.startswith("zcash:"))
    addr, q = _decode(uri)
    assert addr == UA and q["amount"] == "0.0001" and set(q) == {"amount", "memo"}
    text = _memo(q["memo"])
    assert text == f"MOR1|{hashing.commit_file(doc)}"
    assert memo.parse(text).kind == "file"
    receipt = json.loads((tmp_path / "thesis.txt.mor.json").read_text())
    assert receipt["uri"] == uri and receipt["txid"] is None and receipt["salt"] is None


def test_salted_link_then_paid_from_own_wallet_verifies(tmp_path):
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    doc = tmp_path / "contract.pdf"
    doc.write_bytes(b"%PDF signed\n")
    assert main(["link", str(doc), "--to", UA, "--salt"]) == 0
    receipt = tmp_path / "contract.pdf.mor.json"
    r = json.loads(receipt.read_text())
    text = _memo(_decode(r["uri"])[1]["memo"])
    assert memo.parse(text).kind == "salted" and len(r["salt"]) == 64
    key = str(tmp_path / "chain" / "sealer.ufvk.txt")
    # the wallet that owns the address pays the link to itself: exactly what `mor seal` would send
    MockChain(tmp_path / "chain").seal(text)
    assert main(["verify", str(doc), "--ufvk-file", key, "--receipt", str(receipt), *chain]) == 0
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 1  # salt needed


def test_link_paid_by_a_stranger_is_not_a_seal(tmp_path):
    chain = ["--chain", "mock", "--mock-dir", str(tmp_path / "chain")]
    doc = tmp_path / "a.txt"
    doc.write_bytes(b"x\n")
    assert main(["link", str(doc), "--to", UA]) == 0
    text = _memo(_decode(json.loads((tmp_path / "a.txt.mor.json").read_text())["uri"])[1]["memo"])
    MockChain(tmp_path / "chain").receive(text)  # someone else paid the link to the sealer's address
    key = str(tmp_path / "chain" / "sealer.ufvk.txt")
    assert main(["verify", str(doc), "--ufvk-file", key, *chain]) == 1


def test_link_with_replaces_and_amount():
    prev = "ab" * 32
    uri = zip321_link(UA, memo.seal_memo("cd" * 32, prev=prev), "0.5")
    _, q = _decode(uri)
    assert q["amount"] == "0.5"
    s = memo.parse(_memo(q["memo"]))
    assert s.kind == "file" and s.prev == prev


@pytest.mark.parametrize("addr", ["tmEZhbWHTpdKMw5it8YDspUXSMGQyFwovpU", "ztestsapling1abc", "", "utest1ABC"])
def test_link_refuses_addresses_that_cannot_take_the_seal(addr):
    with pytest.raises(ValueError):
        zip321_link(addr, "MOR1|" + "00" * 32)


@pytest.mark.parametrize("amount", ["", "-1", "1e-4", "0.000000001", ".5", "01", "1,0", "21000001"])
def test_link_refuses_bad_amounts(amount):
    with pytest.raises(ValueError):
        zip321_link(UA, "MOR1|" + "00" * 32, amount)


def test_link_cli_error_exit_2(tmp_path, capsys):
    doc = tmp_path / "a.txt"
    doc.write_bytes(b"x")
    assert main(["link", str(doc), "--to", "tmEZhbWHTpdKMw5it8YDspUXSMGQyFwovpU"]) == 2
    assert "unified address" in capsys.readouterr().err
