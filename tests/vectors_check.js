// Runs the test vectors through web/mor.js and prints the results as JSON (used by tests/test_vectors.py).
const fs = require("fs");
const path = require("path");
const Mor = require(path.join(__dirname, "..", "web", "mor.js"));
const V = JSON.parse(fs.readFileSync(path.join(__dirname, "vectors", "vectors.json"), "utf8"));
(async () => {
  const out = { docs: [], batches: [], memos: V.memos.map((m) => Mor.parseMemo(m.memo).kind) };
  for (const d of V.documents) {
    const raw = fs.readFileSync(path.join(__dirname, "vectors", d.file));
    out.docs.push([await Mor.commit(raw, null), await Mor.commit(raw, d.salt)]);
  }
  for (const b of V.batches) {
    out.batches.push(await Promise.all(b.commitments.map((c, i) => Mor.rootFromPath(c, i, b.size, b.paths[i]))));
  }
  console.log(JSON.stringify(out));
})();
