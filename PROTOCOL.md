# MOR1 protocol

This is the whole format, enough to write a second implementation. The reference code is `mor/memo.py`,
`mor/hashing.py` and `mor/verify.py`; the browser code `web/mor.js` implements the same rules. Test vectors
are in [`tests/vectors/`](tests/vectors/vectors.json) and are reproduced exactly by `tests/test_vectors.py`
(Python and Node).

## 1. Commitments

| Kind | Commitment |
|---|---|
| plain | `sha256(file bytes)` |
| salted | `sha256(salt \|\| file bytes)`, where `salt` is exactly 32 raw bytes (written as 64 hex characters), chosen at random by the owner |

All digests are written as 64 lower-case hex characters. The salt never goes on chain; the owner gives it
only to the person who should check that one file.

## 2. The memo, byte by byte

A seal is a shielded Zcash transaction from the sealer's wallet to its own address (Orchard receiver) with an
ASCII memo. Fields are separated by `|` (0x7C). Nothing else is allowed: no spaces, no case folding.

```
MOR1|<64 hex>                          file seal       (plain commitment)
MOR1|<64 hex>|S                        salted seal     (salted commitment)
MOR1|<64 hex>|B<n>                     batch seal      (Merkle root of n leaf commitments; n = 1..9999999, no leading zero)
MOR1|SUPERSEDE|<64 hex old>|<64 hex new>   the sealer says "new replaces old" (old != new)
```

The first three may carry a last field `|R<64 hex txid>`: the seal names the earlier seal transaction it
replaces (a version chain). `SUPERSEDE` takes no `R` field.

Example (from [`tests/vectors/vectors.json`](tests/vectors/vectors.json)):

```
MOR1|b6a98d9ce9a2d9149288fa3df42d377c3e42737afdcdaf714e33c0a100b51060
```
is `4D 4F 52 31 7C` (`MOR1|`) followed by 64 ASCII hex characters: 69 bytes in all. The longest legal memo
(batch with `R`) is `4 + 1 + 64 + 1 + 8 + 1 + 65` = 144 bytes, far below the 512-byte memo field.

Reading a memo (ZIP 302): the 512 bytes are text only if the first byte is below `0xF5`; trailing `0x00`
bytes are dropped; the rest is UTF-8. Parsing rules, in this order:

1. not ASCII, longer than 512 bytes, or the first field is not exactly `MOR1`: **foreign** (ignored);
2. second field `SUPERSEDE`: exactly 4 fields, both digests 64 lower-case hex and different, else foreign;
3. otherwise the second field must be 64 lower-case hex, else foreign;
4. if there are 3 or more fields and the last is `R` + 64 lower-case hex, it is the `prev` txid and is removed;
5. what is left: 2 fields = file; 3 fields with `S` = salted; 3 fields with `B<n>` (`[1-9][0-9]{0,6}`) = batch;
   anything else = foreign.

Parsing never fails: unknown memos are foreign. Foreign memos are never reported and never leave the wallet
(`export` drops them).

## 3. Merkle tree (batch)

RFC 6962 / RFC 9162 section 2.1, over the file commitments as 32-byte values, in the order of the batch
manifest (files sorted by their relative path, POSIX separators):

```
leaf(c)      = sha256(0x00 || c)
node(l, r)   = sha256(0x01 || l || r)
MTH([c])     = leaf(c)
MTH(D[0:n])  = node(MTH(D[0:k]), MTH(D[k:n]))     k = the largest power of two strictly below n
```

No leaf is duplicated to fill a level. The one-byte prefixes are the domain separation: an inner node can
never be read as a leaf, so a document whose commitment equals an inner node value cannot pose as a
sub-tree (`tests/test_hashing.py::test_leaf_is_not_a_node`; vector `domain_separation`). The memo's `B<n>`
binds the leaf count, so a proof cannot claim another tree size.

Inclusion path: the list of sibling hashes from the leaf up, in RFC 9162 section 2.1.3 order. Recomputing:
start with `leaf(c)`, and for each sibling `p` combine as `node(p, r)` or `node(r, p)` according to the bits
of the index and the last index, exactly as in `hashing.root_from_path`. A path that is too long or too
short, or an index outside `0..n-1`, is rejected.

