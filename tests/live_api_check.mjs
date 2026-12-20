// node --test tests/live_api_check.mjs   (tests/test_live_api.py runs it under pytest)
// The online checker (functions/_lib/check.js) with a stubbed explorer: no network. The explorer answers are
// tests/fixtures/explorer-975cd7e7.json, recorded from the public CipherScan testnet API.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import * as L from "../functions/_lib/check.js";
import { onRequest as checkRoute } from "../functions/api/check.js";
import { onRequest as healthRoute } from "../functions/api/health.js";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
const Mor = createRequire(import.meta.url)(path.join(ROOT, "web", "mor.js"));
const FIX = JSON.parse(fs.readFileSync(path.join(ROOT, "tests", "fixtures", "explorer-975cd7e7.json"), "utf8")).urls;
const B = L.EXPLORER;
const TX = "975cd7e78cebe229555c619bd58ead0fc3c041286228846aee5b51a67562c080";
const TX_URL = `${B}/api/tx/${TX}`, BLOCK_URL = `${B}/api/block/4762217`;
const TIP = { blocks: [{ height: "4765041", hash: "0000123c7072bf6385582f77ddc431634a0fe415bd9e0028615e6cd0012a42ea", timestamp: "1797749918" }] };
const clone = (x) => JSON.parse(JSON.stringify(x));

/** A raw fetch answering from a URL table; records every URL asked. */
function stub(urls, opts = {}) {
  const asked = [];
  const raw = async (url, init) => {
    asked.push(url);
    if (opts.throws) throw new TypeError("fetch failed");
    if (opts.hang) return new Promise((_, rej) => init.signal.addEventListener("abort", () => rej(new Error("aborted"))));
    const hit = urls[url];
    const [status, body] = hit || [404, { error: "Transaction not found" }];
    return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  };
  return { raw, asked, fetchFn: L.explorerFetch(raw, { cache: new Map(), timeout: opts.timeout }) };
}
const get = async (qs, s, accept = "application/json") =>
  L.handle(new Request(`https://mor-seal.pages.dev${qs}`, { headers: { accept } }), { fetchFn: s.fetchFn });
const post = async (body, s) =>
  L.handle(new Request("https://mor-seal.pages.dev/api/check", { method: "POST", body: typeof body === "string" ? body : JSON.stringify(body) }),
           { fetchFn: s.fetchFn });

const EDITS = {
  real: [4762217, (u) => u],
  wrongHeight: [4762216, (u) => u],
  unknownTx: [4762217, (u) => { delete u[TX_URL]; }],
  unmined: [4762217, (u) => { Object.assign(u[TX_URL][1], { blockHeight: null, blockHash: null, status: "pending", confirmations: 0 }); }],
  otherBlock: [4762217, (u) => { u[BLOCK_URL][1].hash = "00".repeat(32); }],
  notListed: [4762217, (u) => { const b = u[BLOCK_URL][1]; b.transactions = b.transactions.filter((t) => t.txid !== TX); b.transaction_count = b.transactions.length; }],
};

test("the chain check gives the same answers as web/mor.js on every case", async () => {
  for (const [name, [height, edit]] of Object.entries(EDITS)) {
    const urls = clone(FIX); edit(urls);
    const a = stub(urls), b = stub(urls);
    const ours = await L.chainCheck(TX, height, a.fetchFn);
    const page = await Mor.chainCheck(TX, height, "test", async (u) => { b.asked.push(u); const [s, j] = urls[u] || [404, {}]; return { ok: s < 300, status: s, json: async () => j }; });
    assert.deepEqual([ours.ok, ours.status, ours.steps, ours.confirmations, ours.blockTime],
                     [page.ok, page.status, page.steps, page.confirmations, page.blockTime], name);
    assert.deepEqual(a.asked, b.asked, name);
  }
  const off = stub(FIX, { throws: true });
  assert.equal((await L.chainCheck(TX, 4762217, off.fetchFn)).status, "error");
});

