/* mor Certificate mode: a diploma (file or pasted text) + the seal it names (txid or zreceipt) -> VALID or
 * NOT IN BATCH, checked in this browser against the issuer's seal list bundled in certificates.js.
 * The diploma is read with the File API and hashed with crypto.subtle; this file makes no network request. */
(function () {
  "use strict";
  const T = {
    en: {
      modeSeal: "Check a sealed file", modeCert: "Certificate",
      certTitle: "Check a diploma or certificate",
      certLead: "An institution sealed five diplomas in one Zcash testnet transaction. Give a diploma (its file or its text) and the seal it names (a transaction id or a receipt). This page hashes the diploma here and compares it with that batch seal. Nothing is uploaded anywhere.",
      cIssuer: "Issuer", issuerVal: (n) => `${n}, demo data`,
      cTx: "Seal transaction", cBlock: "Block", cBatch: "Batch", batchVal: (n) => `${n} diplomas, salted`,
      cKey: "Issuer's key fingerprint",
      cSample: "Example", cLoadReal: "Load the real diploma", cLoadForged: "Load a forged copy (grade changed)",
      c1: "1. Diploma", cPaste: "or paste its text",
      c2: "2. The seal it names", cRef: "Transaction id (full, or its first 8 characters) or a receipt zrcpt1…",
      cRefFile: "or open a receipt file (.zrcpt.txt or .verified.json, as in docs/receipts)",
      c3: "3. From the diploma holder", cProof: "Batch proof (.mor-proof.json)", cSalt: "or only the salt (64 hex)",
      cCheck: "Check",
      valid: "VALID", notIn: "NOT IN BATCH", cannot: "CANNOT CHECK YET",
      validLead: (i, n, h) => `This exact document is diploma ${i} of ${n} in the batch the issuer's wallet sealed in block ${h}.`,
      leaf: "This document's hash is not in that batch: the text was changed (one character is enough), the salt is wrong, or the proof belongs to another diploma.",
      otherBatch: "The proof leads to another batch root, not the one this seal holds.",
      unknownSeal: (n, fp) => `This transaction is not a seal of the issuer's wallet (the page knows its ${n} seals, key ${fp}).`,
      notMined: "This seal is not mined yet.", badProof: "This file is not a mor batch proof.",
      badSalt: "The salt must be 64 hexadecimal characters.",
      needSalt: "This batch is salted: give the proof or the salt that came with the diploma.",
      needDoc: "Give the diploma: its file or its text.", needRef: "Give the seal: a transaction id or a receipt.",
      refBad: "Not a transaction id or a zreceipt.", refUnknownPrefix: "No seal of the issuer starts with these characters.",
      refAmbiguous: "More than one seal starts with these characters; give more of them.",
      dDoc: "Document", dLeaf: "Place in the batch", leafOf: (i, n) => `${i} of ${n}`, dHash: "Hash of the document (with salt)",
      dRoot: "Batch root", dSeal: "Seal", dBlock: "Block", dKey: "Issuer's key", dVia: "Seal named by",
      via: { txid: "transaction id", prefix: "first characters of the transaction id", receipt: "zreceipt", json: "receipt file" },
      local: "Checked on this device; the diploma was not sent anywhere.",
      notProof: "VALID shows that these exact bytes are in a batch the issuer's wallet sealed by that block. It does not show that the content is true, or that the wallet belongs to a real institution: take the issuer's viewing key from its own website.",
      trust: "The seal's memo is encrypted on the chain; the page reads it from the issuer's seal list bundled with it (exported with the key above). python -m mor verify FILE --proof P --ufvk-file KEY reads it from the chain itself.",
      bytes: (name, n) => `${name}: ${n} bytes`, pasted: "pasted text", proofName: (n) => `proof: ${n}`,
      refVia: (v, tx) => `${v}: ${tx}`,
    },
    ru: {
      modeSeal: "Проверить печать", modeCert: "Диплом / сертификат",
      certTitle: "Проверить диплом или сертификат",
      certLead: "Учебное заведение запечатало пять дипломов одной транзакцией в Zcash testnet. Дайте диплом (файл или текст) и печать, на которую он ссылается (id транзакции или квитанцию). Страница считает хэш диплома здесь и сравнивает его с печатью пакета. Ничего никуда не загружается.",
      cIssuer: "Кто выдал", issuerVal: (n) => `${n}, демо-данные`,
      cTx: "Транзакция печати", cBlock: "Блок", cBatch: "Пакет", batchVal: (n) => `${n} дипломов, с солью`,
      cKey: "Отпечаток ключа выдавшего",
      cSample: "Пример", cLoadReal: "Загрузить настоящий диплом", cLoadForged: "Загрузить подделку (изменена оценка)",
      c1: "1. Диплом", cPaste: "или вставьте его текст",
      c2: "2. Печать, на которую он ссылается", cRef: "Id транзакции (целиком или первые 8 символов) или квитанция zrcpt1…",
      cRefFile: "или откройте файл квитанции (.zrcpt.txt или .verified.json, как в docs/receipts)",
      c3: "3. От владельца диплома", cProof: "Доказательство пакета (.mor-proof.json)", cSalt: "или только соль (64 hex)",
      cCheck: "Проверить",
      valid: "ДЕЙСТВИТЕЛЕН", notIn: "НЕТ В ПАКЕТЕ", cannot: "ПОКА НЕЛЬЗЯ ПРОВЕРИТЬ",
      validLead: (i, n, h) => `Именно этот документ — диплом ${i} из ${n} в пакете, который кошелёк выдавшего запечатал в блоке ${h}.`,
      leaf: "Хэша этого документа нет в этом пакете: текст изменён (хватит одного символа), соль неверна или доказательство от другого диплома.",
      otherBatch: "Доказательство ведёт к другому корню пакета, не к тому, что в этой печати.",
      unknownSeal: (n, fp) => `Эта транзакция не печать кошелька выдавшего (странице известны его печати: ${n}, ключ ${fp}).`,
      notMined: "Эта печать ещё не попала в блок.", badProof: "Этот файл не доказательство пакета mor.",
      badSalt: "Соль — это 64 шестнадцатеричных символа.",
      needSalt: "Пакет запечатан с солью: дайте доказательство или соль, выданные вместе с дипломом.",
      needDoc: "Дайте диплом: файл или его текст.", needRef: "Дайте печать: id транзакции или квитанцию.",
      refBad: "Это не id транзакции и не квитанция zreceipt.", refUnknownPrefix: "Ни одна печать выдавшего не начинается с этих символов.",
      refAmbiguous: "С этих символов начинается больше одной печати; дайте больше символов.",
      dDoc: "Документ", dLeaf: "Место в пакете", leafOf: (i, n) => `${i} из ${n}`, dHash: "Хэш документа (с солью)",
      dRoot: "Корень пакета", dSeal: "Печать", dBlock: "Блок", dKey: "Ключ выдавшего", dVia: "Печать указана через",
      via: { txid: "id транзакции", prefix: "первые символы id транзакции", receipt: "zreceipt", json: "файл квитанции" },
      local: "Проверено на этом устройстве; диплом никуда не отправлялся.",
      notProof: "ДЕЙСТВИТЕЛЕН значит: именно эти байты есть в пакете, который кошелёк выдавшего запечатал к этому блоку. Это не доказывает, что содержание правдиво или что кошелёк принадлежит настоящему учреждению: берите ключ просмотра выдавшего с его собственного сайта.",
      trust: "Мемо печати в блокчейне зашифровано; страница берёт его из списка печатей выдавшего, встроенного в неё (выгружен с ключом выше). python -m mor verify FILE --proof P --ufvk-file KEY читает его из самой цепочки.",
      bytes: (name, n) => `${name}: ${n} байт`, pasted: "вставленный текст", proofName: (n) => `доказательство: ${n}`,
      refVia: (v, tx) => `${v}: ${tx}`,
    },
    kk: {
      modeSeal: "Мөрді тексеру", modeCert: "Диплом / сертификат",
      certTitle: "Диплом не сертификатты тексеру",
      certLead: "Оқу орны бес дипломды Zcash testnet-тегі бір транзакциямен мөрледі. Дипломды (файлын не мәтінін) және ол сілтейтін мөрді (транзакция id-і не түбіртек) беріңіз. Бет дипломның хэшін осында есептеп, топтама мөрімен салыстырады. Ештеңе ешқайда жүктелмейді.",
      cIssuer: "Берген ұйым", issuerVal: (n) => `${n}, демо деректер`,
      cTx: "Мөр транзакциясы", cBlock: "Блок", cBatch: "Топтама", batchVal: (n) => `${n} диплом, тұзбен`,
      cKey: "Берушінің кілт ізі",
      cSample: "Мысал", cLoadReal: "Шынайы дипломды жүктеу", cLoadForged: "Жалған көшірмені жүктеу (баға өзгертілген)",
      c1: "1. Диплом", cPaste: "немесе мәтінін қойыңыз",
      c2: "2. Ол сілтейтін мөр", cRef: "Транзакция id-і (толық не алғашқы 8 таңбасы) немесе zrcpt1… түбіртегі",
      cRefFile: "немесе түбіртек файлын ашыңыз (.zrcpt.txt не .verified.json, docs/receipts ішіндегідей)",
      c3: "3. Диплом иесінен", cProof: "Топтама дәлелі (.mor-proof.json)", cSalt: "немесе тек тұз (64 hex)",
      cCheck: "Тексеру",
      valid: "ЖАРАМДЫ", notIn: "ТОПТАМАДА ЖОҚ", cannot: "ӘЗІРГЕ ТЕКСЕРУ МҮМКІН ЕМЕС",
      validLead: (i, n, h) => `Дәл осы құжат — берушінің әмияны ${h} блокта мөрлеген топтамадағы ${n} дипломның ${i}-сі.`,
      leaf: "Бұл құжаттың хэші ол топтамада жоқ: мәтін өзгертілген (бір таңба жеткілікті), тұз қате, не дәлел басқа дипломдікі.",
      otherBatch: "Дәлел бұл мөрдегі түбірге емес, басқа топтама түбіріне апарады.",
      unknownSeal: (n, fp) => `Бұл транзакция берушінің әмиянының мөрі емес (бетке оның ${n} мөрі белгілі, кілт ${fp}).`,
      notMined: "Бұл мөр әлі блокқа түспеген.", badProof: "Бұл файл mor топтама дәлелі емес.",
      badSalt: "Тұз 64 он алтылық таңбадан тұрады.",
      needSalt: "Топтама тұзбен мөрленген: дипломмен бірге берілген дәлелді не тұзды беріңіз.",
      needDoc: "Дипломды беріңіз: файлын не мәтінін.", needRef: "Мөрді беріңіз: транзакция id-і не түбіртек.",
      refBad: "Бұл транзакция id-і де, zreceipt түбіртегі де емес.", refUnknownPrefix: "Берушінің бірде-бір мөрі бұл таңбалардан басталмайды.",
      refAmbiguous: "Бұл таңбалардан бірнеше мөр басталады; көбірек таңба беріңіз.",
      dDoc: "Құжат", dLeaf: "Топтамадағы орны", leafOf: (i, n) => `${n} ішінен ${i}`, dHash: "Құжат хэші (тұзбен)",
      dRoot: "Топтама түбірі", dSeal: "Мөр", dBlock: "Блок", dKey: "Берушінің кілті", dVia: "Мөр көрсетілген жолы",
      via: { txid: "транзакция id-і", prefix: "транзакция id-інің алғашқы таңбалары", receipt: "zreceipt", json: "түбіртек файлы" },
      local: "Осы құрылғыда тексерілді; диплом ешқайда жіберілмеді.",
      notProof: "ЖАРАМДЫ дегені: дәл осы байттар берушінің әмияны сол блокқа дейін мөрлеген топтамада бар. Бұл мазмұнның шындығын не әмиянның нақты мекемеге тиесілі екенін дәлелдемейді: берушінің көру кілтін оның өз сайтынан алыңыз.",
      trust: "Мөрдің мемосы блокчейнде шифрланған; бет оны өзіне енгізілген берушінің мөрлер тізімінен алады (жоғарыдағы кілтпен экспортталған). python -m mor verify FILE --proof P --ufvk-file KEY оны тізбектің өзінен оқиды.",
      bytes: (name, n) => `${name}: ${n} байт`, pasted: "қойылған мәтін", proofName: (n) => `дәлел: ${n}`,
      refVia: (v, tx) => `${v}: ${tx}`,
    },
  };
  const CX = window.MOR_CERTS;
  const Mor = window.Mor;
  const $ = (id) => document.getElementById(id);
  if (!CX || !Mor || !$("panelCert")) return;
  const known = CX.seals.seals.map((s) => s.txid);
  const registry = { seals: CX.seals, batches: CX.batches };
  const st = { bytes: null, name: "", fromText: false, proof: null, proofName: "", asked: false, last: null };
  let lang = T[document.documentElement.lang] ? document.documentElement.lang : "en";

  function t(k, ...a) { const v = T[lang][k]; return typeof v === "function" ? v(...a) : v; }
  function el(tag, text, cls) { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; }
  const short = (tx) => `${tx.slice(0, 8)}…${tx.slice(-4)}`;

  /* --- the three modes, as tabs; #certificate and #grants open theirs directly --------------------------------- */
  const tabs = [$("tabSeal"), $("tabCert"), $("tabGrants")].filter(Boolean);
  const HASHES = ["", "#certificate", "#grants"];
  function select(n, focus) {
    tabs.forEach((b, i) => {
      const on = i === n;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
      $(b.getAttribute("aria-controls")).hidden = !on;
    });
    if (focus) tabs[n].focus();
  }
  const fromHash = () => Math.max(0, HASHES.indexOf(location.hash));
  tabs.forEach((b, i) => {
    b.addEventListener("click", () => {
      select(i);
      history.replaceState(null, "", i ? HASHES[i] : location.pathname + location.search);
    });
    b.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      const j = (i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length;
      tabs[j].click();
      tabs[j].focus();
    });
  });
  window.addEventListener("hashchange", () => select(fromHash()));

  /* --- inputs ------------------------------------------------------------------------------------------------ */
  function candidates() {
    if (!st.fromText) return st.bytes ? [st.bytes] : [];
    const text = $("cText").value.replace(/\r\n/g, "\n");
    if (!text.trim()) return [];
    const enc = new TextEncoder();
    const out = [enc.encode(text)];
    if (text.endsWith("\n")) out.push(enc.encode(text.replace(/\n+$/, "")));
    else out.push(enc.encode(text + "\n"));
    return out;
  }

  function sample(forged) {
    const d = CX.docs[Number($("cSample").value) || 0];
    let bytes = Mor.fromB64(d.b64);
    if (forged) bytes = Mor.tamper(bytes, d.forged.find, d.forged.replace);
    $("cFile").value = "";
    $("cText").value = new TextDecoder().decode(bytes);
    st.bytes = null; st.fromText = true; st.name = d.name;
    $("cRef").value = CX.txid;
    $("cProof").value = "";
    $("cSalt").value = "";
    st.proof = d.proof; st.proofName = d.name + ".mor-proof.json";
    st.asked = true;
    run(true);
  }

  async function onFile(f) {
    if (!f) return;
    st.bytes = new Uint8Array(await f.arrayBuffer());
    st.name = f.name; st.fromText = false;
    $("cText").value = "";
    run();
  }

  async function onRefFile(f) {
    if (!f) return;
    let text = (await f.text()).trim();
    if (text.startsWith("{")) { try { text = JSON.stringify({ txid: JSON.parse(text).txid }); } catch { /* left as is: the check says why */ } }
    $("cRef").value = text;
    run();
  }

  async function onProof(f) {
    st.proof = null; st.proofName = "";
    if (!f) { run(); return; }
    try { st.proof = JSON.parse(await f.text()); } catch { st.proof = { format: "unreadable" }; }
    st.proofName = f.name;
    run();
  }

  /* --- result -------------------------------------------------------------------------------------------------- */
  function infos() {
    const c = candidates();
    $("cFileInfo").textContent = c.length ? t("bytes", st.fromText ? t("pasted") : st.name, c[0].length) : "";
    $("cProofInfo").textContent = st.proof ? t("proofName", st.proofName) : "";
    const ref = $("cRef").value.trim() ? Mor.parseSealRef($("cRef").value, known) : null;
    $("cRefInfo").textContent = ref && !ref.error ? t("refVia", t("via")[ref.via], ref.txid) : "";
  }

  function box(kind, verdict, title) {
    const b = $("certResult");
    b.className = kind;
    b.dataset.verdict = verdict;
    b.replaceChildren(el("h3", title));
    return b;
  }

  function details(b, r, ref) {
    const dl = el("dl");
    const row = (k, v) => dl.append(el("dt", k), el("dd", v));
    const c = candidates();
    row(t("dDoc"), t("bytes", st.fromText ? t("pasted") : st.name, c.length ? c[0].length : 0));
    if (r.index !== null && r.size) row(t("dLeaf"), t("leafOf", r.index + 1, r.size));
    if (r.commitment) row(t("dHash"), r.commitment);
    if (r.root) row(t("dRoot"), r.root);
    if (r.seal) {
      row(t("dSeal"), r.seal.txid);
      if (r.seal.height) row(t("dBlock"), `${r.seal.height} (${r.seal.time})`);
    }
    if (r.issuer) row(t("dKey"), r.issuer);
    row(t("dVia"), t("via")[ref.via]);
    b.append(dl);
  }

  let seq = 0;
  async function run(focus) {
    infos();
    const b = $("certResult");
    const c = candidates();
    const refText = $("cRef").value;
    if (!st.asked) { b.className = ""; b.replaceChildren(); return; }
    if (!c.length) { box("info", "", t("cannot")).append(el("p", t("needDoc"))); return; }
    if (!refText.trim()) { box("info", "", t("cannot")).append(el("p", t("needRef"))); return; }
    const ref = Mor.parseSealRef(refText, known);
    if (ref.error) {
      const msg = ref.error === "unknownPrefix" ? t("refUnknownPrefix") : ref.error === "ambiguous" ? t("refAmbiguous") : t("refBad");
      box("bad", "NOT_IN_BATCH", t("notIn")).append(el("p", msg));
      return;
    }
    const my = ++seq;
    const r = await Mor.verifyCertificate(c, ref, { proof: st.proof, salt: $("cSalt").value }, registry);
    if (my !== seq) return;
    st.last = r;
    if (r.valid) {
      const out = box("ok", "VALID", t("valid"));
      out.append(el("p", t("validLead", r.index === null ? 1 : r.index + 1, r.size || 1, r.seal.height)));
      details(out, r, ref);
      out.append(el("p", t("local"), "note"), el("p", t("notProof"), "note"), el("p", t("trust"), "note"));
    } else if (r.reason === "needSalt" || r.reason === "badSalt") {
      box("info", "", t("cannot")).append(el("p", t(r.reason)));
    } else {
      const out = box("bad", "NOT_IN_BATCH", t("notIn"));
      out.append(el("p", r.reason === "unknownSeal" ? t("unknownSeal", known.length, CX.issuerKeyFingerprint) : t(r.reason)));
      details(out, r, ref);
      out.append(el("p", t("local"), "note"));
    }
    if (focus) b.focus();
  }

  function applyLang() {
    lang = T[document.documentElement.lang] ? document.documentElement.lang : "en";
    document.querySelectorAll("[data-c18n]").forEach((n) => { n.textContent = t(n.dataset.c18n); });
    $("cIssuer").textContent = t("issuerVal", CX.issuer);
    const a = $("cTx");
    a.href = CX.explorerTx; a.textContent = CX.txid;
    $("cBlock").textContent = `${CX.height} (${CX.time})`;
    $("cBatch").textContent = t("batchVal", CX.size);
    $("cKey").textContent = `${CX.issuerKeyFingerprint} (${CX.issuerKeyFile})`;
    const sel = $("cSample"), keep = sel.value;
    sel.replaceChildren(...CX.docs.map((d, i) => { const o = el("option", `${d.graduate} — ${d.name}`); o.value = String(i); return o; }));
    sel.value = keep || "0";
    run();
  }

  $("cLoadReal").addEventListener("click", () => sample(false));
  $("cLoadForged").addEventListener("click", () => sample(true));
  $("cFile").addEventListener("change", (e) => onFile(e.target.files[0]));
  $("cText").addEventListener("input", () => { st.fromText = true; st.bytes = null; $("cFile").value = ""; run(); });
  $("cRef").addEventListener("input", () => run());
  $("cRefFile").addEventListener("change", (e) => onRefFile(e.target.files[0]));
  $("cProof").addEventListener("change", (e) => onProof(e.target.files[0]));
  $("cSalt").addEventListener("input", () => run());
  $("cCheck").addEventListener("click", () => { st.asked = true; run(true); });
  new MutationObserver(applyLang).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
  applyLang();
  select(fromHash());
})();
