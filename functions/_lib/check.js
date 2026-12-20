/* The online checker behind /api/check and /api/health (Cloudflare Pages Functions on mor-seal.pages.dev).
 *
 * It gives the verdict `python -m mor check-explorer` gives, from a server that is always on, so a person can
 * check a seal without installing anything or running a node:
 *   GET  /api/check?txid=<64 hex>[&height=N][&min_conf=N]        is this seal transaction mined at that height?
 *   GET  /api/check?sha256=<64 hex>   or   POST /api/check {"sha256": ..., "proof": {...}}
 *        is this document commitment in a published seal list, and is that seal on the chain?
 *   GET  /api/health                                              the testnet tip the explorer sees, and when
 * Add format=html (or open it in a browser) for a readable page instead of JSON.
 *
 * Same rules, step for step, as mor/explorer.py (check, apply_finality, describe) and Mor.chainCheck in
 * web/mor.js; tests/live_api_check.mjs runs this file and web/mor.js on the same recorded explorer answers.
 *
 * Source of chain data: the public CipherScan testnet API (https://api.testnet.cipherscan.app; no key,
 * 600 requests a minute per client): /api/tx/<txid>, /api/block/<height>, /api/blocks?limit=1.
 * What it proves: the transaction is in the canonical chain at that height, with N confirmations. What it
 * cannot prove: what the memo says. Memos are encrypted; the memo shown comes from the sealer's published
 * seal list (functions/_lib/seals.js), never from the chain. It also trusts the explorer's answer.
 * No keys, no storage: a document never reaches this server, only its sha256 (or salted commitment).
 */

import PUBLISHED from "./seals.js";

export const EXPLORER = "https://api.testnet.cipherscan.app";
export const MIN_CONF = 10;          // same default as `mor check-explorer --min-conf`
export const CACHE_MS = 45_000;      // explorer answers are reused for 45 s inside one server instance
export const TIMEOUT_MS = 8_000;     // per explorer request
const HEX64 = /^[0-9a-f]{64}$/;
const MAX_BODY = 64 * 1024;
const SITE = "https://mor-seal.pages.dev/";

/* --- explorer access: timeout + short cache ------------------------------------------------------------- */

const SHARED_CACHE = new Map();

/** fetch(url) -> Response-like {ok, status, json(), cached}: a timeout on every request, and 2xx/404 answers
 * kept for `ttl` ms (one block is ~75 s on testnet, so a 45 s old answer is at most one block behind). */
export function explorerFetch(rawFetch = globalThis.fetch, opts = {}) {
  const cache = opts.cache || SHARED_CACHE;
  const now = opts.now || Date.now;
  const ttl = opts.ttl ?? CACHE_MS;
  const timeout = opts.timeout ?? TIMEOUT_MS;
  const like = (status, body, cached) => ({ ok: status >= 200 && status < 300, status, cached, json: async () => body });
  return async (url) => {
    const hit = cache.get(url);
    if (hit && now() - hit.at < ttl) return like(hit.status, hit.body, true);
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), timeout);
    let status, body = null;
    try {
      const r = await rawFetch(url, { headers: { accept: "application/json", "user-agent": "mor-check" }, signal: ctl.signal });
      status = r.status;
      try { body = await r.json(); } catch { body = null; }
    } catch (e) {
      throw new Error(ctl.signal.aborted ? `the explorer did not answer within ${timeout / 1000} s`
                                         : `could not reach the explorer: ${(e && e.message) || e}`);
    } finally {
      clearTimeout(timer);
    }
    if ((status >= 200 && status < 300) || status === 404) {
      if (cache.size > 500) cache.clear();
      cache.set(url, { at: now(), status, body });
    }
    return like(status, body, false);
  };
}

/* --- the chain check: a port of Mor.chainCheck (web/mor.js) and mor/explorer.py check() --------------------- */

