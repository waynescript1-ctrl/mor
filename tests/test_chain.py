"""zecd entry shapes below are trimmed from real testnet replies (zecd 0.11.0-rc1)."""

import pytest

from mor import chain, memo
from mor.chain import ChainError, MockChain, ZecdChain, outgoing_from_entries

H = "1ae63081a6af993b5c00de78206e36655cfdc60b7dd872c8cbcb59a6d36a0e4d"
M = memo.seal_memo(H)


def row(txid, category, memo_str="", outindex=0, height=4762100, status="mined", conf=8):
    e = {"txid": txid, "category": category, "outindex": outindex, "pool": "orchard", "status": status,
         "confirmations": conf, "blocktime": 1797675535}
    if height is not None:
        e["blockheight"] = height
    if memo_str:
        e["memoStr"] = memo_str
        e["memo"] = memo_str.encode().hex()
    return e


def test_self_send_in_spending_wallet():
    got = outgoing_from_entries([row("t1", "send", M), row("t1", "receive", M)])
    assert [(m.txid, m.memo, m.height) for m in got] == [("t1", M, 4762100)]
    assert got[0].time == "2026-12-19T10:18:55+00:00"


def test_watch_only_shape_memo_on_receive_row_only():
    # the wallet spent (send row without memo); the memo shows on the self-addressed receive row
    got = outgoing_from_entries([row("t1", "send", "", outindex=1), row("t1", "receive", M)])
    assert [m.memo for m in got] == [M]


def test_memo_from_a_stranger_is_never_a_seal():
    assert outgoing_from_entries([row("t9", "receive", M)]) == []


def test_expired_and_conflicted_are_dropped():
    assert outgoing_from_entries([row("t2", "send", M, status="expired")]) == []
    assert outgoing_from_entries([row("t3", "send", M, conf=-1)]) == []


def test_unmined_has_no_height():
    got = outgoing_from_entries([row("t4", "send", M, height=None, status="waiting", conf=0)])
    assert got[0].height is None and got[0].time is None


def test_hex_only_memo_and_zip302_empty():
    e = row("t5", "send", M)
    del e["memoStr"]
    assert outgoing_from_entries([e])[0].memo == M
    e2 = row("t6", "send")
    e2["memo"] = "f6" + "00" * 511
    assert outgoing_from_entries([e2]) == []


class FakeRpc:
    def __init__(self, chain="test", spend=True):
        self.calls = []
        self.chain = chain
        self.spend = spend

    def call(self, method, *params):
        self.calls.append((method, params))
        return {
            "getblockchaininfo": {"chain": self.chain},
            "getwalletinfo": {"private_keys_enabled": self.spend},
            "getnewaddress": "utest1own",
            "z_sendmany": "opid-1",
            "z_waitforoperation": {"status": "success", "result": {"txid": "ab" * 32}},
            "z_listtransactions": [row("t1", "send", M), row("t1", "receive", M)],
            "getblockcount": 4762060,
        }[method]


def test_zecd_seal_is_a_self_send_with_hex_memo():
    rpc = FakeRpc()
    txid = ZecdChain(rpc).seal(M, amount_zat=10_000)
    assert txid == "ab" * 32
    send = next(p for m, p in rpc.calls if m == "z_sendmany")
    assert send[1][0]["address"] == "utest1own"
    assert bytes.fromhex(send[1][0]["memo"]).decode() == M
    assert send[1][0]["amount"] == 0.0001


def test_zecd_failed_operation_raises():
    rpc = FakeRpc()
    rpc.call = lambda m, *p: {"getnewaddress": "utest1own", "z_sendmany": "op",
                              "z_waitforoperation": {"status": "failed", "error": "no funds"}}[m]
    with pytest.raises(ChainError):
        ZecdChain(rpc).seal(M)


def test_zecd_listing():
    assert [m.memo for m in ZecdChain(FakeRpc()).outgoing_memos()] == [M]


def test_from_env_needs_password(monkeypatch, tmp_path):
    monkeypatch.delenv("ZECD_RPC_PASSWORD", raising=False)
    with pytest.raises(ChainError):
        ZecdChain.from_env("http://127.0.0.1:1/")
    f = tmp_path / ".env"
    f.write_text("ZECD_RPC_PASSWORD=s3cret\n")
    c = ZecdChain.from_env("http://127.0.0.1:1/", str(f))
    assert "s3cret" not in repr(c.rpc.__dict__.get("url"))


def test_unreachable_rpc_is_a_chain_error():
    with pytest.raises(ChainError):
        chain.ZecdRpc("http://127.0.0.1:9/", "u", "p", timeout=2).call("getblockcount")


def test_mock_chain_separates_keys_and_directions(tmp_path):
    a = MockChain(tmp_path)
    a.seal(M)
    a.receive(memo.seal_memo("cd" * 32))  # a stranger's memo to the sealer
    b = MockChain(tmp_path, key="uviewmock1" + "00" * 24)
    b.seal(memo.seal_memo("ef" * 32))
    assert [m.memo for m in MockChain(tmp_path).outgoing_memos()] == [M]
    assert [m.memo for m in b.outgoing_memos()] == [memo.seal_memo("ef" * 32)]
    assert a.tip() == 1003