## 4. Proof file (`*.mor-proof.json`, `format: "mor-proof/1"`)

One file per document; it holds nothing about the other documents.

| Field | Type | Meaning |
|---|---|---|
| `format` | string | `"mor-proof/1"` |
| `file` | string | the document's name |
| `commitment` | 64 hex | the leaf commitment (salted when the batch is salted) |
| `salt` | 64 hex or null | this document's salt |
| `index` | int | leaf position, 0-based |
| `size` | int | number of leaves |
| `path` | list of 64 hex | sibling hashes |
| `root` | 64 hex | the Merkle root |
| `memo` | string | the on-chain memo, `MOR1\|<root>\|B<size>` |
| `txid` | string or null | seal transaction, as known when the proof was made |
| `sealed` | object, optional | `{txid, height, time, network}`: where the root was found mined. This is the proof maker's claim until a seal list or a viewing key confirms it |

A proof checks (`verify.check_proof`) when: `commitment` equals the commitment recomputed from the file and
salt; the path rebuilds exactly `root`; and, if `memo` is present, it parses as a batch whose digest is
`root` and whose leaf count is `size`.

Other files: the receipt `*.mor.json` (`mor-receipt/1`: `file, size, commitment, salted, salt, memo, txid,
replaces, chain, network, sent_at`); the batch manifest `*.mor-batch.json` (`mor-batch/1`: `size, root,
salted, memo, replaces, files[{name, commitment, salt}], txid, chain`; it holds the salts, keep it private);
and the seal list `seals.json` (`mor-seals/1`: `network`, `viewing_key_sha256` = first 16 hex of the key's
sha256, `seals[{txid, height, time, confirmations, kind, digest, old, leaves, prev, memo}]`, only `MOR1`
memos).

## 5. Salted seals

A salt keeps the on-chain hash useless to someone who only guesses the content: the holder of the viewing
key sees `sha256(salt || file)` and cannot test a guess without the salt. In a salted batch every file has its
own salt, so a proof (which carries one salt and the sibling hashes) lets nobody test a neighbouring
document. In an unsalted batch the siblings are plain hashes of the other documents, so a guess about a
neighbour can be confirmed (README, "Project Limitations").

## 6. Versions

`seal FILE --replaces TXID` (also `batch`) appends `|R<txid>` naming the earlier seal. `SUPERSEDE` memos
link two commitments without a transaction reference. Verification reads only the sealer's own memos:

* version number = 1 + the number of predecessors the chain declares, walking `R` links (and `SUPERSEDE old
  -> new` links) backwards; a cycle stops the walk; a predecessor not in the wallet's history is counted
  but listed as unknown, never invented;
* a version is marked **SUPERSEDED** only if a newer seal naming it is **mined**; it keeps its own proof
  ("existed no later than block H");
* nothing is deleted: both seals stay valid, and the earliest mined seal of a commitment is the one that counts.

## 7. Who sealed it, and which memos count

The chain gives memos through the sealer's Unified Full Viewing Key (UFVK; ZIP 316). A viewing key also
shows memos strangers sent to the address, and anyone can send any memo to a published address. A memo is
accepted as a seal only if its transaction has a `send` entry in the watch-only wallet, that is, the wallet
**spent** in it (`chain.outgoing_from_entries`); only the spending-key holder can create such a
transaction. A memo that only arrived is never a seal. Expired and conflicted transactions are dropped;
unmined ones are `PENDING`, not `SEALED`.

`mor who` adds: the document (or the batch root through its proof) is found among those spent-in memos; and
if the receipt or proof names a transaction, it must be one of the matching seals (`TRANSACTION MATCHES` /
`TRANSACTION DIFFERS`). The answer names the key by a 16-hex fingerprint; the key is never printed, and
spending keys and seed phrases are refused. This proves "the wallet behind this published key", not a legal
entity; where the key was published is the trust anchor.

## 8. Verification algorithm

1. Recompute the commitment from the file (and salt).
2. With a proof: rebuild the root and check the proof as in section 4; the thing to look up is then the
   batch memo `(root, size)`. Without a proof: look up the commitment.
