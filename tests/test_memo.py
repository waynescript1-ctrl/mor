import pytest

from mor import memo

H = "ab" * 32
H2 = "cd" * 32


def test_roundtrip_all_kinds():
    assert memo.parse(memo.seal_memo(H)).kind == "file"
    s = memo.parse(memo.seal_memo(H, salted=True))
    assert (s.kind, s.digest) == ("salted", H)
    b = memo.parse(memo.batch_memo(H, 12))
    assert (b.kind, b.digest, b.leaves) == ("batch", H, 12)
    x = memo.parse(memo.supersede_memo(H, H2))
    assert (x.kind, x.old, x.digest) == ("supersede", H, H2)


def test_memo_fits_field():
    assert len(memo.supersede_memo(H, H2).encode()) < memo.MEMO_MAX_BYTES


@pytest.mark.parametrize("text", [
    "", "hello", "MOR1", "MOR1|" + H.upper(), "mor1|" + H, "MOR1|" + H + "|X", "MOR1|" + H + "|B0",
    "MOR1|SUPERSEDE|" + H + "|" + H, "MOR1|SUPERSEDE|" + H, "MOR1|" + H[:-1], "MOR2|" + H,
    "MOR1|" + H + "|S|extra", "MOR1| " + H, "MOR1|" + H.replace("a", "\u0430", 1),
])
def test_foreign(text):
    assert memo.parse(text).kind == "foreign"


def test_zip302_non_text_and_padding():
    assert memo.parse(b"\xf6" + b"\x00" * 511).kind == "foreign"
    assert memo.parse(memo.seal_memo(H).encode() + b"\x00" * 100).kind == "file"


def test_builders_validate():
    with pytest.raises(memo.MemoError):
        memo.seal_memo("xyz")
    with pytest.raises(memo.MemoError):
        memo.supersede_memo(H, H)
    with pytest.raises(memo.MemoError):
        memo.batch_memo(H, 0)
