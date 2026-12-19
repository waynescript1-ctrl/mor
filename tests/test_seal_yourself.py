"""docs/SEAL_YOURSELF.md: an outside user seals from their own wallet with `mor link` and verifies with their key.

Runs offline on the mock chain. The wallet "paying the link" is the mock wallet that owns the key, sending the
link's memo to itself, which is what a real wallet does when it pays a ZIP 321 link to its own address.
"""

import base64
import json
import re
import shlex
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import pytest

from mor import memo
from mor.chain import MockChain
from mor.cli import build_parser, main

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "SEAL_YOURSELF.md"
# a real testnet unified address (valid checksum), from zip321-kit's test vectors
UA = ("utest16qthv653jvfv6m2jdr83976pdyy2k4ff9d50wktx0s8lhg55ymrx6fwsgmja58adfcvqsy2492kzp996raxf72sqkk5v4sv3w2n"
      "4ql0kj7greyfkuyvz6ar7dk6mzxfn7ru57jg5wv3zuqhckcmrwculyhmgexsm4j8ptyy4cvjxmkd4")


def _link(out: str) -> str:
    return next(line for line in out.splitlines() if line.startswith("zcash:"))


def _memo_of(uri: str) -> str:
    q = dict(parse_qsl(urlsplit(uri).query))
    return base64.urlsafe_b64decode(q["memo"] + "=" * (-len(q["memo"]) % 4)).decode()


def test_outside_user_flow_offline(tmp_path, capsys):
    mock = ["--chain", "mock", "--mock-dir", str(tmp_path / "wallet")]
    doc = tmp_path / "thesis.pdf"
    doc.write_bytes(b"%PDF-1.7 a thesis nobody has seen\n")
    # step 2: the link
    assert main(["link", str(doc), "--to", UA, "--salt"]) == 0
    uri = _link(capsys.readouterr().out)
    receipt = tmp_path / "thesis.pdf.mor.json"
    r = json.loads(receipt.read_text())
    assert r["uri"] == uri and r["via"] == "zip321-link" and len(r["salt"]) == 64
    text = _memo_of(uri)
    assert memo.parse(text).kind == "salted"
    # step 3: the wallet that owns the address pays it to itself
    own = MockChain(tmp_path / "wallet")
    txid = own.seal(text)
    key = str(tmp_path / "wallet" / "sealer.ufvk.txt")
    # step 5: verify, who, export, with the owner's viewing key only
    assert main(["verify", str(doc), "--ufvk-file", key, "--receipt", str(receipt), *mock]) == 0
    assert "SEALED" in capsys.readouterr().out
    assert main(["who", str(doc), "--ufvk-file", key, "--receipt", str(receipt), "--txid", txid, *mock]) == 0
    assert main(["who", str(doc), "--ufvk-file", key, "--receipt", str(receipt), "--txid", "ab" * 32, *mock]) == 1
    out = tmp_path / "seals.json"
    assert main(["export", "--ufvk-file", key, "-o", str(out), *mock]) == 0
    seals = json.loads(out.read_text())
    assert [s["memo"] for s in seals["seals"]] == [text]
    # without the salt nobody can show it, and a changed byte fails
    assert main(["verify", str(doc), "--ufvk-file", key, *mock]) == 1
    doc.write_bytes(doc.read_bytes() + b" ")
    assert main(["verify", str(doc), "--ufvk-file", key, "--receipt", str(receipt), *mock]) == 1


def test_someone_else_paying_your_link_is_not_your_seal(tmp_path):
    mock = ["--chain", "mock", "--mock-dir", str(tmp_path / "wallet")]
    doc = tmp_path / "a.txt"
    doc.write_bytes(b"minutes of 19 December\n")
    assert main(["link", str(doc), "--to", UA]) == 0
    text = _memo_of(json.loads((tmp_path / "a.txt.mor.json").read_text())["uri"])
    MockChain(tmp_path / "wallet").receive(text)       # arrived at your address, paid by another wallet
    assert main(["verify", str(doc), "--ufvk-file", str(tmp_path / "wallet" / "sealer.ufvk.txt"), *mock]) == 1


def test_link_passes_the_zip321_kit_parser(tmp_path, capsys):
    kit = ROOT.parent / "zip321-kit"                    # a checkout next to this one, if there is one
    if kit.is_dir() and str(kit) not in sys.path:
        sys.path.append(str(kit))
    zip321 = pytest.importorskip("zip321.uri", reason="zip321-kit not installed")
    doc = tmp_path / "a.txt"
    doc.write_bytes(b"x\n")
    assert main(["link", str(doc), "--to", UA, "--salt"]) == 0
    uri = _link(capsys.readouterr().out)
    req = zip321.parse(uri, network="test")
    (p,) = req.payments
    assert p.address == UA and p.amount_zat == 10_000 and p.info is not None   # address checksum checked
    assert memo.parse(p.memo.decode()).kind == "salted"


def _doc_commands() -> list[list[str]]:
    text = DOC.read_text(encoding="utf-8")
    cmds = []
    for block in re.findall(r"```\n(.*?)```", text, re.S):
        for line in block.splitlines():
            line = line.strip()
            if line.startswith("python -m mor "):
                line = re.sub(r"<[^>]+>", "X", line).replace("--height X", "--height 1")
                cmds.append(shlex.split(line)[3:])
    return cmds


def test_every_command_on_the_page_parses():
    cmds = _doc_commands()
    assert {c[0] for c in cmds} >= {"link", "check-explorer", "seal", "verify", "who", "export"}
    ap = build_parser()
    for c in cmds:
        ap.parse_args(c)                                # SystemExit (a failure) on an unknown flag
    helper = (ROOT / "tools" / "zecd_wallet.py").read_text(encoding="utf-8")
    for flag in re.findall(r"python tools/zecd_wallet.py[^\n]*", DOC.read_text(encoding="utf-8")):
        for opt in re.findall(r"(--[a-z-]+)", flag):
            assert f'"{opt}"' in helper, opt