3. List the sealer's spent-in memos (watch-only wallet, or a `seals.json` exported from one), parse them,
   find matches: `file`/`salted` with that digest, or `batch` with that root and size, or the new side of a
   `SUPERSEDE`.
4. Mined match: `SEALED`, "existed no later than the block of the earliest mined match"; only unmined:
   `PENDING`; none: `NOT FOUND`.

What a positive answer does not say: that the content is true, who wrote it, who owns it, or that the file
did not exist earlier. See [SECURITY.md](SECURITY.md).

## 9. Optional explorer check (no viewing key)

`chainCheck` in `web/mor.js` and `mor/explorer.py` (`python -m mor check-explorer`) take a seal's `txid` and
stated `height` (from a seal list or a proof's `sealed`) and ask the public CipherScan testnet API
(`https://api.testnet.cipherscan.app`): `GET /api/tx/<txid>` and `GET /api/block/<height>`. Steps, each pass or
fail, stopping at the first failure: `tx` (known; HTTP 404 fails), `mined` (`blockHeight` set, not `pending`, not
off the canonical chain), `height` (equals the stated height), `block` (its `hash` equals the transaction's
`blockHash` and, when the block lists all its transactions, the txid is among them). An unreachable explorer is
an `error`, never a verdict. A txid that is not 64 lower-case hex, or a network other than testnet, sends no
request. This confirms the transaction and its block, not the memo: a memo is encrypted and only the viewing key
(section 8) shows which commitment it carries.

## 10. Batch-send: the proof delivered in the sealing transaction (`MOR1P`)

`python -m mor batch-send DIR --to recipients.json` (`mor/batchsend.py`) builds the batch of section 3 and sends
ONE shielded transaction (one `z_sendmany`) with N+1 outputs: the batch seal `MOR1|<root>|B<n>` to the sealer's own
address, and to each recipient's unified address a proof memo:

```
MOR1P|<root, 64 hex>|<index>|<n>|<path>            full form
MOR1P|<root, 64 hex>|<index>|<n>|H<64 hex>         compact form
```

`index` is the leaf (0-based, no leading zero), `n` the batch size (`[1-9][0-9]{0,6}`, `index < n`). In the full
form `path` is the leaf's RFC 9162 audit path, each 32-byte sibling as 43 base64url characters without padding,
concatenated with no separator (empty for `n = 1`). The longest full memo, with 10 siblings (`n` up to 1024), is
511 bytes; a leaf whose path does not fit gets the compact form, `H` + sha256 of its siblings' raw bytes
concatenated in order, and the path travels in the recipient's `.mor-proof.json` (field `path`; the proof file
also carries the delivered memo as `proof_memo`). Anything else starting with `MOR1P` is ignored. Section 2's
parser reads every `MOR1P` memo as foreign, so a proof memo is never a seal and `export` never lists one.

The memo holds no file, name, salt or commitment, because the sealer's viewing key (UFVK) includes the outgoing
viewing key and shows every output the sealer sent: whoever holds the published key sees every proof memo. In a
salted batch the sibling hashes reveal nothing; the recipient gets their salt with their file.

Recipient's check (`mor verify FILE [--salt S] --inbox --seals LIST`, or `--memo TEXT --txid T` for a memo
copied from any wallet app):

1. read the memos this wallet **received** from others (`category == "receive"`, transactions the wallet did
   not spend in), keep the ones that parse as `MOR1P`;
2. `c` = the commitment of the file (section 1); for each memo, recompute the root from `c`, `index`, `n` and
   the path (full form) or the proof file's path whose hash equals `H` (compact form); a match is `IN BATCH`;
3. with `LIST` (a `mor-seals/1` list exported with the sealer's UFVK, which holds only the sealer's outgoing
   memos, section 7): `SEALED` only if the list has a batch seal with this root and `n` **in the same txid** the
   memo arrived in. Otherwise `NOT SEALED`: anyone can send a `MOR1P` memo for a root of their own.

The txid of the root is not in the memo (a memo cannot name its own transaction): it is the transaction the memo
arrived in. Fee: ZIP 317, 5000 zatoshi per logical action; the Orchard actions are max(spends, outputs), here
N recipients + the sealer's output + change, so N + 2 actions with one input note (25000 zatoshi for N = 3,
measured on testnet).
