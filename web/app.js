/* mor web checker UI: kk / ru / en. All work happens locally (see the CSP in index.html). */
(function () {
  "use strict";
  const T = {
    en: {
      tagline: "Check that a file was sealed on Zcash and has not changed",
      private: "Your file is hashed inside this browser. Nothing is uploaded: the page is not allowed to connect anywhere.",
      step1: "1. Seal list", step1hint: "The JSON the sealer exported from a watch-only wallet: python -m mor export --ufvk-file KEY -o seals.json. A batch proof (step 3) can be checked without it.",
      step2: "2. File to check", drop: "Drop the file here or choose it",
      step3: "3. Only if you were given them", salt: "Salt (for a salted seal)", proof: "Batch proof (.mor-proof.json)",
      sealed: "Sealed, unchanged", notFound: "No matching seal", pending: "Seal sent, not mined yet",
      superseded: "Replaced by a newer version",
      existed: "Existed no later than", block: "Block", tx: "Transaction", commitment: "Commitment", batch: "Batch",
      leafOf: (i, n) => `leaf ${i} of ${n}`, conf: "Confirmations", replacedBy: "Replaced by", replaces: "Replaces",
      times: (n) => `Sealed ${n} times; the earliest counts.`,
      why: "The file changed, the salt is wrong or missing, or this key never sealed it.",
      proofBad: "The batch proof does not belong to this file (changed, or wrong proof).",
      notProof: "A seal shows that these exact bytes existed by that time and are unchanged. It does not show that the content is true, who wrote it, or who owns it.",
      seals: (n, net) => `${n} seal(s), network: ${net}`, bytes: (n) => `${n} bytes`, badList: "Not a mor seal list.",
      footer: "mor (Kazakh «мөр», seal). Same rules as the command line tool; open source.",
      inBatch: "This exact document is in the sealed batch",
      notInBatch: "This document is not the one this proof is for",
      claimed: "Sealed (the proof says)",
      claimNote: "Checked in this browser: the document is a leaf of the batch root. The transaction and block come with the proof; to confirm them against the chain, load the seal list (step 1) or run: python -m mor verify FILE --proof PROOF --ufvk-file KEY",
      noClaim: "The proof does not say where the root was sealed: load the seal list (step 1).",
      version: "Version", replacesTx: "Replaces seal", replacedByTx: "Replaced by seal",
      notMinedYet: "not mined yet", unknownPrev: "The chain names an earlier seal that is not in this list.",
      stillGenuine: (h) => `This version is superseded, but it still verifies: it existed no later than block ${h}.`,
      listWins: "The seal list was used; it overrides what the proof says.",
    },
    ru: {
      tagline: "Проверка: файл запечатан в Zcash и не изменён",
      private: "Файл хешируется прямо в браузере. Ничего не загружается: странице запрещено соединяться с сетью.",
      step1: "1. Список печатей", step1hint: "JSON, который владелец выгрузил из кошелька только для просмотра: python -m mor export --ufvk-file KEY -o seals.json. Доказательство из пакета (шаг 3) можно проверить и без него.",
      step2: "2. Файл для проверки", drop: "Перетащите файл сюда или выберите",
      step3: "3. Только если вам их дали", salt: "Соль (для печати с солью)", proof: "Доказательство из пакета (.mor-proof.json)",
      sealed: "Запечатан, не изменён", notFound: "Печать не найдена", pending: "Печать отправлена, блок ещё не добыт",
      superseded: "Заменён более новой версией",
      existed: "Существовал не позднее", block: "Блок", tx: "Транзакция", commitment: "Хеш", batch: "Пакет",
      leafOf: (i, n) => `файл ${i} из ${n}`, conf: "Подтверждений", replacedBy: "Заменён на", replaces: "Заменяет",
      times: (n) => `Запечатан ${n} раз; считается самая ранняя печать.`,
      why: "Файл изменён, соль неверная или не указана, либо этот ключ его не запечатывал.",
      proofBad: "Доказательство не относится к этому файлу (файл изменён или доказательство не то).",
      notProof: "Печать показывает, что именно эти байты существовали к этому времени и не изменились. Она не доказывает, что содержание правдиво, кто автор и кому принадлежит файл.",
      seals: (n, net) => `печатей: ${n}, сеть: ${net}`, bytes: (n) => `${n} байт`, badList: "Это не список печатей mor.",
      footer: "mor (каз. «мөр», печать). Те же правила, что у консольной программы; открытый код.",
      inBatch: "Именно этот документ входит в запечатанный пакет",
      notInBatch: "Это доказательство не для этого документа",
      claimed: "Запечатан (по данным доказательства)",
      claimNote: "Проверено в браузере: документ входит в корень пакета. Транзакция и блок указаны в доказательстве; чтобы сверить их с блокчейном, загрузите список печатей (шаг 1) или выполните: python -m mor verify FILE --proof PROOF --ufvk-file KEY",
      noClaim: "В доказательстве не указано, где запечатан корень: загрузите список печатей (шаг 1).",
      version: "Версия", replacesTx: "Заменяет печать", replacedByTx: "Заменена печатью",
      notMinedYet: "блок ещё не добыт", unknownPrev: "Цепочка называет более раннюю печать, которой нет в этом списке.",
      stillGenuine: (h) => `Эта версия заменена, но по-прежнему подтверждается: она существовала не позднее блока ${h}.`,
      listWins: "Использован список печатей; он важнее того, что написано в доказательстве.",
    },
    kk: {
      tagline: "Файлдың Zcash-та мөрленгенін және өзгермегенін тексеру",
      private: "Файл осы браузердің ішінде хештеледі. Ештеңе жүктелмейді: бетке желіге қосылуға тыйым салынған.",
      step1: "1. Мөрлер тізімі", step1hint: "Иесі тек көруге арналған әмияннан шығарған JSON: python -m mor export --ufvk-file KEY -o seals.json. Топтама дәлелін (3-қадам) онсыз да тексеруге болады.",
      step2: "2. Тексерілетін файл", drop: "Файлды осында сүйреңіз немесе таңдаңыз",
      step3: "3. Тек сізге берілсе", salt: "Тұз (тұзды мөр үшін)", proof: "Топтама дәлелі (.mor-proof.json)",
      sealed: "Мөрленген, өзгермеген", notFound: "Сәйкес мөр жоқ", pending: "Мөр жіберілді, блок әлі өндірілмеген",
      superseded: "Жаңа нұсқамен ауыстырылған",
      existed: "Кешіктірмей болған уақыт", block: "Блок", tx: "Транзакция", commitment: "Хеш", batch: "Топтама",
      leafOf: (i, n) => `${n} файлдың ${i}-сі`, conf: "Растаулар", replacedBy: "Ауыстырған", replaces: "Ауыстырады",
      times: (n) => `${n} рет мөрленген; ең ертесі есептеледі.`,
      why: "Файл өзгерген, тұз қате не берілмеген, немесе бұл кілт оны мөрлемеген.",
      proofBad: "Дәлел бұл файлға тиесілі емес (файл өзгерген немесе дәлел басқа).",
      notProof: "Мөр дәл осы байттардың сол уақытқа дейін болғанын және өзгермегенін көрсетеді. Мазмұнның шындығын, авторын немесе иесін дәлелдемейді.",
      seals: (n, net) => `мөрлер: ${n}, желі: ${net}`, bytes: (n) => `${n} байт`, badList: "Бұл mor мөрлер тізімі емес.",
      footer: "mor («мөр»). Консоль бағдарламасымен бірдей ережелер; ашық код.",
      inBatch: "Дәл осы құжат мөрленген топтамада бар",
      notInBatch: "Бұл дәлел осы құжатқа арналмаған",
      claimed: "Мөрленген (дәлелде жазылғандай)",
      claimNote: "Браузерде тексерілді: құжат топтама түбірінің бір бөлігі. Транзакция мен блок дәлелде көрсетілген; оларды блокчейнмен салыстыру үшін мөрлер тізімін жүктеңіз (1-қадам) немесе іске қосыңыз: python -m mor verify FILE --proof PROOF --ufvk-file KEY",
      noClaim: "Дәлелде түбір қай жерде мөрленгені көрсетілмеген: мөрлер тізімін жүктеңіз (1-қадам).",
      version: "Нұсқа", replacesTx: "Ауыстыратын мөр", replacedByTx: "Ауыстырған мөр",
      notMinedYet: "блок әлі өндірілмеген", unknownPrev: "Тізбекте бұл тізімде жоқ ертерек мөр аталған.",
      stillGenuine: (h) => `Бұл нұсқа ауыстырылған, бірақ әлі расталады: ${h}-блоктан кешіктірмей болған.`,
      listWins: "Мөрлер тізімі қолданылды; ол дәлелде жазылғаннан маңыздырақ.",
    },
  };
  let lang = "en";
  const pick = (navigator.language || "en").slice(0, 2);
  if (T[pick]) lang = pick;
  const $ = (id) => document.getElementById(id);
  const state = { seals: null, file: null, fileName: "", proof: null };

  function t(k, ...a) { const v = T[lang][k]; return typeof v === "function" ? v(...a) : v; }
  function el(tag, text, cls) { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; }

  function applyLang() {
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-i18n]").forEach((n) => { n.textContent = t(n.dataset.i18n); });
    document.querySelectorAll("[data-lang]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.lang === lang)));
    if (state.seals) $("sealsInfo").textContent = t("seals", state.seals.seals.length, state.seals.network);
    if (state.file) $("fileInfo").textContent = `${state.fileName} — ${t("bytes", state.file.byteLength)}`;
    run();
  }

  async function readJson(input) {
    const f = input.files[0];
    return f ? JSON.parse(await f.text()) : null;
  }

  function row(dl, k, v) { dl.append(el("dt", k), el("dd", v)); }

  async function runProofOnly(box) {
    let r;
    try {
      r = await Mor.checkProof(state.file, state.proof, $("salt").value);
    } catch (e) {
      box.className = "bad"; box.append(el("h2", t("notInBatch")), el("p", e.message)); return;
    }
    const dl = el("dl");
    if (r.inBatch) {
      box.className = "ok";
      box.append(el("h2", t("inBatch")));
      if (r.claimed) {
        row(dl, t("claimed"), `${t("block")} ${r.claimed.height}, ${r.claimed.time} UTC` + (r.claimed.network ? ` (${r.claimed.network})` : ""));
        row(dl, t("tx"), r.claimed.txid);
      }
      row(dl, t("batch"), `${r.root} (${t("leafOf", r.index + 1, r.size)})`);
    } else {
      box.className = "bad";
      box.append(el("h2", t("notInBatch")), el("p", t("proofBad")));
    }
    row(dl, t("commitment"), r.commitment);
    box.append(dl);
    if (r.inBatch) box.append(el("p", r.claimed ? t("claimNote") : t("noClaim"), "note"));
    box.append(el("p", t("notProof"), "note"));
  }

  async function run() {
    const box = $("result");
    if (!state.file || (!state.seals && !state.proof)) { box.style.display = "none"; return; }
    box.replaceChildren();
    box.style.display = "block";
    if (!state.seals) return runProofOnly(box);
    let r;
    try {
      r = await Mor.check(state.file, state.seals, { salt: $("salt").value, proof: state.proof });
    } catch (e) {
      box.className = "bad"; box.append(el("h2", t("notFound")), el("p", e.message)); return;
    }
    const dl = el("dl");
    if (r.found) {
      const f = r.first;
      box.className = r.supersededBy.length ? "bad" : "ok";
      box.append(el("h2", r.supersededBy.length ? t("superseded") : t("sealed")));
      row(dl, t("existed"), `${f.time} UTC`);
      row(dl, t("block"), String(f.height));
      row(dl, t("tx"), f.txid);
      row(dl, t("conf"), String(f.confirmations));
      if (r.batch) row(dl, t("batch"), `${r.batch.root} (${t("leafOf", r.batch.index + 1, r.batch.size)})`);
    } else {
      box.className = "bad";
      box.append(el("h2", r.pending && r.pending.length ? t("pending") : t("notFound")));
      box.append(el("p", r.proofMismatch ? t("proofBad") : t("why")));
    }
    row(dl, t("commitment"), r.commitment);
    for (const s of r.supersededBy || []) row(dl, t("replacedBy"), `${s.newDigest} (${t("block")} ${s.height})`);
    for (const s of r.replaces || []) row(dl, t("replaces"), s.oldDigest);
    const v = r.version;
    if (v) {
      row(dl, t("version"), String(v.number));
      for (const p of v.replaces) row(dl, t("replacesTx"), p.txid || p.digest);
      for (const n of v.replaced_by) row(dl, t("replacedByTx"), `${n.txid} (${n.height === null ? t("notMinedYet") : t("block") + " " + n.height})`);
    }
    box.append(dl);
    if (v && v.predecessor_unknown) box.append(el("p", t("unknownPrev"), "note"));
    if (v && v.superseded && r.first) box.append(el("p", t("stillGenuine", r.first.height), "note"));
    if (r.hits && r.hits.length > 1) box.append(el("p", t("times", r.hits.length), "note"));
    if (state.proof && state.proof.sealed) box.append(el("p", t("listWins"), "note"));
    box.append(el("p", t("notProof"), "note"));
  }

  async function setFile(f) {
    if (!f) return;
    state.file = await f.arrayBuffer();
    state.fileName = f.name;
    applyLang();
  }

  document.querySelectorAll("[data-lang]").forEach((b) => b.addEventListener("click", () => { lang = b.dataset.lang; applyLang(); }));
  $("seals").addEventListener("change", async (e) => {
    try {
      const doc = await readJson(e.target);
      if (!doc || doc.format !== "mor-seals/1") throw new Error();
      state.seals = doc;
    } catch { state.seals = null; $("sealsInfo").textContent = t("badList"); }
    applyLang();
  });
  $("file").addEventListener("change", (e) => setFile(e.target.files[0]));
  $("proof").addEventListener("change", async (e) => { try { state.proof = await readJson(e.target); } catch { state.proof = null; } run(); });
  $("salt").addEventListener("input", run);
  const drop = $("drop");
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); setFile(e.dataTransfer.files[0]); });
  applyLang();
})();