test("GET ?txid&height: MATCH, with the lines mor check-explorer prints", async () => {
  const s = stub(FIX);
  const r = await get(`/api/check?txid=${TX}&height=4762217`, s);
  assert.equal(r.status, 200);
  assert.equal(r.headers.get("access-control-allow-origin"), "*");
  assert.match(r.headers.get("cache-control"), /max-age=30/);
  const j = await r.json();
  assert.equal(j.verdict, "MATCH"); assert.equal(j.ok, true);
  assert.equal(j.heightFrom, "query"); assert.equal(j.confirmations, 1089); assert.equal(j.blockTime, "2026-12-19T11:24:25Z");
  // the same four lines as docs/runs/explorer-check-2026-12-19.txt, then the finality line of --min-conf 10
  const log = fs.readFileSync(path.join(ROOT, "docs", "runs", "explorer-check-2026-12-19.txt"), "utf8").replace(/\r/g, "").split("\n");
  const at = log.findIndex((l) => l.startsWith("tx 975cd7e78cebe229... block 4762217"));
  assert.deepEqual(j.lines.slice(0, 4), log.slice(at + 1, at + 5));
  assert.equal(j.lines[4], "  OK    1089 confirmations: final (needs 10)");
  assert.equal(j.seal.memo, "MOR1|a18fde3559484d5bfd7c31fab8ecf8b073c3b7120d560d55d3ae0638e5ae9f84|B5");
  assert.match(j.seal.memoNote, /not read from the chain/);
  assert.deepEqual(s.asked, [TX_URL, BLOCK_URL]);
});

test("height: taken from the published seal list, or learned from the explorer, or wrong", async () => {
  let s = stub(FIX);
  let j = await (await get(`/api/check?txid=${TX}`, s)).json();
  assert.equal(j.verdict, "MATCH"); assert.equal(j.heightFrom, "published seal list"); assert.equal(j.height, 4762217);
  const reg = { seals: [], viewing_keys: [] };  // a transaction no list names: the height comes from the explorer
  s = stub(FIX);
  const r = await L.checkTx({ txid: TX }, s.fetchFn, reg);
  assert.equal(r.body.verdict, "MATCH"); assert.equal(r.body.heightFrom, "explorer"); assert.equal(r.body.seal, null);
  assert.deepEqual(s.asked, [TX_URL, BLOCK_URL]);            // the tx answer is reused from the cache
  s = stub(FIX);
  j = await (await get(`/api/check?txid=${TX}&height=4762216`, s)).json();
  assert.equal(j.verdict, "FAIL"); assert.equal(j.lines.at(-1), "  FAIL  it is in block 4762217, not 4762216 as stated");
  s = stub({});
  j = await (await get(`/api/check?txid=${"ab".repeat(32)}`, s)).json();
  assert.equal(j.verdict, "NOT FOUND");
});

test("PENDING below min_conf, REORGED when the block is not the recorded one", async () => {
  const urls = clone(FIX); urls[TX_URL][1].confirmations = 3;
  let j = await (await get(`/api/check?txid=${TX}&height=4762217`, stub(urls))).json();
  assert.equal(j.verdict, "PENDING"); assert.equal(j.lines.at(-1), "  FAIL  only 3 of 10 confirmations: not final yet, check again later");
  j = await (await get(`/api/check?txid=${TX}&height=4762217&min_conf=2`, stub(urls))).json();
  assert.equal(j.verdict, "MATCH");
  const reg = { seals: [{ txid: TX, height: 4762217, block_hash: "11".repeat(32), memo: "MOR1|" + "a".repeat(64) }], viewing_keys: [] };
  const r = await L.checkTx({ txid: TX }, stub(FIX).fetchFn, reg);
  assert.equal(r.body.verdict, "REORGED - RESEAL");
});

