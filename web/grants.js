/* mor Grants and funds mode: seals 9 to 12 re-checked in this browser, the same rules as mor/grants.py
 * (grant-check) and mor/funds.py (funds-check with a zreceipt). The data is bundled in records.js; the page
 * hashes it with crypto.subtle and makes no network request. Runs in a page and in Node (tests/grants_check.js). */
(function (root) {
  "use strict";
  const Mor = root.Mor || (typeof require === "function" ? require("./mor.js") : null);
  const SCALE = 100000000n;

  function fromB64(s) {
    if (typeof atob === "function") return Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
    return new Uint8Array(Buffer.from(s, "base64"));
  }
  /** "120.00" -> 12000000000n (8 decimals, as mor/grants.py _amount); null if not an amount. */
  function amount(text) {
    const m = /^(\d+)(?:\.(\d{1,8}))?$/.exec(String(text).trim());
    if (!m) return null;
    return BigInt(m[1]) * SCALE + BigInt((m[2] || "").padEnd(8, "0"));
  }
  /** 12000000000n -> "120.00" (at least 2 decimals, like the report). */
  function fmt(v) {
    const whole = v / SCALE, frac = (v % SCALE).toString().padStart(8, "0").replace(/0+$/, "");
    return `${whole}.${frac.padEnd(2, "0")}`;
  }
  function replaceBytes(bytes, find, replace) {
    const text = new TextDecoder().decode(bytes);
    if (!text.includes(find)) throw new Error("edit does not apply");
    return new TextEncoder().encode(text.replace(find, replace));
  }

  /** grant-check against the published seal list. opts.receipts: {file: bytes} replacing receipt files,
   *  opts.reportedTotal: replaces the report's total. */
  async function checkReport(G, opts) {
    opts = opts || {};
    const rep = G.report;
    const approved = {};
    for (const [k, v] of Object.entries(rep.approved)) approved[k] = amount(v);
    const reported = amount(opts.reportedTotal !== undefined ? opts.reportedTotal : rep.reported_total);
    const seen = {};
    const spends = [];
    for (const s of G.spends) {
      const recBytes = fromB64(s.recordB64);
      const rec = JSON.parse(new TextDecoder().decode(recBytes));
      const receipt = (opts.receipts && opts.receipts[rec.receipt_file]) || fromB64(s.receiptB64);
      const problems = [];
      if (rec.format !== "mor-grant-spend/1") problems.push("format");
      if (rec.grant_id !== rep.grant_id) problems.push("grant");
      if (rec.currency !== rep.currency) problems.push("currency");
      if (!(rec.line in approved)) problems.push("line");
      const receiptHash = await Mor.commit(receipt, null);
      if (receiptHash !== rec.receipt_sha256) problems.push("receipt");
      else if (seen[receiptHash]) problems.push("twice");
      else seen[receiptHash] = s.record;
      const c = await Mor.commit(recBytes, s.salt);
      const seal = G.seals.seals.find((x) => { const m = Mor.parseMemo(x.memo); return m.kind === "salted" && m.digest === c; });
      if (!seal) problems.push("unsealed");
      spends.push({ record: s.record, receiptFile: rec.receipt_file, line: rec.line, amount: amount(rec.amount),
                    ok: problems.length === 0, problems, commitment: c, receiptHash,
                    seal: seal ? { txid: seal.txid, height: seal.height, time: seal.time } : null });
    }
    const byLine = {};
    for (const s of spends) if (s.ok) byLine[s.line] = (byLine[s.line] || 0n) + s.amount;
    const lines = Object.keys(approved).map((k) => {
      const spent = byLine[k] || 0n;
      return { line: k, spent, cap: approved[k], ok: spent <= approved[k] };
    });
    const total = Object.values(byLine).reduce((a, b) => a + b, 0n);
    const totalOk = total === reported;
    const ok = spends.every((s) => s.ok) && lines.every((l) => l.ok) && totalOk;
    return { ok, spends, lines, total, reported, totalOk, currency: rep.currency };
  }

  /** funds-check with a zreceipt: the memo is the salted seal of the claim, value >= threshold, the challenge. */
  async function checkFunds(F, opts) {
    opts = opts || {};
    let bytes = fromB64(F.claimB64);
    if (opts.threshold !== undefined) {
      const c = JSON.parse(new TextDecoder().decode(bytes));
      bytes = replaceBytes(bytes, `"threshold_zat": ${c.threshold_zat}`, `"threshold_zat": ${opts.threshold}`);
    }
    const claim = JSON.parse(new TextDecoder().decode(bytes));
    const challenge = opts.challenge !== undefined ? opts.challenge : F.challenge;
    const c = await Mor.commit(bytes, F.salt);
    const m = Mor.parseMemo(F.zreceipt.memo);
    const value = Number(F.zreceipt.value_zat), threshold = Number(claim.threshold_zat);
    const checks = [
      { id: "memo", ok: m.kind === "salted" && m.digest === c },
      { id: "value", ok: value >= threshold, value, threshold },
      { id: "challenge", ok: claim.challenge === challenge, challenge: claim.challenge, asked: challenge },
    ];
    return { ok: checks.every((x) => x.ok), checks, txid: F.zreceipt.txid, height: F.height, value, threshold,
             commitment: c };
  }

  const MorRecords = { checkReport, checkFunds, amount, fmt, replaceBytes, fromB64 };
  if (typeof module !== "undefined" && module.exports) { module.exports = MorRecords; return; }
  root.MorRecords = MorRecords;

  /* --- the page ------------------------------------------------------------------------------------------------ */
  const T = {
    en: {
      modeGrants: "Grants & funds",
      gTitle: "Grant expenditure: match sealed spends with the approved budget",
      gLead: "A grantee sealed one record per spend (grant, budget line, amount, the hash of the invoice) on Zcash testnet. The reviewer checks that every invoice is the file its sealed record names, every line stays within its approved amount and the sealed amounts add up to the reported total. Demo grant and invoices; the three seals are real.",
      gGrant: "Grant", gMilestone: "Milestone", gTotal: "Reported total", gSeals: "Spend seals",
      gCheck: "Check the milestone report", gEdit: "Edit one invoice (900.00 → 1900.00 USD)", gRaise: "Raise the reported total (3020.00 → 3500.00)",
      fTitle: "Proof of funds: a threshold shown to one verifier",
      fLead: "The verifier chose a challenge and a threshold of 0.005 TAZ. The wallet sealed a claim carrying that challenge in a self-send worth exactly the threshold, which it can only make if it controls at least that much plus the fee. The verifier gets the claim, its salt and a zreceipt of that one output, nothing else of the wallet.",
      fThreshold: "Threshold", fChallenge: "Verifier's challenge", fVerifier: "Verifier", fTx: "Seal transaction",
      fCheck: "Check as the verifier", fOther: "Check with another verifier's challenge", fRaise: "Raise the threshold in the claim (×10)",
      matched: "MATCHED", mismatch: "MISMATCH", shown: "FUNDS SHOWN", notShown: "NOT SHOWN",
      spendOk: (a, c, l, tx, h) => `${a} ${c} on '${l}', invoice matches; record sealed in tx ${tx}… at block ${h}`,
      why: { format: "not a spend record", grant: "record is for another grant", currency: "record is in another currency",
             line: "budget line is not approved", receipt: "the invoice is not the file the sealed record names (sha256 differs)",
             twice: "the same invoice was already claimed", unsealed: "the record is not sealed by the grantee's wallet" },
      lineRow: (l, s, c, cur, ok) => `line '${l}': ${s} of ${c} ${cur} approved${ok ? "" : " (OVER BUDGET)"}`,
      totalRow: (r, t, cur, ok) => `reported total ${r} ${cur}; sealed and matching spends add up to ${t} ${cur}${ok ? "" : " (DIFFERENT)"}`,
      gNote: "A seal shows each record existed unchanged by its block; it does not show that the invoice is genuine or the money reached that vendor.",
      fMemo: (ok) => ok ? "the output's memo is the salted seal of this claim" : "the output's memo is not a seal of this claim",
      fValue: (v, t, ok) => `output value ${v} zat ${ok ? ">=" : "<"} threshold ${t} zat`,
      fChal: (ok) => ok ? "the claim carries your challenge" : "the claim carries a different challenge (replayed?)",
      fShown: (z, h, tx) => `at least ${z} TAZ was controlled at block ${h} (tx ${tx}…)`,
      fNote: "Not proven: that the funds are still held after that block, the wallet's full balance, or who owns the wallet; a zreceipt alone does not show who sent the transaction (the viewing-key route does).",
      local: "Checked on this device from the files bundled with the page; nothing was sent anywhere.",
      cli: "The same check on the command line:", log: "Live run log:",
    },
    ru: {
      modeGrants: "Гранты и средства",
      gTitle: "Расходы гранта: запечатанные траты против утверждённого бюджета",
      gLead: "Получатель гранта запечатал по одной записи на каждую трату (грант, статья бюджета, сумма, хэш счёта) в Zcash testnet. Проверяющий смотрит, что каждый счёт — тот самый файл, который назван в запечатанной записи, каждая статья в пределах утверждённой суммы, а запечатанные суммы дают заявленный итог. Грант и счета демонстрационные; три печати настоящие.",
      gGrant: "Грант", gMilestone: "Этап", gTotal: "Заявленный итог", gSeals: "Печати трат",
      gCheck: "Проверить отчёт по этапу", gEdit: "Изменить один счёт (900.00 → 1900.00 USD)", gRaise: "Завысить итог (3020.00 → 3500.00)",
      fTitle: "Подтверждение средств: порог для одного проверяющего",
      fLead: "Проверяющий выбрал вызов и порог 0.005 TAZ. Кошелёк запечатал заявление с этим вызовом в переводе самому себе ровно на сумму порога: такой перевод возможен, только если у кошелька есть не меньше этой суммы плюс комиссия. Проверяющий получает заявление, его соль и zreceipt одного этого выхода, больше ничего о кошельке.",
      fThreshold: "Порог", fChallenge: "Вызов проверяющего", fVerifier: "Проверяющий", fTx: "Транзакция печати",
      fCheck: "Проверить как проверяющий", fOther: "Проверить с вызовом другого проверяющего", fRaise: "Завысить порог в заявлении (×10)",
      matched: "СОВПАДАЕТ", mismatch: "НЕ СОВПАДАЕТ", shown: "СРЕДСТВА ПОКАЗАНЫ", notShown: "НЕ ПОКАЗАНО",
      spendOk: (a, c, l, tx, h) => `${a} ${c} по статье '${l}', счёт совпадает; запись запечатана в tx ${tx}… в блоке ${h}`,
      why: { format: "это не запись о трате", grant: "запись относится к другому гранту", currency: "запись в другой валюте",
             line: "статья бюджета не утверждена", receipt: "счёт — не тот файл, что назван в запечатанной записи (sha256 другой)",
             twice: "этот счёт уже заявлен", unsealed: "запись не запечатана кошельком получателя гранта" },
      lineRow: (l, s, c, cur, ok) => `статья '${l}': ${s} из ${c} ${cur} утверждённых${ok ? "" : " (ПЕРЕРАСХОД)"}`,
      totalRow: (r, t, cur, ok) => `заявлено ${r} ${cur}; запечатанные и совпавшие траты дают ${t} ${cur}${ok ? "" : " (РАСХОЖДЕНИЕ)"}`,
      gNote: "Печать показывает, что запись существовала без изменений к своему блоку; она не доказывает, что счёт подлинный и деньги дошли до этого поставщика.",
      fMemo: (ok) => ok ? "мемо выхода — солёная печать этого заявления" : "мемо выхода — не печать этого заявления",
      fValue: (v, t, ok) => `сумма выхода ${v} zat ${ok ? ">=" : "<"} порога ${t} zat`,
      fChal: (ok) => ok ? "в заявлении ваш вызов" : "в заявлении другой вызов (повтор?)",
      fShown: (z, h, tx) => `в блоке ${h} под контролем было не меньше ${z} TAZ (tx ${tx}…)`,
      fNote: "Не доказано: что средства всё ещё есть после этого блока, полный баланс кошелька и кому он принадлежит; один zreceipt не показывает, кто отправил транзакцию (это показывает путь с ключом просмотра).",
      local: "Проверено на этом устройстве по файлам, встроенным в страницу; ничего никуда не отправлялось.",
      cli: "Та же проверка в командной строке:", log: "Журнал живого прогона:",
    },
    kk: {
      modeGrants: "Гранттар мен қаражат",
      gTitle: "Грант шығыстары: мөрленген шығындар мен бекітілген бюджет",
      gLead: "Грант алушы әр шығынға бір жазбадан (грант, бюджет бабы, сома, шот хэші) Zcash testnet-те мөрледі. Тексеруші әр шоттың мөрленген жазбада аталған файл екенін, әр баптың бекітілген сомадан аспайтынын және мөрленген сомалар мәлімделген қорытындыға тең екенін тексереді. Грант пен шоттар демо; үш мөр шынайы.",
      gGrant: "Грант", gMilestone: "Кезең", gTotal: "Мәлімделген қорытынды", gSeals: "Шығын мөрлері",
      gCheck: "Кезең есебін тексеру", gEdit: "Бір шотты өзгерту (900.00 → 1900.00 USD)", gRaise: "Қорытындыны көбейту (3020.00 → 3500.00)",
      fTitle: "Қаражатты растау: бір тексерушіге арналған шек",
      fLead: "Тексеруші сын-тегеурін мен 0.005 TAZ шегін таңдады. Әмиян сол сын-тегеуріні бар мәлімдемені дәл шек сомасындағы өзіне аударымда мөрледі: мұндай аударым әмиянда кемінде осы сома мен комиссия болғанда ғана мүмкін. Тексеруші мәлімдемені, оның тұзын және сол бір шығыстың zreceipt-ін алады, әмиян туралы басқа ештеңе емес.",
      fThreshold: "Шек", fChallenge: "Тексерушінің сын-тегеуріні", fVerifier: "Тексеруші", fTx: "Мөр транзакциясы",
      fCheck: "Тексеруші ретінде тексеру", fOther: "Басқа тексерушінің сын-тегеурінімен тексеру", fRaise: "Мәлімдемедегі шекті көбейту (×10)",
      matched: "СӘЙКЕС", mismatch: "СӘЙКЕС ЕМЕС", shown: "ҚАРАЖАТ КӨРСЕТІЛДІ", notShown: "КӨРСЕТІЛМЕДІ",
      spendOk: (a, c, l, tx, h) => `'${l}' бабы бойынша ${a} ${c}, шот сәйкес; жазба ${h} блоктағы tx ${tx}… ішінде мөрленген`,
      why: { format: "бұл шығын жазбасы емес", grant: "жазба басқа грантқа тиесілі", currency: "жазба басқа валютада",
             line: "бюджет бабы бекітілмеген", receipt: "шот мөрленген жазбада аталған файл емес (sha256 басқа)",
             twice: "бұл шот бұрын мәлімделген", unsealed: "жазбаны грант алушының әмияны мөрлемеген" },
      lineRow: (l, s, c, cur, ok) => `'${l}' бабы: бекітілген ${c} ${cur} ішінен ${s}${ok ? "" : " (АРТЫҚ ШЫҒЫН)"}`,
      totalRow: (r, t, cur, ok) => `мәлімделгені ${r} ${cur}; мөрленген әрі сәйкес шығындар ${t} ${cur}${ok ? "" : " (АЙЫРМАШЫЛЫҚ)"}`,
      gNote: "Мөр әр жазбаның өз блогына дейін өзгеріссіз болғанын көрсетеді; шоттың шынайы екенін не ақшаның сол жеткізушіге жеткенін дәлелдемейді.",
      fMemo: (ok) => ok ? "шығыстың мемосы — осы мәлімдеменің тұзды мөрі" : "шығыстың мемосы бұл мәлімдеменің мөрі емес",
      fValue: (v, t, ok) => `шығыс сомасы ${v} zat ${ok ? ">=" : "<"} шек ${t} zat`,
      fChal: (ok) => ok ? "мәлімдемеде сіздің сын-тегеуріңіз бар" : "мәлімдемеде басқа сын-тегеурін (қайталау?)",
      fShown: (z, h, tx) => `${h} блокта кемінде ${z} TAZ бақылауда болды (tx ${tx}…)`,
      fNote: "Дәлелденбейді: қаражаттың сол блоктан кейін де бар екені, әмиянның толық балансы және оның кімдікі екені; жалғыз zreceipt транзакцияны кім жібергенін көрсетпейді (оны көру кілті жолы көрсетеді).",
      local: "Бетке енгізілген файлдар бойынша осы құрылғыда тексерілді; ештеңе ешқайда жіберілмеді.",
      cli: "Командалық жолдағы дәл сол тексеру:", log: "Тірі іске қосу журналы:",
    },
  };
  const R = root.MOR_RECORDS;
  const $ = (id) => document.getElementById(id);
  if (!R || !Mor || typeof document === "undefined" || !$("panelGrants")) return;
  let lang = T[document.documentElement.lang] ? document.documentElement.lang : "en";
  const last = { g: null, f: null };

  function t(k, ...a) { const v = T[lang][k]; return typeof v === "function" ? v(...a) : v; }
  function el(tag, text, cls) { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; }
  function link(href, text) { const a = el("a", text); a.href = href; a.target = "_blank"; a.rel = "noopener noreferrer"; return a; }
  const zec = (zat) => (zat / 1e8).toFixed(8).replace(/0+$/, "").replace(/\.$/, "");

  function box(id, ok, title) {
    const b = $(id);
    b.className = "verdict " + (ok ? "ok" : "bad");
    b.dataset.verdict = ok ? "OK" : "FAIL";
    b.replaceChildren(el("h3", title));
    return b;
  }
  function lines(b, rows) {
    const ol = el("ol", undefined, "steps");
    for (const [ok, text] of rows) ol.append(el("li", text, ok ? "pass" : "fail"));
    b.append(ol);
  }
  function cmd(b, text) {
    b.append(el("p", t("cli"), "note"), el("code", text, "cmd"));
  }

  async function runGrant(kind) {
    const G = R.grant;
    const opts = {};
    if (kind === "edit") {
      const s = G.spends.find((x) => x.receiptFile === G.edit.receiptFile);
      opts.receipts = { [G.edit.receiptFile]: replaceBytes(fromB64(s.receiptB64), G.edit.find, G.edit.replace) };
    }
    if (kind === "total") opts.reportedTotal = G.totalEdit;
    last.g = kind;
    const r = await checkReport(G, opts);
    const b = box("gResult", r.ok, r.ok ? t("matched") : t("mismatch"));
    const rows = r.spends.map((s) => [s.ok, s.ok ? t("spendOk", fmt(s.amount), r.currency, s.line, s.seal.txid.slice(0, 12), s.seal.height)
                                                  : `${s.record}: ${s.problems.map((p) => t("why")[p]).join("; ")}`]);
    for (const l of r.lines) rows.push([l.ok, t("lineRow", l.line, l.spent ? fmt(l.spent) : "0", fmt(l.cap), r.currency, l.ok)]);
    rows.push([r.totalOk, t("totalRow", fmt(r.reported), fmt(r.total), r.currency, r.totalOk)]);
    lines(b, rows);
    b.append(el("p", t("gNote"), "note"), el("p", t("local"), "note"));
    cmd(b, G.command);
  }

  async function runFunds(kind) {
    const F = R.funds;
    const opts = {};
    if (kind === "other") opts.challenge = F.otherChallenge;
    if (kind === "raise") opts.threshold = F.raisedThreshold;
    last.f = kind;
    const r = await checkFunds(F, opts);
    const b = box("fResult", r.ok, r.ok ? t("shown") : t("notShown"));
    const [m, v, c] = r.checks;
    lines(b, [[m.ok, t("fMemo", m.ok)], [v.ok, t("fValue", v.value, v.threshold, v.ok)], [c.ok, t("fChal", c.ok)]]);
    if (r.ok) b.append(el("p", t("fShown", zec(r.value), r.height, r.txid.slice(0, 12))));
    b.append(el("p", t("fNote"), "note"), el("p", t("local"), "note"));
    cmd(b, F.command);
  }

  function facts() {
    const G = R.grant, F = R.funds, rep = G.report;
    $("gGrantV").textContent = rep.grant_id;
    $("gMilestoneV").textContent = rep.milestone;
    $("gTotalV").textContent = `${rep.reported_total} ${rep.currency}`;
    const list = $("gSealsV");
    list.replaceChildren(...G.spends.map((s) => {
      const li = el("li");
      li.append(link(s.explorerTx, `${s.txid.slice(0, 8)}…${s.txid.slice(-4)}`),
                document.createTextNode(` — ${s.height}, ${s.amount} ${rep.currency} '${s.line}' (${s.receiptFile})`));
      return li;
    }));
    $("fThresholdV").textContent = `${zec(F.claim.threshold_zat)} TAZ (${F.claim.threshold_zat} zat)`;
    $("fChallengeV").textContent = F.challenge;
    $("fVerifierV").textContent = F.claim.verifier;
    const tx = $("fTxV");
    tx.replaceChildren(link(F.explorerTx, F.zreceipt.txid), document.createTextNode(` — ${F.height}`));
    const lg = $("gLog");
    lg.replaceChildren(document.createTextNode(t("log") + " "), el("code", R.runLog));
  }

  function applyLang() {
    lang = T[document.documentElement.lang] ? document.documentElement.lang : "en";
    document.querySelectorAll("[data-g18n]").forEach((n) => { n.textContent = t(n.dataset.g18n); });
    facts();
    if (last.g) runGrant(last.g);
    if (last.f) runFunds(last.f);
  }

  $("gCheck").addEventListener("click", () => runGrant("ok"));
  $("gEdit").addEventListener("click", () => runGrant("edit"));
  $("gRaise").addEventListener("click", () => runGrant("total"));
  $("fCheck").addEventListener("click", () => runFunds("ok"));
  $("fOther").addEventListener("click", () => runFunds("other"));
  $("fRaise").addEventListener("click", () => runFunds("raise"));
  new MutationObserver(applyLang).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
  applyLang();
})(typeof globalThis !== "undefined" ? globalThis : this);