export async function chainCheck(txid, height, fetchFn) {
  const base = EXPLORER;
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
  try {
    const tx = await get(`/api/tx/${txid}`);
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
    const block = await get(`/api/block/${height}`);
    if (!block.ok || !block.body) throw new Error(`explorer answered HTTP ${block.status} for the block`);
    const bb = block.body;
    const listed = Array.isArray(bb.transactions) ? bb.transactions.map((x) => (typeof x === "string" ? x : x && x.txid)) : null;
    const complete = listed && (bb.transaction_count === undefined || Number(bb.transaction_count) === listed.length);
    const hashOk = bb.hash === b.blockHash && Number(bb.height) === height;
    const inBlock = listed ? listed.includes(txid) : null;
    const blockOk = hashOk && (inBlock !== false || !complete);
    steps.push({ id: "block", status: blockOk ? "pass" : "fail", hash: bb.hash || null, listed: inBlock });
    out.ok = blockOk;
    out.status = blockOk ? "match" : "fail";
    return out;
  } catch (e) {
    return { ok: false, status: "error", explorer: base, error: String((e && e.message) || e), steps };
  }
}

/** mor/explorer.py apply_finality: a match counts only with enough confirmations and the recorded block. */
export function applyFinality(r, minConf, recordedHash) {
  if (!r.ok && r.status !== "fail") return r;
  const block = r.steps.find((s) => s.id === "block");
  if (recordedHash && block && block.hash && block.hash !== recordedHash) {
    r.ok = false; r.status = "reorged";
    r.steps.push({ id: "final", status: "fail", reason: "reorged", hash: block.hash, recorded: recordedHash });
    return r;
  }
  if (r.ok) {
    const conf = Number(r.confirmations || 0);
    if (conf < minConf) { r.ok = false; r.status = "pending"; }
    r.steps.push({ id: "final", status: r.ok ? "pass" : "fail", reason: "confirmations", confirmations: conf, needed: minConf });
  }
  return r;
}

const TEXT = {
  tx: ["the transaction exists on Zcash testnet", "the explorer does not know this transaction"],
  mined: ["it is mined in the canonical chain", "it is not mined (or not in the canonical chain)"],
  height: ["it is in block {expected}, the height the seal list or proof states", "it is in block {got}, not {expected} as stated"],
  block: ["block {hash12}... lists it", "the block does not match the transaction"],
};

/** The lines `mor check-explorer` prints under a transaction (mor/explorer.py describe). */
export function describe(r) {
  const lines = [];
  for (const s of r.steps) {
    const mark = s.status === "pass" ? "  OK    " : "  FAIL  ";
    if (s.id === "final") {
      if (s.reason === "reorged")
        lines.push(mark + `the block at that height is now ${s.hash.slice(0, 12)}..., not ${s.recorded.slice(0, 12)}... as recorded: a reorg replaced it, reseal`);
      else if (s.status === "pass") lines.push(mark + `${s.confirmations} confirmations: final (needs ${s.needed})`);
      else lines.push(mark + `only ${s.confirmations} of ${s.needed} confirmations: not final yet, check again later`);
      continue;
    }
    const t = TEXT[s.id][s.status === "pass" ? 0 : 1];
    lines.push(mark + t.replace("{expected}", s.expected).replace("{got}", s.got).replace("{hash12}", (s.hash || "").slice(0, 12)));
  }
  if (r.status === "error") lines.push(`  ERROR could not ask the explorer: ${r.error}`);
  return lines;
}

export const verdictOf = (r) => (r.status === "reorged" ? "REORGED - RESEAL" : r.status.toUpperCase());

export const PROVES = "the transaction exists and is mined at that height, with that many confirmations";
export const CANNOT = "what its memo says: it is encrypted, only the sealer's viewing key reads it " +
  "(mor verify --ufvk-file KEY --chain zecd). The memo shown here is the one the sealer published in a seal list.";

/* --- published seals: the same lookup as Mor.find (web/mor.js) ------------------------------------------- */