test("bad input is refused before any request", async () => {
  for (const qs of ["/api/check?txid=xyz", `/api/check?txid=${TX}&height=-1`, `/api/check?txid=${TX}&height=abc`, "/api/check",
                    "/api/check?sha256=1234", `/api/check?txid=${TX}&min_conf=x`]) {
    const s = stub(FIX);
    const r = await get(qs, s);
    assert.equal(r.status, 400, qs);
    assert.equal((await r.json()).verdict, "BADINPUT", qs);
    assert.deepEqual(s.asked, [], qs);
  }
  const s = stub(FIX);
  assert.equal((await post("{not json", s)).status, 400);
  assert.equal((await post("x".repeat(70000), s)).status, 400);
  assert.equal((await post([1, 2], s)).status, 400);
  assert.equal((await L.handle(new Request("https://x/api/check", { method: "PUT" }), { fetchFn: s.fetchFn })).status, 400);
  assert.equal((await L.handle(new Request("https://x/api/nothing"), { fetchFn: s.fetchFn })).status, 404);
  assert.equal((await L.handle(new Request("https://x/api/check", { method: "OPTIONS" }), { fetchFn: s.fetchFn })).status, 204);
});

test("explorer down or slow: ERROR with a reason, HTTP 502", async () => {
  let j = await get(`/api/check?txid=${TX}&height=4762217`, stub(FIX, { throws: true }));
  assert.equal(j.status, 502);
  let b = await j.json();
  assert.equal(b.verdict, "ERROR"); assert.match(b.error, /could not reach the explorer/);
  const t0 = Date.now();
  b = await (await get(`/api/check?txid=${TX}&height=4762217`, stub(FIX, { hang: true, timeout: 80 }))).json();
  assert.equal(b.verdict, "ERROR"); assert.match(b.error, /did not answer within 0.08 s/);
  assert.ok(Date.now() - t0 < 2000);
  const urls = clone(FIX); urls[TX_URL] = [500, { error: "boom" }];
  b = await (await get(`/api/check?txid=${TX}&height=4762217`, stub(urls))).json();
  assert.equal(b.verdict, "ERROR"); assert.match(b.error, /HTTP 500/);
});

test("answers are cached for 45 s, then asked again", async () => {
  let t = 1000;
  const s = stub(FIX);
  const fetchFn = L.explorerFetch(s.raw, { cache: new Map(), now: () => t });
  await L.chainCheck(TX, 4762217, fetchFn);
  await L.chainCheck(TX, 4762217, fetchFn);
  assert.equal(s.asked.length, 2);
  t += 44_000; await L.chainCheck(TX, 4762217, fetchFn);
  assert.equal(s.asked.length, 2);
  t += 2_000; await L.chainCheck(TX, 4762217, fetchFn);
  assert.equal(s.asked.length, 4);
  const urls = clone(FIX); urls[TX_URL] = [503, {}];
  const s2 = stub(urls); const f2 = L.explorerFetch(s2.raw, { cache: new Map() });
  await L.chainCheck(TX, 4762217, f2); await L.chainCheck(TX, 4762217, f2);
  assert.equal(s2.asked.length, 2);                          // errors are never cached
});

