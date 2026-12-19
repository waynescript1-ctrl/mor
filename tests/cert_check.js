// Runs the Certificate-mode core of web/mor.js under Node and prints its answers as JSON (tests/test_certificate.py).
const fs = require("fs");
const path = require("path");
const Mor = require(path.join(__dirname, "..", "web", "mor.js"));
const CX = require(path.join(__dirname, "..", "web", "certificates.js"));
const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const known = CX.seals.seals.map((s) => s.txid);
const registry = { seals: CX.seals, batches: CX.batches };
(async () => {
  const out = { refs: job.refs.map((r) => Mor.parseSealRef(r, known)), roots: [], cases: [] };
  for (const leaves of job.trees) out.roots.push(await Mor.merkleRoot(leaves));
  for (const c of job.cases) {
    const bytes = c.text !== undefined ? new TextEncoder().encode(c.text) : fs.readFileSync(c.file);
    const proof = c.proof ? (typeof c.proof === "string" ? JSON.parse(fs.readFileSync(c.proof, "utf8")) : c.proof) : null;
    const ref = Mor.parseSealRef(c.ref, known);
    const r = ref.error ? { valid: false, reason: "ref:" + ref.error } :
      await Mor.verifyCertificate([bytes], ref, { proof, salt: c.salt }, registry);
    out.cases.push({ id: c.id, valid: r.valid, reason: r.reason, index: r.index ?? null, size: r.size ?? null,
                     commitment: r.commitment ?? null, height: r.seal ? r.seal.height : null });
  }
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