export function parseMemo(text) {
  const t = String(text || "").replace(/\0+$/, "").trim();
  const foreign = { kind: "foreign" };
  if (!/^[\x00-\x7f]*$/.test(t)) return foreign;
  const f = t.split("|");
  if (f.length < 2 || f[0] !== "MOR1") return foreign;
  if (f[1] === "SUPERSEDE") {
    if (f.length === 4 && HEX64.test(f[2]) && HEX64.test(f[3]) && f[2] !== f[3]) return { kind: "supersede", old: f[2], digest: f[3] };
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

/** Seals whose memo names this commitment (or this batch root and size); earliest first, unmined last. */
export function findSeals(seals, commitment, batchRoot, batchSize) {
  const target = batchRoot || commitment;
  const hits = [];
  for (const s of seals) {
    const m = parseMemo(s.memo);
    if (batchRoot ? (m.kind === "batch" && m.digest === batchRoot && m.leaves === batchSize)
                  : ((m.kind === "file" || m.kind === "salted" || m.kind === "supersede") && m.digest === target)) hits.push(s);
  }
  const key = (s) => (s.height === null || s.height === undefined ? Infinity : s.height);
  return hits.sort((a, b) => key(a) - key(b) || (a.txid < b.txid ? -1 : 1));
}

const hex = (buf) => Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, "0")).join("");
const unhex = (h) => Uint8Array.from(h.match(/../g) || [], (x) => parseInt(x, 16));
const cat = (...p) => { const o = new Uint8Array(p.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of p) { o.set(x, i); i += x.length; } return o; };
const sha = async (b) => new Uint8Array(await crypto.subtle.digest("SHA-256", b));

/** RFC 9162 root from a leaf commitment and its inclusion path (Mor.rootFromPath); null if malformed. */
export async function rootFromPath(commitment, index, size, path) {
  if (!(Number.isInteger(index) && Number.isInteger(size) && index >= 0 && index < size) || !Array.isArray(path)) return null;
  if (!path.every((p) => HEX64.test(String(p)))) return null;
  let fn = index, sn = size - 1;
  let r = await sha(cat(new Uint8Array([0]), unhex(commitment)));
  for (const p of path) {
    if (sn === 0) return null;
    if ((fn & 1) || fn === sn) {
      r = await sha(cat(new Uint8Array([1]), unhex(p), r));
      if (!(fn & 1)) while (!(fn & 1) && fn !== 0) { fn >>= 1; sn >>= 1; }
    } else {
      r = await sha(cat(new Uint8Array([1]), r, unhex(p)));
    }
    fn >>= 1; sn >>= 1;
  }
  return sn === 0 ? hex(r) : null;
}

/* --- the two questions ------------------------------------------------------------------------------------ */

function sealInfo(s, registry) {
  if (!s) return null;
  return {
    memo: s.memo || null, kind: s.kind || null, time: s.time || null, height: s.height ?? null,
    source: s.source || null, viewing_key_sha256: s.viewing_key_sha256 || null,
    sourceUrl: s.source ? `https://github.com/waynescript1-ctrl/mor/blob/main/${s.source}` : null,
    memoNote: "encrypted on the chain; this is the memo the sealer published in this seal list, not read from the chain",
    knownKeys: registry.viewing_keys || [],
  };
}

/** A text parameter: a JSON array or object is not coerced into one (String(["<hex>"]) would pass as a txid). */
const text = (v) => (typeof v === "string" ? v : v === undefined || v === null ? "" : "\u0000");

const bad = (error) => ({ httpStatus: 400, body: { ok: false, verdict: "BADINPUT", error } });

function intParam(v, name, min) {
  if (v === undefined || v === null || v === "") return { value: null };
  const n = typeof v === "number" ? v : /^[0-9]{1,9}$/.test(String(v).trim()) ? Number(String(v).trim()) : NaN;
  if (!Number.isInteger(n) || n < min) return { error: `${name} must be a whole number of at least ${min}` };
  return { value: n };
}

