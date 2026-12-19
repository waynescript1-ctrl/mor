"""Test vectors (tests/vectors/vectors.json): the code must reproduce them exactly.

The vectors were generated with a separate implementation that uses only hashlib (see PROTOCOL.md), so a
second implementation of MOR1 in any language can check itself against the same file.
"""

import hashlib
import json
from pathlib import Path

from mor import hashing, memo
from mor.cli import make_proof
from mor.verify import check_proof

VEC = Path(__file__).parent / "vectors"
V = json.loads((VEC / "vectors.json").read_text(encoding="utf-8"))
EX = Path(__file__).parent.parent / "examples" / "ashyq-qor-q4"


def _data(rel):
    return (VEC / rel).read_bytes()


def test_document_hashes_plain_and_salted():
    for d in V["documents"]:
        raw = _data(d["file"])
        assert len(raw) == d["bytes"]
        assert hashing.commit_bytes(raw) == d["sha256"] == hashlib.sha256(raw).hexdigest()
        assert hashing.commit_bytes(raw, d["salt"]) == d["salted_commitment"]
        assert hashing.commit_file(VEC / d["file"], d["salt"]) == d["salted_commitment"]


def test_batches_leaves_roots_memos_and_paths():
    for b in V["batches"]:
        cs = [hashing.commit_bytes(_data(f), next(d["salt"] for d in V["documents"] if d["file"] == f)
                                   if b["salted"] else None) for f in b["files"]]
        assert cs == b["commitments"]
        assert [hashing._leaf(bytes.fromhex(c)).hex() for c in cs] == b["leaf_hashes"]
        assert hashing.merkle_root(cs) == b["root"]
        assert memo.batch_memo(b["root"], b["size"]) == b["memo"]
        for i, c in enumerate(cs):
            assert hashing.merkle_path(cs, i) == b["paths"][i]
            assert hashing.root_from_path(c, i, b["size"], b["paths"][i]) == b["root"]
            proof = {"commitment": c, "index": i, "size": b["size"], "path": b["paths"][i], "root": b["root"],
                     "memo": b["memo"]}
            assert check_proof(proof, c) == b["root"]


def test_domain_separation_vector():
    d = V["domain_separation"]
    assert hashing.merkle_root([d["c1"], d["c2"]]) == d["root_of_two"]
    assert hashing.merkle_root([d["root_of_two"]]) == d["root_of_one_leaf_equal_to_that_root"]
    assert d["root_of_two"] != d["root_of_one_leaf_equal_to_that_root"]


def test_memo_vectors_parse_and_rebuild():
    for m in V["memos"]:
        s = memo.parse(m["memo"])
        assert s.kind == m["kind"], m["memo"]
        if m["kind"] == "foreign":
            continue
        assert s.prev == m.get("prev", "") and s.leaves == m.get("leaves", 0)
        assert s.old == m.get("old", "")
        if m["kind"] == "file":
            assert memo.seal_memo(s.digest, prev=s.prev or None) == m["memo"]
        elif m["kind"] == "salted":
            assert memo.seal_memo(s.digest, salted=True, prev=s.prev or None) == m["memo"]
        elif m["kind"] == "batch":
            assert memo.batch_memo(s.digest, s.leaves, prev=s.prev or None) == m["memo"]
        else:
            assert memo.supersede_memo(s.old, s.digest) == m["memo"]


def test_real_testnet_batch_is_reproduced():
    """The batch sealed on testnet (tx 975cd7e7...): documents + salts -> the memo found in the block."""
    manifest = json.loads((EX / "documents.mor-batch.json").read_text(encoding="utf-8"))
    cs = [hashing.commit_file(EX / "documents" / f["name"], f["salt"]) for f in manifest["files"]]
    assert cs == [f["commitment"] for f in manifest["files"]]
    root = hashing.merkle_root(cs)
    assert root == manifest["root"] == "a18fde3559484d5bfd7c31fab8ecf8b073c3b7120d560d55d3ae0638e5ae9f84"
    assert memo.batch_memo(root, len(cs)) == "MOR1|a18fde3559484d5bfd7c31fab8ecf8b073c3b7120d560d55d3ae0638e5ae9f84|B5"
    for i in range(len(cs)):
        p = make_proof(manifest, i)
        proof = json.loads((EX / "proofs" / (manifest["files"][i]["name"] + ".mor-proof.json")).read_text(encoding="utf-8"))
        assert p["path"] == proof["path"] and p["root"] == proof["root"]


def test_browser_code_reproduces_the_vectors():
    import shutil
    import subprocess
    import pytest
    if not shutil.which("node"):
        pytest.skip("node not installed")
    r = subprocess.run(["node", str(VEC.parent / "vectors_check.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["docs"] == [[d["sha256"], d["salted_commitment"]] for d in V["documents"]]
    assert out["batches"] == [[b["root"]] * b["size"] for b in V["batches"]]
    assert out["memos"] == [m["kind"] for m in V["memos"]]
