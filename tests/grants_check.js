// Runs the Grants and funds mode of the page (web/grants.js on web/records.js) under Node and prints its answers
// as JSON (tests/test_site_records.py compares them with mor grant-check and mor funds-check).
const path = require("path");
const G = require(path.join(__dirname, "..", "web", "grants.js"));
const R = require(path.join(__dirname, "..", "web", "records.js"));
const big = (k, v) => (typeof v === "bigint" ? G.fmt(v) : v);
(async () => {
  const grant = R.grant, funds = R.funds;
  const s = grant.spends.find((x) => x.receiptFile === grant.edit.receiptFile);
  const edited = G.replaceBytes(G.fromB64(s.receiptB64), grant.edit.find, grant.edit.replace);
  const out = {
    report: await G.checkReport(grant),
    editedInvoice: await G.checkReport(grant, { receipts: { [grant.edit.receiptFile]: edited } }),
    raisedTotal: await G.checkReport(grant, { reportedTotal: grant.totalEdit }),
    funds: await G.checkFunds(funds),
    otherChallenge: await G.checkFunds(funds, { challenge: funds.otherChallenge }),
    raisedThreshold: await G.checkFunds(funds, { threshold: funds.raisedThreshold }),
  };
  process.stdout.write(JSON.stringify(out, big));
})().catch((e) => { console.error(e); process.exit(1); });