/** Is this seal transaction mined at that height? {httpStatus, body}; the body mirrors `mor check-explorer`. */
export async function checkTx(params, fetchFn, registry = PUBLISHED) {
  const txid = text(params.txid).trim().toLowerCase();
  if (!HEX64.test(txid)) return bad("txid must be a transaction id: 64 hex characters");
  const h = intParam(params.height, "height", 1);
  if (h.error) return bad(h.error);
  const mc = intParam(params.minConf, "min_conf", 0);
  if (mc.error) return bad(mc.error);
  const minConf = mc.value ?? MIN_CONF;
  const seal = registry.seals.find((s) => s.txid === txid) || null;
  let height = h.value, heightFrom = "query";
  const base = { network: "test", explorer: EXPLORER, txid, minConfirmations: minConf, seal: sealInfo(seal, registry),
                 proves: PROVES, cannotProve: CANNOT, checkedAt: new Date().toISOString() };
  if (height === null && seal && Number.isInteger(seal.height)) { height = seal.height; heightFrom = "published seal list"; }
  if (height === null) {  // learn it from the explorer, as `mor check-explorer TXID` without --height does
    heightFrom = "explorer";
    try {
      const r = await fetchFn(`${EXPLORER}/api/tx/${txid}`);
      const tx = await r.json();
      if (r.status === 404)
        return { httpStatus: 200, body: { ok: false, verdict: "NOT FOUND", ...base, height: null, heightFrom, steps: [{ id: "tx", status: "fail" }],
                                          lines: ["  FAIL  " + TEXT.tx[1]] } };
      if (!r.ok || !tx || tx.txid !== txid) throw new Error(`explorer answered HTTP ${r.status}`);
      if (tx.blockHeight === null || tx.blockHeight === undefined)
        return { httpStatus: 200, body: { ok: false, verdict: "NOT MINED", ...base, height: null, heightFrom,
                                          steps: [{ id: "tx", status: "pass" }, { id: "mined", status: "fail", confirmations: 0 }],
                                          lines: ["  OK    " + TEXT.tx[0], "  FAIL  " + TEXT.mined[1]] } };
      height = Number(tx.blockHeight);
    } catch (e) {
      const error = String((e && e.message) || e);
      return { httpStatus: 502, body: { ok: false, verdict: "ERROR", ...base, height: null, heightFrom, error, steps: [],
                                        lines: [`  ERROR could not ask the explorer: ${error}`] } };
    }
  }
  const r = applyFinality(await chainCheck(txid, height, fetchFn), minConf, seal && seal.block_hash);
  const body = { ok: r.ok, verdict: verdictOf(r), ...base, height, heightFrom, confirmations: r.confirmations ?? null,
                 blockTime: r.blockTime ?? null, steps: r.steps, lines: describe(r) };
  if (r.error) body.error = r.error;
  return { httpStatus: r.status === "error" ? 502 : 200, body };
}

/** Is this document commitment sealed in a published seal list, and is that seal on the chain?
 * params.sha256 (or .commitment): sha256 of the file, or sha256(salt || file) for a salted seal: the page and
 * `mor` compute it; the document itself is never sent. params.proof: a mor-proof/1 batch proof (optional). */