test("a document: its sha256 + batch proof is SEALED, a changed copy is not", async () => {
  const dir = path.join(ROOT, "examples", "ashyq-qor-q4");
  const name = "quarterly-0-4761185.md";
  const bytes = fs.readFileSync(path.join(dir, "documents", name));
  const proof = JSON.parse(fs.readFileSync(path.join(dir, "proofs", name + ".mor-proof.json"), "utf8"));
  const salted = (b) => crypto.createHash("sha256").update(Buffer.concat([Buffer.from(proof.salt, "hex"), b])).digest("hex");
  const sha = salted(bytes);                                 // a salted batch: the commitment is sha256(salt + file)
  const s = stub(FIX);
  let r = await post({ sha256: sha, proof }, s);
  let j = await r.json();
  assert.equal(r.status, 200); assert.equal(j.verdict, "SEALED"); assert.equal(j.ok, true);
  assert.equal(j.document.batch.root, "a18fde3559484d5bfd7c31fab8ecf8b073c3b7120d560d55d3ae0638e5ae9f84");
  assert.equal(j.chain.txid, TX); assert.equal(j.chain.verdict, "MATCH");
  assert.deepEqual(j.document.steps.map((x) => x.id + ":" + x.status), ["leaf:pass", "root:pass", "sealed:pass", "claim:pass"]);
  const changed = Buffer.from(bytes.toString("latin1").replace("balance 0.02000000 ZEC", "balance 0.02100000 ZEC"), "latin1");
  const sha2 = salted(changed);
  j = await (await post({ sha256: sha2, proof }, stub(FIX))).json();
  assert.equal(j.verdict, "NOT IN BATCH"); assert.equal(j.ok, false);
  j = await (await get(`/api/check?sha256=${sha2}`, stub(FIX))).json();
  assert.equal(j.verdict, "NOT FOUND");
  const moved = { ...proof, index: (proof.index + 1) % proof.size };
  j = await (await post({ sha256: sha, proof: moved }, stub(FIX))).json();
  assert.equal(j.verdict, "NOT IN BATCH");
  const lying = { ...proof, sealed: { ...proof.sealed, txid: "dacf40f5e30d0ce08d5f9e69baa09e75bdd70ccfcfd6cdc9946b7ba0bf2773b4" } };
  j = await (await post({ sha256: sha, proof: lying }, stub(FIX))).json();
  assert.equal(j.verdict, "FAIL"); assert.equal(j.ok, false);
  assert.equal((await post({ sha256: sha, proof: { format: "x" } }, stub(FIX))).status, 400);
});

test("a single-file seal by its commitment: the published list names it, the chain is asked for its tx", async () => {
  const reg = (await import("../functions/_lib/seals.js")).default;
  const seal = reg.seals.find((x) => x.txid.startsWith("e587969e"));
  const digest = seal.memo.split("|")[1];
  const s = stub({});
  const r = await L.checkDocument({ commitment: digest }, s.fetchFn, reg);
  assert.equal(r.body.document.steps[0].status, "pass");
  assert.equal(r.body.chain.txid, seal.txid);
  assert.deepEqual(s.asked, [`${B}/api/tx/${seal.txid}`]);   // the stub does not know it: NOT FOUND on the chain
  assert.equal(r.body.verdict, "FAIL");
});

test("health: the tip height and its time", async () => {
  const s = stub({ [`${B}/api/blocks?limit=1`]: [200, TIP] });
  const r = await get("/api/health", s);
  const j = await r.json();
  assert.equal(r.status, 200); assert.equal(j.ok, true); assert.equal(j.height, 4765041);
  assert.equal(j.blockTime, "2026-12-20T06:58:38Z"); assert.equal(typeof j.blockAgeSeconds, "number");
  const down = await get("/api/health", stub({}, { throws: true }));
  assert.equal(down.status, 502); assert.equal((await down.json()).ok, false);
});

test("a browser gets a readable page, with everything escaped", async () => {
  const r = await get(`/api/check?txid=${TX}&height=4762217`, stub(FIX), "text/html,application/xhtml+xml");
  assert.match(r.headers.get("content-type"), /text\/html/);
  assert.match(r.headers.get("content-security-policy"), /default-src 'none'/);
  const html = await r.text();
  assert.match(html, /<h1 class="ok">MATCH<\/h1>/); assert.match(html, /What it cannot prove/);
  const evil = L.renderHtml("check", { ok: false, verdict: "<script>x</script>", error: "<img src=x>" });
  assert.ok(!evil.includes("<script>x") && !evil.includes("<img src=x>"));
  const j = await get(`/api/check?txid=${TX}&height=4762217&format=json`, stub(FIX), "text/html");
  assert.match(j.headers.get("content-type"), /application\/json/);
});

test("the Pages routes call the same handler", async () => {
  const real = globalThis.fetch;
  globalThis.fetch = stub({ [`${B}/api/blocks?limit=1`]: [200, TIP] }).raw;
  try {
    const r = await healthRoute({ request: new Request("https://mor-seal.pages.dev/api/health") });
    assert.equal((await r.json()).height, 4765041);
    const c = await checkRoute({ request: new Request("https://mor-seal.pages.dev/api/check?txid=zz") });
    assert.equal(c.status, 400);
  } finally { globalThis.fetch = real; }
});
