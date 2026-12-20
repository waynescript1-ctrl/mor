// Runs web/mor.js under Node and prints its answers as JSON (used by tests/test_web.py).
const fs = require("fs");
const path = require("path");
const Mor = require(path.join(__dirname, "..", "web", "mor.js"));
const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
(async () => {
  const out = {};
  out.commits = [];
  for (const c of job.commits) out.commits.push(await Mor.commit(fs.readFileSync(c.file), c.salt));
  out.roots = [];
  for (const p of job.paths) out.roots.push(await Mor.rootFromPath(p.commitment, p.index, p.size, p.path));
  out.kinds = job.memos.map((m) => Mor.parseMemo(m).kind);
  out.checks = [];
  for (const c of job.checks || []) {
    const r = await Mor.check(fs.readFileSync(c.file), JSON.parse(fs.readFileSync(c.seals, "utf8")),
      { salt: c.salt, proof: c.proof ? JSON.parse(fs.readFileSync(c.proof, "utf8")) : null });
    out.checks.push({ found: r.found, height: r.first ? r.first.height : null, superseded: (r.supersededBy || []).length, revoked: (r.revokedBy || []).length });
  }
  out.versions = [];
  for (const v of job.versions || []) {
    const r = Mor.find(v.seals, v.commitment);
    out.versions.push(r.version);
  }
  out.finds = [];
  for (const v of job.finds || []) {
    const r = Mor.find(v.seals, v.commitment);
    out.finds.push({ found: r.found, revoked: r.revokedBy.map((x) => x.txid), pending: r.revokePending.map((x) => x.txid),
                     reason: r.revokedBy.length ? r.revokedBy[0].reason : null });
  }
  out.keys = [];
  for (const k of job.keys || []) out.keys.push({ problem: Mor.viewingKeyProblem(k), fp: await Mor.keyFingerprint(k) });
  out.proofOnly = [];
  for (const c of job.proofOnly || []) {
    const r = await Mor.checkProof(fs.readFileSync(c.file), JSON.parse(fs.readFileSync(c.proof, "utf8")), c.salt);
    out.proofOnly.push({ inBatch: r.inBatch, height: r.inBatch && r.claimed ? r.claimed.height : null });
  }
  if (job.example) {
    const EX = require(job.example);
    out.example = [];
    for (const d of EX.docs) {
      const bytes = Mor.fromB64(d.b64);
      const orig = await Mor.verifyExample(bytes, d.proof, EX.seals, EX.orgKeyFingerprint);
      const changed = Mor.tamper(bytes, d.tamper.find, d.tamper.replace);
      const bad = await Mor.verifyExample(changed, d.proof, EX.seals, EX.orgKeyFingerprint);
      const cheats = [];
      for (const c of await Mor.cheats(bytes, d.proof, EX.seals, changed)) {
        const r = await Mor.verifyExample(c.bytes, c.proof, c.seals, EX.orgKeyFingerprint);
        cheats.push({ id: c.id, expectFail: c.expectFail, ok: r.ok, failed: r.failed });
      }
      out.example.push({
        name: d.name, b64: d.b64, changedB64: Buffer.from(changed).toString("base64"),
        orig: { ok: orig.ok, failed: orig.failed, height: orig.hit && orig.hit.height, txid: orig.hit && orig.hit.txid,
                steps: orig.steps.map((s) => s.id + ":" + s.status) },
        changed: { ok: bad.ok, failed: bad.failed, leaf: bad.leaf, root: bad.root, steps: bad.steps.map((s) => s.id + ":" + s.status) },
        line: Mor.changedLine(bytes, changed), cheats,
      });
    }
  }
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