export async function checkDocument(params, fetchFn, registry = PUBLISHED) {
  const c = text(params.commitment || params.sha256).trim().toLowerCase();
  if (!HEX64.test(c)) return bad("sha256 must be 64 hex characters: the sha256 of the file (or of salt + file for a salted seal)");
  const proof = params.proof || null;
  const doc = { commitment: c, batch: null, steps: [] };
  let hits;
  if (proof) {
    if (typeof proof !== "object" || proof.format !== "mor-proof/1") return bad("proof must be a mor batch proof (format mor-proof/1)");
    const leafOk = proof.commitment === c;
    doc.steps.push({ id: "leaf", status: leafOk ? "pass" : "fail", expected: proof.commitment ?? null, got: c });
    const root = leafOk ? await rootFromPath(c, proof.index, proof.size, proof.path || []) : null;
    const memo = proof.memo === undefined || proof.memo === null ? null : parseMemo(proof.memo);
    const rootOk = !!root && root === proof.root && (!memo || (memo.kind === "batch" && memo.digest === root && memo.leaves === proof.size));
    if (leafOk) doc.steps.push({ id: "root", status: rootOk ? "pass" : "fail", expected: proof.root ?? null, got: root });
    if (!rootOk) {
      return { httpStatus: 200, body: { ok: false, verdict: "NOT IN BATCH", network: "test", document: doc,
                                        note: "this commitment is not a leaf of the proof's batch root" +
                                          (proof.salt ? ". The proof is salted: send sha256(salt + file), not sha256(file)" : ""), checkedAt: new Date().toISOString() } };
    }
    doc.batch = { root, index: proof.index, size: proof.size };
    hits = findSeals(registry.seals, c, root, proof.size);
  } else {
    hits = findSeals(registry.seals, c);
  }
  const hit = hits.find((s) => Number.isInteger(s.height)) || hits[0] || null;
  doc.steps.push({ id: "sealed", status: hit ? "pass" : "fail", txid: hit ? hit.txid : null, times: hits.length });
  if (!hit) {
    return { httpStatus: 200, body: { ok: false, verdict: "NOT FOUND", network: "test", document: doc,
      note: "no published seal list of this repository names this commitment. A seal made from another wallet can still " +
            "exist: check it with that wallet's seal list (mor verify) or ask about its txid.", checkedAt: new Date().toISOString() } };
  }
  const claim = proof && proof.sealed && typeof proof.sealed.txid === "string" ? proof.sealed : null;
  if (claim) doc.steps.push({ id: "claim", status: claim.txid === hit.txid && (claim.height === undefined || claim.height === hit.height) ? "pass" : "fail",
                              claimedTx: claim.txid, claimedHeight: claim.height ?? null, txid: hit.txid, height: hit.height ?? null });
  const chain = await checkTx({ txid: hit.txid, height: hit.height ?? null, minConf: params.minConf }, fetchFn, registry);
  const claimOk = !doc.steps.some((s) => s.status === "fail");
  const ok = chain.body.ok === true && claimOk;
  return { httpStatus: chain.httpStatus, body: { ok, verdict: ok ? "SEALED" : !claimOk ? "FAIL" : chain.body.verdict,
    network: "test", document: doc, chain: chain.body, checkedAt: chain.body.checkedAt } };
}

/** The testnet tip the explorer sees. */
export async function health(fetchFn) {
  const at = new Date();
  try {
    const r = await fetchFn(`${EXPLORER}/api/blocks?limit=1`);
    const body = await r.json();
    const b = body && Array.isArray(body.blocks) ? body.blocks[0] : null;
    if (!r.ok || !b || b.height === undefined) throw new Error(`explorer answered HTTP ${r.status}`);
    const t = Number(b.timestamp);
    const age = Math.max(0, Math.round(at.getTime() / 1000 - t));
    return { httpStatus: 200, body: { ok: true, network: "test", explorer: EXPLORER, height: Number(b.height), blockHash: b.hash || null,
      blockTime: new Date(t * 1000).toISOString().replace(".000Z", "Z"), blockAgeSeconds: age, fresh: age < 1800,
      cached: !!r.cached, checkedAt: at.toISOString() } };
  } catch (e) {
    return { httpStatus: 502, body: { ok: false, network: "test", explorer: EXPLORER, error: String((e && e.message) || e), checkedAt: at.toISOString() } };
  }
}

