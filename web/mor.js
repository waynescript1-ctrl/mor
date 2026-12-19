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
    const r = { commitment, found: false, first: null, hits: [], pending: [], supersededBy: [], replaces: [] };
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
    }
    const key = (s) => (s.height === null || s.height === undefined ? Infinity : s.height);
    for (const l of [r.hits, r.pending, r.supersededBy, r.replaces]) l.sort((a, b) => key(a) - key(b) || (a.txid < b.txid ? -1 : 1));
    r.found = r.hits.length > 0;
    r.first = r.hits[0] || null;
    r.version = r.first ? versions(r.first, target, seals) : null;
    return r;
  }

  /** Same as mor/verify.py versions(): version number and neighbours, from the seal list alone. */
  function versions(first, target, seals) {
    const parsed = seals.map((s) => ({ s, m: parseMemo(s.memo) }));
    const byTx = new Map(parsed.map((p) => [p.s.txid, p]));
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

  const Mor = { viewingKeyProblem, keyFingerprint, commit, rootFromPath, parseMemo, find, check, checkProof, toHex, fromHex };
  if (typeof module !== "undefined" && module.exports) module.exports = Mor;
  else root.Mor = Mor;
})(typeof globalThis !== "undefined" ? globalThis : this);
