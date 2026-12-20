/* mor checker core: the same rules as mor/hashing.py, mor/memo.py and mor/verify.py, in the browser.
 * Runs in a page (window.Mor) and in Node 20+ (module.exports) so tests compare it with the Python code.
 * Uses only crypto.subtle.digest: the file never leaves the device. */
(function (root) {
  "use strict";
  const subtle = (root.crypto || (typeof require === "function" ? require("crypto").webcrypto : null)).subtle;
  const HEX64 = /^[0-9a-f]{64}$/;

  function toHex(buf) {
    return Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
  }
  function fromHex(hex) {
    const out = new Uint8Array(hex.length / 2);
    for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.substr(i * 2, 2), 16);
    return out;
  }
  function concat(...parts) {
    const n = parts.reduce((s, p) => s + p.length, 0);
    const out = new Uint8Array(n);
    let o = 0;
    for (const p of parts) { out.set(p, o); o += p.length; }
    return out;
  }
  async function sha256(bytes) {
    return new Uint8Array(await subtle.digest("SHA-256", bytes));
  }

  function normSalt(salt) {
    const s = String(salt || "").trim().toLowerCase();
    if (!s) return null;
    if (!HEX64.test(s)) throw new Error("salt must be 64 hex characters");
    return s;
  }

  /** sha256(file) or sha256(salt || file), hex. */
  async function commit(fileBytes, salt) {
    const s = normSalt(salt);
    const data = s ? concat(fromHex(s), new Uint8Array(fileBytes)) : new Uint8Array(fileBytes);
    return toHex(await sha256(data));
  }

  /** RFC 9162 2.1.3.2: root from a leaf commitment and its inclusion path; null if malformed. */
  async function rootFromPath(commitment, index, size, path) {
    if (!(index >= 0 && index < size)) return null;
    let fn = index, sn = size - 1;
    let r = await sha256(concat(new Uint8Array([0]), fromHex(commitment)));
    for (const pHex of path) {
      const p = fromHex(pHex);
      if (sn === 0) return null;
      if ((fn & 1) || fn === sn) {
        r = await sha256(concat(new Uint8Array([1]), p, r));
        if (!(fn & 1)) {
          while (!(fn & 1) && fn !== 0) { fn >>= 1; sn >>= 1; }
        }
      } else {
        r = await sha256(concat(new Uint8Array([1]), r, p));
      }
      fn >>= 1; sn >>= 1;
    }
    return sn === 0 ? toHex(r) : null;
  }

  /** Same strict grammar as mor/memo.py parse(). */
  function parseMemo(text) {
    const t = String(text || "").replace(/\0+$/, "").trim();
    const foreign = { kind: "foreign" };
    if (!/^[\x00-\x7f]*$/.test(t)) return foreign;
    const f = t.split("|");
    if (f.length < 2 || f[0] !== "MOR1") return foreign;
    if (f[1] === "SUPERSEDE") {
      if (f.length === 4 && HEX64.test(f[2]) && HEX64.test(f[3]) && f[2] !== f[3])
        return { kind: "supersede", old: f[2], digest: f[3] };
      return foreign;
    }
    if (f[1] === "REVOKE") {
      const REASON = /^[a-z0-9][a-z0-9-]{0,31}$/;
      if ((f.length === 3 || f.length === 4) && HEX64.test(f[2]) && (f.length === 3 || REASON.test(f[3])))
        return { kind: "revoke", digest: f[2], reason: f.length === 4 ? f[3] : "" };
      return foreign;
    }
    if (!HEX64.test(f[1])) return foreign;
    let prev = "";
    if (f.length >= 3) {
      const pm = /^R([0-9a-f]{64})$/.exec(f[f.length - 1]);
      if (pm) { prev = pm[1]; f.pop(); }
    }
    if (f.length === 2) return { kind: "file", digest: f[1], prev };
    if (f.length === 3) {
      if (f[2] === "S") return { kind: "salted", digest: f[1], prev };
      const m = /^B([1-9][0-9]{0,6})$/.exec(f[2]);
      if (m) return { kind: "batch", digest: f[1], leaves: parseInt(m[1], 10), prev };
    }
    return foreign;
  }

  /** Look a commitment (or a batch root of a given size) up in an exported seal list (mor-seals/1). */
  function find(seals, commitment, batchRoot, batchSize) {
    const target = batchRoot || commitment;
    const r = { commitment, found: false, first: null, hits: [], pending: [], supersededBy: [], replaces: [], revokedBy: [], revokePending: [] };
    for (const s of seals) {
      const m = parseMemo(s.memo);
      const mined = s.height !== null && s.height !== undefined;
      if (batchRoot) {
        if (m.kind === "batch" && m.digest === batchRoot && m.leaves === batchSize) (mined ? r.hits : r.pending).push(s);
      } else if ((m.kind === "file" || m.kind === "salted") && m.digest === target) {
        (mined ? r.hits : r.pending).push(s);
      }
      if (m.kind === "supersede") {
        if (m.old === target) r.supersededBy.push({ ...s, newDigest: m.digest });
        else if (m.digest === target) { r.replaces.push({ ...s, oldDigest: m.old }); (mined ? r.hits : r.pending).push(s); }
      }
      if (m.kind === "revoke" && (m.digest === commitment || m.digest === target)) (mined ? r.revokedBy : r.revokePending).push({ ...s, reason: m.reason });
    }
    const key = (s) => (s.height === null || s.height === undefined ? Infinity : s.height);
    for (const l of [r.hits, r.pending, r.supersededBy, r.replaces, r.revokedBy, r.revokePending]) l.sort((a, b) => key(a) - key(b) || (a.txid < b.txid ? -1 : 1));
    r.found = r.hits.length > 0;
    r.first = r.hits[0] || null;
    // as in mor/verify.py: a revocation mined before the first seal does not count
    r.revokedBy = r.revokedBy.filter((x) => r.first && x.height >= r.first.height);
    r.version = r.first ? versions(r.first, target, seals) : null;
    return r;
  }

  /** Same as mor/verify.py versions(): version number and neighbours, from the seal list alone. */
  function versions(first, target, seals) {
    const parsed = seals.map((s) => ({ s, m: parseMemo(s.memo) }));
    // one transaction can carry several memos (batch-send); only a seal memo may name a predecessor
    const byTx = new Map();
    for (const p of parsed) if (p.m.kind !== "foreign" && !byTx.has(p.s.txid)) byTx.set(p.s.txid, p);
    const start = parsed.find((p) => p.s.txid === first.txid && p.m.kind !== "foreign" && p.m.digest === target);
    if (start) byTx.set(first.txid, start);
    const mined = (p) => p.s.height !== null && p.s.height !== undefined;
    const link = (p) => ({ txid: p.s.txid, height: p.s.height === undefined ? null : p.s.height, digest: p.m.digest, kind: p.m.kind });
    const earliestByDigest = (d) => {
      const c = parsed.filter((p) => ["file", "salted", "batch", "supersede"].includes(p.m.kind) && p.m.digest === d && mined(p));
      c.sort((a, b) => a.s.height - b.s.height || (a.s.txid < b.s.txid ? -1 : 1));
      return c[0] || null;
    };
    let number = 1, unknown = false, curTx = first.txid, curDigest = target;
    const back = [], seen = new Set([first.txid]);
    for (;;) {
      const cur = byTx.get(curTx);
      let nxt = null;
      if (cur.m.kind !== "supersede" && cur.m.prev) {
        if (seen.has(cur.m.prev)) break;
        number++;
        if (!byTx.has(cur.m.prev)) { back.push({ txid: cur.m.prev, height: null, digest: null, kind: "unknown" }); unknown = true; break; }
        nxt = byTx.get(cur.m.prev);
      } else {
        let old = cur.m.kind === "supersede" ? cur.m.old : "";
        if (!old) { const sup = parsed.find((p) => p.m.kind === "supersede" && p.m.digest === curDigest); old = sup ? sup.m.old : ""; }
        if (!old) break;
        number++;
        nxt = earliestByDigest(old);
        if (!nxt || seen.has(nxt.s.txid)) { back.push({ txid: null, height: null, digest: old, kind: "unknown" }); unknown = true; break; }
      }
      back.push(link(nxt));
      seen.add(nxt.s.txid);
      curTx = nxt.s.txid; curDigest = nxt.m.digest;
    }
    const forward = parsed.filter((p) => p.s.txid !== first.txid && (p.m.prev === first.txid || (p.m.kind === "supersede" && p.m.old === target))).map(link);
    forward.sort((a, b) => (a.height === null) - (b.height === null) || (a.height || 0) - (b.height || 0) || (a.txid < b.txid ? -1 : 1));
    return { number, predecessor_unknown: unknown, replaces: back, replaced_by: forward, superseded: forward.some((f) => f.height !== null) };
  }

  /** Same rules as mor/verify.py parse_viewing_key: null if fine, else why the text must not be used. */
  function viewingKeyProblem(text) {
    const t = String(text || "").trim();
    const key = t.split(/\s+/)[0] || "";
    if (/^(uview|uviewtest|uviewregtest|uviewmock)1[0-9a-z]{20,}$/.test(key)) return null;
    if (/\b(secret-extended-key|uskey|zxview)|(?:\b[a-z]{3,8}\s+){11,}/.test(t)) return "spending";
    return "format";
  }

  /** First 16 hex of sha256(key): the same short name mor export writes as viewing_key_sha256. */
  async function keyFingerprint(text) {
    const key = String(text || "").trim().split(/\s+/)[0];
    return toHex(await sha256(new TextEncoder().encode(key))).slice(0, 16);
  }

  /** Same as mor/verify.py check_proof: the proof's memo (what the chain holds) must name its root and size. */
  function memoBinds(proof, root) {
    if (proof.memo === undefined || proof.memo === null) return true;
    const m = parseMemo(proof.memo);
    return m.kind === "batch" && m.digest === root && m.leaves === proof.size;
  }

  /** File + batch proof alone, no seal list: is this exact file a leaf of the proof's batch root?
   * proof.sealed (tx, height, time) is what the proof's maker recorded; it is reported as a claim,
   * to be confirmed against a seal list or a watch-only wallet. */
  async function checkProof(fileBytes, proof, salt) {
    if (!proof || proof.format !== "mor-proof/1") throw new Error("not a mor batch proof (mor-proof/1)");
    const c = await commit(fileBytes, normSalt(salt) || proof.salt || null);
    const out = { commitment: c, inBatch: false, root: null, index: proof.index, size: proof.size, claimed: null };
    if (proof.commitment !== c) return out;
    const root = await rootFromPath(c, proof.index, proof.size, proof.path || []);
    if (!root || root !== proof.root || !memoBinds(proof, root)) return out;
    out.inBatch = true;
    out.root = root;
    const s = proof.sealed;
    if (s && typeof s.txid === "string") out.claimed = { txid: s.txid, height: s.height, time: s.time, network: s.network };
    return out;
  }

  /** Full check: file bytes (+salt) (+batch proof) against a seal list. */
  async function check(fileBytes, sealList, opts) {
    opts = opts || {};
    if (!sealList || sealList.format !== "mor-seals/1" || !Array.isArray(sealList.seals))
      throw new Error("not a mor seal list (mor-seals/1)");
    const proof = opts.proof || null;
    const salt = normSalt(opts.salt) || (proof && proof.salt) || null;
    const c = await commit(fileBytes, salt);
    if (proof) {
      if (proof.commitment !== c) return { commitment: c, found: false, proofMismatch: true, hits: [], pending: [], supersededBy: [], replaces: [] };
      const root = await rootFromPath(c, proof.index, proof.size, proof.path);
      if (!root || root !== proof.root || !memoBinds(proof, root)) return { commitment: c, found: false, proofMismatch: true, hits: [], pending: [], supersededBy: [], replaces: [] };
      const r = find(sealList.seals, c, root, proof.size);
      r.batch = { root, index: proof.index, size: proof.size };
      return r;
    }
    return find(sealList.seals, c);
  }

  /** base64 -> bytes (the bundled example documents are stored this way to keep their bytes exact). */
  function fromB64(s) {
    const bin = atob(String(s));
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  /** A copy of bytes with the first occurrence of `find` replaced by `replace` (same length, ASCII).
   * Used by the page's "changed copy" button: the change happens in memory only. */
  function tamper(bytes, find, replace) {
    const enc = new TextEncoder();
    const f = enc.encode(find), r = enc.encode(replace);
    if (f.length !== r.length || f.length === 0) throw new Error("tamper: find and replace must have the same length");
    const b = new Uint8Array(bytes);
    outer: for (let i = 0; i + f.length <= b.length; i++) {
      for (let j = 0; j < f.length; j++) if (b[i + j] !== f[j]) continue outer;
      const out = new Uint8Array(b);
      out.set(r, i);
      return out;
    }
    throw new Error("tamper: text not found in the document");
  }

  /** First line where two byte strings differ: {line (1-based), before, after}; null if equal. */
  function changedLine(a, b) {
    a = new Uint8Array(a); b = new Uint8Array(b);
    let i = 0;
    while (i < a.length && i < b.length && a[i] === b[i]) i++;
    if (i === a.length && i === b.length) return null;
    let start = i;
    while (start > 0 && a[start - 1] !== 10) start--;
    let line = 1;
    for (let k = 0; k < start; k++) if (a[k] === 10) line++;
    const dec = new TextDecoder();
    const lineAt = (x) => { let e = start; while (e < x.length && x[e] !== 10) e++; return dec.decode(x.subarray(start, e)).replace(/\r$/, ""); };
    return { line, before: lineAt(a), after: lineAt(b) };
  }

  /** Every step of a batch-proof check, for showing a person why it passes or fails:
   * the file's leaf vs the proof's leaf, and the root recomputed from the file vs the sealed root. */
  async function explainProof(fileBytes, proof) {
    if (!proof || proof.format !== "mor-proof/1") throw new Error("not a mor batch proof (mor-proof/1)");
    const leaf = await commit(fileBytes, proof.salt || null);
    const root = await rootFromPath(leaf, proof.index, proof.size, proof.path || []);
    const leafOk = leaf === proof.commitment;
    const rootOk = root !== null && root === proof.root && memoBinds(proof, root);
    return { leaf, expectedLeaf: proof.commitment, leafOk, root, expectedRoot: proof.root, rootOk,
             index: proof.index, size: proof.size, inBatch: leafOk && rootOk };
  }

  /** One verification of a document + batch proof + seal list, every step with its own verdict, so a page can
   * say in plain words why something passed or failed. The page's buttons and all "try to cheat" cases go
   * through this one function. orgFingerprint: 16-hex fingerprint of the organization's published UFVK.
   * Steps: leaf (document hash = proof leaf), root (leaf + path = proof root, memo names it), sealed (that root
   * and size are a mined batch memo in the seal list), claim (the tx and block the proof states are that seal),
   * who (the seal list was exported with the organization's key). */
  async function verifyExample(fileBytes, proof, sealList, orgFingerprint) {
    const e = await explainProof(fileBytes, proof);
    const steps = [];
    steps.push({ id: "leaf", status: e.leafOk ? "pass" : "fail", expected: e.expectedLeaf, got: e.leaf, index: e.index, size: e.size });
    steps.push({ id: "root", status: e.rootOk ? "pass" : "fail", expected: e.expectedRoot, got: e.root });
    let hit = null;
    if (!e.rootOk) steps.push({ id: "sealed", status: "skip" });
    else {
      const f = find((sealList && sealList.seals) || [], e.leaf, e.root, proof.size);
      hit = f.first;
      steps.push({ id: "sealed", status: hit ? "pass" : "fail", root: e.root, size: proof.size,
                   height: hit ? hit.height : null, txid: hit ? hit.txid : null });
    }
    const c = proof.sealed;
    if (!hit) steps.push({ id: "claim", status: "skip" });
    else if (!c || typeof c.txid !== "string") steps.push({ id: "claim", status: "skip" });
    else steps.push({ id: "claim", status: c.txid === hit.txid && c.height === hit.height ? "pass" : "fail",
                      claimedTx: c.txid, claimedHeight: c.height, txid: hit.txid, height: hit.height });
    const listFp = sealList && sealList.viewing_key_sha256;
    steps.push({ id: "who", status: !orgFingerprint || !listFp ? "skip" : listFp === orgFingerprint ? "pass" : "fail",
                 expected: orgFingerprint || null, got: listFp || null });
    const failed = steps.find((s) => s.status === "fail");
    return { ok: !failed && !!hit, failed: failed ? failed.id : null, steps, leaf: e.leaf, root: e.root, hit };
  }

  /** The "try to cheat" cases, built from a real document, its proof and the seal list it was checked with.
   * Each returns {id, bytes, proof, seals, expectFail}: what verifyExample must reject, and at which step. */
  async function cheats(bytes, proof, sealList, changedBytes) {
    const clone = (x) => JSON.parse(JSON.stringify(x));
    const out = [];
    // 1. one character of the document changed (the first digit is bumped)
    let changed = changedBytes ? new Uint8Array(changedBytes) : null;
    if (!changed) {
      const b = new Uint8Array(bytes);
      const at = b.findIndex((x) => x >= 48 && x <= 57);
      changed = new Uint8Array(b); changed[at] = changed[at] === 57 ? 48 : changed[at] + 1;
    }
    out.push({ id: "changed", bytes: changed, proof, seals: sealList, expectFail: "leaf" });
    // 2. a proof into another batch: the document really is a leaf of it, but that root was never sealed
    const sib = toHex(await sha256(new TextEncoder().encode("a document that was never sealed")));
    const foreign = clone(proof);
    foreign.index = 0; foreign.size = 2; foreign.path = [sib];
    foreign.root = await rootFromPath(proof.commitment, 0, 2, [sib]);
    foreign.memo = `MOR1|${foreign.root}|B2`;
    out.push({ id: "foreignRoot", bytes, proof: foreign, seals: sealList, expectFail: "sealed" });
    // 3. right document and root, but the proof claims another transaction and block
    const other = sealList.seals.find((s) => s.txid !== (proof.sealed && proof.sealed.txid) && s.height !== null);
    const wrongClaim = clone(proof);
    wrongClaim.sealed = { ...wrongClaim.sealed, txid: other.txid, height: other.height, time: other.time };
    wrongClaim.txid = other.txid;
    out.push({ id: "wrongClaim", bytes, proof: wrongClaim, seals: sealList, expectFail: "claim" });
    // 4. the leaf presented at another position of the batch
    const moved = clone(proof);
    moved.index = (proof.index + 1) % proof.size;
    out.push({ id: "indexSwap", bytes, proof: moved, seals: sealList, expectFail: "root" });
    // 5. the same seals, but in a list exported by a wallet that is not the organization's
    const strange = clone(sealList);
    strange.viewing_key_sha256 = await keyFingerprint("uviewtest1" + "anotherwalletnotpublishedbytheorganization".repeat(2));
    out.push({ id: "otherWallet", bytes, proof, seals: strange, expectFail: "who" });
    return out;
  }

  /* --- certificate mode: a document + the seal it names, checked against an issuer's seal list -------------- */

  /** RFC 9162 Merkle tree head over leaf commitments (hex), same as mor/hashing.py merkle_root. */
  async function merkleRoot(commitments) {
    const mth = async (ls) => {
      if (ls.length === 1) return sha256(concat(new Uint8Array([0]), fromHex(ls[0])));
      let k = 1;
      while (k * 2 < ls.length) k *= 2;
      return sha256(concat(new Uint8Array([1]), await mth(ls.slice(0, k)), await mth(ls.slice(k))));
    };
    if (!Array.isArray(commitments) || commitments.length === 0 || !commitments.every((c) => HEX64.test(c))) return null;
    return toHex(await mth(commitments));
  }

  /** What a person pastes to name a seal: a 64-hex txid, its first 8+ hex characters (with or without "…"),
   * a zreceipt ("zrcpt1" + base64 JSON), or a JSON object with a "txid" field (a .verified.json).
   * knownTxids resolves a short prefix; it must match exactly one. Returns {txid, via} or {error}. */
  function parseSealRef(text, knownTxids) {
    const t = String(text || "").trim();
    if (!t) return { error: "empty" };
    const known = knownTxids || [];
    let txid = null, via = null, network = null;
    if (/^zrcpt1/i.test(t)) {
      try {
        const b64 = t.slice(6).replace(/\s+/g, "").replace(/-/g, "+").replace(/_/g, "/");
        const j = JSON.parse(new TextDecoder().decode(fromB64(b64 + "===".slice((b64.length + 3) % 4))));
        txid = String(j.txid || "").toLowerCase(); via = "receipt"; network = j.net || null;
      } catch { return { error: "receipt" }; }
    } else if (t.startsWith("{")) {
      try { txid = String(JSON.parse(t).txid || "").toLowerCase(); via = "json"; } catch { return { error: "json" }; }
    } else {
      const h = t.toLowerCase().replace(/(…|\.\.\.)$/, "");
      if (HEX64.test(h)) { txid = h; via = "txid"; }
      else if (/^[0-9a-f]{8,63}$/.test(h)) {
        const m = known.filter((k) => k.startsWith(h));
        if (m.length !== 1) return { error: m.length ? "ambiguous" : "unknownPrefix" };
        txid = m[0]; via = "prefix";
      } else return { error: "format" };
    }
    if (!HEX64.test(txid)) return { error: "format" };
    return { txid, via, network };
  }

  /** Certificate check. candidates: byte arrays of the same document (a pasted text may come with or without
   * its last line break; the first that matches counts). ref: what parseSealRef returned. opts: {proof, salt}.
   * registry: {seals: a mor-seals/1 list of the issuer's wallet, batches: {txid: {leaves: [commitments]}}}.
   * The seal's memo comes only from the issuer's seal list, never from the proof or the receipt.
   * Returns {valid, reason, seal, issuer, commitment, index, size, root}. Reasons for NOT IN BATCH:
   * unknownSeal, notMined, needSalt, leaf (this document is no leaf: changed, wrong salt or another
   * document's proof), otherBatch (the proof leads to another root), badProof. */
  async function verifyCertificate(candidates, ref, opts, registry) {
    opts = opts || {};
    const list = (registry && registry.seals) || {};
    const issuer = list.viewing_key_sha256 || null;
    const seal = (list.seals || []).find((s) => ref && s.txid === ref.txid) || null;
    const out = { valid: false, reason: null, seal, issuer, commitment: null, index: null, size: null, root: null };
    if (!seal) { out.reason = "unknownSeal"; return out; }
    if (seal.height === null || seal.height === undefined) { out.reason = "notMined"; return out; }
    const m = parseMemo(seal.memo);
    const proof = opts.proof || null;
    if (proof && proof.format !== "mor-proof/1") { out.reason = "badProof"; return out; }
    let salt;
    try { salt = normSalt(opts.salt) || (proof && proof.salt) || null; } catch { out.reason = "badSalt"; return out; }
    const known = registry.batches && registry.batches[seal.txid];
    for (const bytes of candidates) {
      const c = await commit(bytes, salt);
      out.commitment = c;
      if (m.kind === "batch") {
        out.size = m.leaves;
        if (proof) {
          if (c !== proof.commitment) { out.reason = "leaf"; continue; }
          const root = await rootFromPath(c, proof.index, proof.size, proof.path || []);
          out.root = root;
          if (root && root === m.digest && proof.size === m.leaves) {
            Object.assign(out, { valid: true, reason: null, index: proof.index });
            return out;
          }
          out.reason = "otherBatch";
          return out;
        }
        if (!known || (known.salted && !salt)) { out.reason = "needSalt"; return out; }
        const root = await merkleRoot(known.leaves);
        if (root !== m.digest || known.leaves.length !== m.leaves) { out.reason = "otherBatch"; return out; }
        const i = known.leaves.indexOf(c);
        if (i >= 0) { Object.assign(out, { valid: true, reason: null, index: i, root }); return out; }
        out.reason = "leaf";
      } else if (m.kind === "file" || m.kind === "salted") {
        if (m.kind === "salted" && !salt) { out.reason = "needSalt"; return out; }
        if (c === m.digest) { Object.assign(out, { valid: true, reason: null, root: c }); return out; }
        out.reason = "leaf";
      } else { out.reason = "unknownSeal"; return out; }
    }
    return out;
  }

  /* --- optional live check against a public block explorer (only on a click; see app.js) -------------------
   * The only host the page may contact (the CSP's connect-src names it, nothing else). It answers JSON with
   * Access-Control-Allow-Origin: *, so a static page can read it. Same rules as mor/explorer.py. */
  const EXPLORER_API = { test: "https://api.testnet.cipherscan.app" };

  /** Does the transaction exist on the chain, mined, at the height the proof or seal list states?
   * What it proves: a transaction with this id is in the canonical chain in block `height` (and the block
   * lists it). What it cannot prove: what the memo says (it is encrypted; only the viewing key reads it), so a
   * matching root still rests on the seal list or on `mor verify --ufvk-file`. fetchFn(url) -> Response-like
   * {ok, status, json()}; injected so tests run without a network. Steps: tx, mined, height, block. */
  async function chainCheck(txid, height, network, fetchFn) {
    const base = EXPLORER_API[network];
    if (!base) return { ok: false, status: "unsupported", network, steps: [] };
    if (!HEX64.test(String(txid)) || !Number.isInteger(height) || height <= 0)
      return { ok: false, status: "badInput", steps: [] };
    const steps = [];
    const out = { ok: false, status: "fail", explorer: base, txid, height, steps, confirmations: null, blockTime: null };
    const get = async (path) => {
      const r = await fetchFn(base + path);
      let body = null;
      try { body = await r.json(); } catch { body = null; }
      return { status: r.status, ok: r.ok, body };
    };
    let tx, block;
    try {
      tx = await get(`/api/tx/${txid}`);
      if (tx.status === 404) {
        steps.push({ id: "tx", status: "fail" });
        return out;
      }
      if (!tx.ok || !tx.body || tx.body.txid !== txid) throw new Error(`explorer answered HTTP ${tx.status}`);
      steps.push({ id: "tx", status: "pass" });
      const b = tx.body;
      const got = b.blockHeight === null || b.blockHeight === undefined ? null : Number(b.blockHeight);
      const mined = got !== null && b.status !== "pending" && b.isCanonical !== false;
      steps.push({ id: "mined", status: mined ? "pass" : "fail", confirmations: b.confirmations ?? null });
      if (!mined) return out;
      out.confirmations = b.confirmations ?? null;
      out.blockTime = b.blockTime ? new Date(Number(b.blockTime) * 1000).toISOString().replace(".000Z", "Z") : null;
      steps.push({ id: "height", status: got === height ? "pass" : "fail", got, expected: height });
      if (got !== height) return out;
      block = await get(`/api/block/${height}`);
      if (!block.ok || !block.body) throw new Error(`explorer answered HTTP ${block.status} for the block`);
      const bb = block.body;
      const listed = Array.isArray(bb.transactions) ? bb.transactions.map((x) => (typeof x === "string" ? x : x && x.txid)) : null;
      const complete = listed && (bb.transaction_count === undefined || Number(bb.transaction_count) === listed.length);
      const hashOk = bb.hash === b.blockHash && Number(bb.height) === height;
      const inBlock = listed ? listed.includes(txid) : null;
      const blockOk = hashOk && (inBlock !== false || !complete);  // a full tx list must contain it
      steps.push({ id: "block", status: blockOk ? "pass" : "fail", hash: bb.hash || null, listed: inBlock });
      out.ok = blockOk;
      out.status = blockOk ? "match" : "fail";
      return out;
    } catch (e) {
      return { ok: false, status: "error", explorer: base, error: String((e && e.message) || e), steps };
    }
  }

  const Mor = { viewingKeyProblem, keyFingerprint, commit, rootFromPath, parseMemo, find, check, checkProof, toHex, fromHex,
                fromB64, tamper, changedLine, explainProof, verifyExample, cheats, chainCheck, EXPLORER_API,
                merkleRoot, parseSealRef, verifyCertificate };
  if (typeof module !== "undefined" && module.exports) module.exports = Mor;
  else root.Mor = Mor;
})(typeof globalThis !== "undefined" ? globalThis : this);
