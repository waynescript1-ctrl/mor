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
    if (f.length === 2) return { kind: "file", digest: f[1] };
    if (f.length === 3) {
      if (f[2] === "S") return { kind: "salted", digest: f[1] };
      const m = /^B([1-9][0-9]{0,6})$/.exec(f[2]);
      if (m) return { kind: "batch", digest: f[1], leaves: parseInt(m[1], 10) };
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
    return r;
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

  const Mor = { commit, rootFromPath, parseMemo, find, check, checkProof, toHex, fromHex };
  if (typeof module !== "undefined" && module.exports) module.exports = Mor;
  else root.Mor = Mor;
})(typeof globalThis !== "undefined" ? globalThis : this);