/* --- HTTP --------------------------------------------------------------------------------------------------- */

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export function renderHtml(kind, body) {
  const good = body.ok === true;
  const rows = [];
  const row = (k, v) => { if (v !== null && v !== undefined && v !== "") rows.push(`<tr><th>${esc(k)}</th><td>${esc(v)}</td></tr>`); };
  let lines = [];
  if (kind === "health") {
    row("Network", "Zcash testnet"); row("Latest block", body.height); row("Block hash", body.blockHash);
    row("Block time", body.blockTime); row("Block age", body.blockAgeSeconds !== undefined ? `${body.blockAgeSeconds} s` : null);
    row("Error", body.error);
  } else {
    const ch = body.chain || body;
    if (body.document) { row("Document commitment", body.document.commitment); if (body.document.batch) row("Batch root", body.document.batch.root); }
    row("Transaction", ch.txid); row("Block", ch.height); row("Height from", ch.heightFrom); row("Confirmations", ch.confirmations);
    row("Block time", ch.blockTime); if (ch.seal) { row("Memo (published)", ch.seal.memo); row("Seal list", ch.seal.source); }
    row("Note", body.note); row("Error", body.error || ch.error);
    lines = ch.lines || [];
  }
  const title = kind === "health" ? (good ? "Testnet tip" : "Explorer unreachable") : String(body.verdict || "");
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>mor: ${esc(title)}</title><style>body{font:16px/1.45 system-ui,sans-serif;max-width:760px;margin:24px auto;padding:0 16px;color:#1b1b1b}
h1{font-size:26px;margin:0 0 6px}h1.ok{color:#1d6b35}h1.bad{color:#a32020}table{border-collapse:collapse;width:100%}th,td{text-align:left;
vertical-align:top;padding:5px 8px;border-bottom:1px solid #ddd;word-break:break-all}th{width:180px;font-weight:600}pre{background:#f4f4f4;
padding:10px;white-space:pre-wrap}.note{color:#555;font-size:14px}</style></head><body>
<p class="note">mor online check · Zcash testnet · explorer ${esc(EXPLORER)}</p>
<h1 class="${good ? "ok" : "bad"}">${esc(title)}</h1><table>${rows.join("")}</table>
${lines.length ? `<pre>${esc(lines.join("\n"))}</pre>` : ""}
${kind === "health" ? "" : `<p class="note">What this proves: ${esc(PROVES)}. What it cannot prove: ${esc(CANNOT)}</p>`}
<p class="note">Checked ${esc(body.checkedAt)}. The explorer sees this server's address, not yours. JSON: add <code>format=json</code>.
<a href="${SITE}">mor-seal.pages.dev</a></p></body></html>`;
}

function respond(kind, result, html) {
  const headers = {
    "access-control-allow-origin": "*",
    "cache-control": "public, max-age=30",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
  };
  if (html) {
    headers["content-type"] = "text/html; charset=utf-8";
    headers["content-security-policy"] = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'";
    return new Response(renderHtml(kind, result.body), { status: result.httpStatus, headers });
  }
  headers["content-type"] = "application/json; charset=utf-8";
  return new Response(JSON.stringify(result.body, null, 1) + "\n", { status: result.httpStatus, headers });
}

function wantsHtml(request, url) {
  const f = url.searchParams.get("format");
  if (f) return f === "html";
  return /text\/html/.test(request.headers.get("accept") || "");
}

/** One entry point for both routes. deps.fetch: the raw fetch (tests pass a stub). */
export async function handle(request, deps = {}) {
  const url = new URL(request.url);
  const fetchFn = deps.fetchFn || explorerFetch(deps.fetch || globalThis.fetch);
  const html = wantsHtml(request, url);
  const route = url.pathname.replace(/\/+$/, "");
  if (request.method === "OPTIONS")
    return new Response(null, { status: 204, headers: { "access-control-allow-origin": "*", "access-control-allow-methods": "GET, POST, OPTIONS",
                                                         "access-control-allow-headers": "content-type", "access-control-max-age": "86400" } });
  if (route === "/api/health") {
    if (request.method !== "GET" && request.method !== "HEAD") return respond("check", bad("use GET"), false);
    return respond("health", await health(fetchFn), html);
  }
  if (route !== "/api/check") return respond("check", { httpStatus: 404, body: { ok: false, error: "no such route: /api/check or /api/health" } }, false);
  let params;
  if (request.method === "POST") {
    const text = await request.text();
    if (text.length > MAX_BODY) return respond("check", bad("request body over 64 KiB"), html);
    try { params = JSON.parse(text || "{}"); } catch { return respond("check", bad("the body must be JSON"), html); }
    if (!params || typeof params !== "object" || Array.isArray(params)) return respond("check", bad("the body must be a JSON object"), html);
    if (params.min_conf !== undefined) params.minConf = params.min_conf;
  } else if (request.method === "GET" || request.method === "HEAD") {
    const q = url.searchParams;
    params = { txid: q.get("txid"), height: q.get("height"), minConf: q.get("min_conf"), sha256: q.get("sha256"), commitment: q.get("commitment") };
  } else {
    return respond("check", bad("use GET or POST"), html);
  }
  const result = params.sha256 || params.commitment || params.proof ? await checkDocument(params, fetchFn)
               : params.txid ? await checkTx(params, fetchFn)
               : bad("give txid=<64 hex> (and optionally height=N), or sha256=<64 hex> (POST may add a mor-proof/1 proof)");
  return respond("check", result, html);
}
