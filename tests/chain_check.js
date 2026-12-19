// Runs Mor.chainCheck (web/mor.js) with a stubbed fetch and prints its answers as JSON (tests/test_explorer.py).
// No network: every URL is answered from the job file, and every requested URL is recorded.
const fs = require("fs");
const path = require("path");
const Mor = require(path.join(__dirname, "..", "web", "mor.js"));
const job = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
(async () => {
  const out = [];
  for (const c of job.cases) {
    const asked = [];
    const fetchFn = async (url) => {
      asked.push(url);
      if (c.throws) throw new TypeError("Failed to fetch");
      const hit = c.urls[url];
      if (!hit) return { ok: false, status: 404, json: async () => ({ error: "Transaction not found" }) };
      return { ok: hit[0] >= 200 && hit[0] < 300, status: hit[0], json: async () => hit[1] };
    };
    const r = await Mor.chainCheck(c.txid, c.height, c.network, fetchFn);
    out.push({ ok: r.ok, status: r.status, steps: r.steps.map((s) => s.id + ":" + s.status), asked,
               confirmations: r.confirmations ?? null, blockTime: r.blockTime ?? null });
  }
  process.stdout.write(JSON.stringify(out));
})().catch((e) => { console.error(e); process.exit(1); });
