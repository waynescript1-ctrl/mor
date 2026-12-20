/* mor story: the first 20 seconds of the page, built only from data bundled in certificates.js.
 * Scene 1 is the real diploma batch seal (txid, block, time); scene 2 the forged copy the Certificate tab also
 * offers (one grade, one character); scene 3 both checked here and now with Mor.verifyCertificate, the code of
 * the Certificate tab; scene 4 the departments' viewing-key matrix as the run of examples/departments recorded
 * it; scene 5 links to check it without this page. Plays once by itself (not with reduced motion), can be
 * paused, stepped with the buttons or the arrow keys, and skipped. Makes no network request. */
(function () {
  "use strict";
  const T = {
    en: {
      kick: (i, n) => `${i} / ${n} · the story of one diploma`,
      t: ["A university seals five diplomas in one shielded transaction",
          "Someone changes one grade on one diploma",
          "This browser checks both, right now",
          "One key per department",
          "Check it yourself, without this page"],
      c: [(x) => `${x.issuer} put one Merkle root of ${x.size} salted diplomas into the encrypted memo of a Zcash testnet transaction. Block ${x.height}, ${x.time}. The diplomas, and even their hashes, are not public.`,
          (x) => `A copy of ${x.name}'s diploma with "${x.before}" turned into "${x.after}": one character out of ${x.bytes} bytes. Everything else is identical.`,
          (x) => `Both files were just hashed in this browser with the salt from the graduate's proof and compared with the sealed batch root, by the code behind the Certificate tab. Original: ${x.ok}. Copy: ${x.bad}.`,
          () => "Registrar and Finance seal with their own wallets. An auditor given the Registrar's viewing key confirms the Registrar's seal and opens nothing in Finance's transaction, and the other way round. Two live testnet seals, checked with `mor verify --ufvk-file --txid` on 2026-12-20 (recorded run, not computed in this browser).",
          () => "The seal is on a public chain; the checker is open source. Ask a server, a block explorer or your own terminal."],
      sealed: "Sealed original", forged: "Edited copy",
      lDeg: "Degree", lGpa: "Final GPA", lNo: "Certificate",
      valid: "VALID", rejected: "REJECTED",
      okSum: (i, n) => `leaf ${i} of ${n}, root matches the seal`, badSum: "its hash is in no leaf of the batch",
      hashOk: (h) => `salted hash <b>${h}</b> = leaf in the sealed batch`, hashBad: (h) => `salted hash <b>${h}</b> ≠ any leaf`,
      computing: "hashing…",
      chain: (h) => ` · block ${h} · memo encrypted · ${CX_SIZE()} diplomas, one root`,
      key: "Viewing key →", seal: "seal of", opens: "VALID, memo read", none: "opens nothing",
      keysNote: (log) => `Each key was tried on both transactions; the log is ${log}. A viewing key shows what its own wallet sealed, never a spending right.`,
      api: "Ask the always-on API", apiSub: "/api/check: is this seal mined at that block?",
      explorer: "Open the transaction on a public explorer", cert: "Check a diploma in the Certificate tab",
      cli: "Or offline, in a checkout:",
      prev: "Back", next: "Next", pause: "Pause", play: "Play", replay: "Replay", skip: "Skip to the checker ↓",
      step: (i, s) => `Step ${i}: ${s}`,
    },
    ru: {
      kick: (i, n) => `${i} / ${n} · история одного диплома`,
      t: ["Университет запечатывает пять дипломов одной закрытой транзакцией",
          "Кто-то меняет одну оценку в одном дипломе",
          "Этот браузер проверяет оба, прямо сейчас",
          "Один ключ на отдел",
          "Проверьте сами, без этой страницы"],
      c: [(x) => `${x.issuer} записал один корень Меркла от ${x.size} дипломов с солью в зашифрованное мемо транзакции Zcash testnet. Блок ${x.height}, ${x.time}. Ни дипломы, ни даже их хэши не публикуются.`,
          (x) => `Копия диплома ${x.name}, где «${x.before}» стало «${x.after}»: один символ из ${x.bytes} байт. Всё остальное совпадает.`,
          (x) => `Оба файла только что захэшированы в этом браузере с солью из доказательства выпускника и сверены с запечатанным корнем пакета кодом вкладки «Диплом». Оригинал: ${x.ok}. Копия: ${x.bad}.`,
          () => "Деканат и бухгалтерия запечатывают своими кошельками. Аудитор с ключом просмотра деканата подтверждает печать деканата и не открывает ничего в транзакции бухгалтерии, и наоборот. Две живые печати в testnet, проверены `mor verify --ufvk-file --txid` 20.12.2026 (записанный прогон, не вычисление в браузере).",
          () => "Печать в открытой цепочке, проверка — открытый код. Спросите сервер, обозреватель блоков или свой терминал."],
      sealed: "Запечатанный оригинал", forged: "Изменённая копия",
      lDeg: "Степень", lGpa: "Итоговый GPA", lNo: "Номер",
      valid: "ДЕЙСТВИТЕЛЕН", rejected: "ОТКЛОНЁН",
      okSum: (i, n) => `лист ${i} из ${n}, корень совпал с печатью`, badSum: "её хэша нет ни в одном листе пакета",
      hashOk: (h) => `хэш с солью <b>${h}</b> = лист запечатанного пакета`, hashBad: (h) => `хэш с солью <b>${h}</b> ≠ ни одному листу`,
      computing: "считаю хэш…",
      chain: (h) => ` · блок ${h} · мемо зашифровано · ${CX_SIZE()} дипломов, один корень`,
      key: "Ключ просмотра →", seal: "печать:", opens: "ДЕЙСТВИТЕЛЕН, мемо прочитано", none: "ничего не открывает",
      keysNote: (log) => `Каждый ключ пробовали на обеих транзакциях; журнал: ${log}. Ключ просмотра показывает только печати своего кошелька и не даёт права тратить.`,
      api: "Спросить API, который всегда включён", apiSub: "/api/check: добыта ли эта печать в этом блоке?",
      explorer: "Открыть транзакцию в обозревателе блоков", cert: "Проверить диплом во вкладке «Диплом»",
      cli: "Или офлайн, в копии репозитория:",
      prev: "Назад", next: "Дальше", pause: "Пауза", play: "Играть", replay: "Ещё раз", skip: "К проверке ↓",
      step: (i, s) => `Шаг ${i}: ${s}`,
    },
    kk: {
      kick: (i, n) => `${i} / ${n} · бір дипломның тарихы`,
      t: ["Университет бес дипломды бір жабық транзакциямен мөрлейді",
          "Біреу бір дипломдағы бір бағаны өзгертеді",
          "Бұл браузер екеуін де дәл қазір тексереді",
          "Әр бөлімге бір кілт",
          "Өзіңіз тексеріңіз, бұл бетсіз"],
      c: [(x) => `${x.issuer} тұзы бар ${x.size} дипломның бір Меркл түбірін Zcash testnet транзакциясының шифрланған мемосына жазды. Блок ${x.height}, ${x.time}. Дипломдар да, тіпті олардың хэштері де жарияланбайды.`,
          (x) => `${x.name} дипломының көшірмесі: «${x.before}» «${x.after}» болды — ${x.bytes} байттың бір таңбасы. Қалғаны бірдей.`,
          (x) => `Екі файл да осы браузерде түлектің дәлеліндегі тұзбен хэштелді және «Диплом» қойындысының кодымен мөрленген топтама түбірімен салыстырылды. Түпнұсқа: ${x.ok}. Көшірме: ${x.bad}.`,
          () => "Тіркеу бөлімі мен бухгалтерия өз әмияндарымен мөрлейді. Тіркеу бөлімінің көру кілтін алған аудитор оның мөрін растайды, ал бухгалтерия транзакциясынан ештеңе ашпайды, керісінше де солай. Testnet-тегі екі тірі мөр, 20.12.2026 `mor verify --ufvk-file --txid` арқылы тексерілген (жазылған іске қосу, браузерде есептелмеген).",
          () => "Мөр ашық тізбекте, тексеру — ашық код. Серверден, блок шолғышынан не өз терминалыңыздан сұраңыз."],
      sealed: "Мөрленген түпнұсқа", forged: "Өзгертілген көшірме",
      lDeg: "Дәреже", lGpa: "Қорытынды GPA", lNo: "Нөмір",
      valid: "ЖАРАМДЫ", rejected: "ҚАБЫЛДАНБАДЫ",
      okSum: (i, n) => `${n} жапырақтың ${i}-сі, түбір мөрмен сәйкес`, badSum: "оның хэші топтаманың бірде-бір жапырағында жоқ",
      hashOk: (h) => `тұзды хэш <b>${h}</b> = мөрленген топтаманың жапырағы`, hashBad: (h) => `тұзды хэш <b>${h}</b> ≠ бірде-бір жапырақ`,
      computing: "хэш есептелуде…",
      chain: (h) => ` · блок ${h} · мемо шифрланған · ${CX_SIZE()} диплом, бір түбір`,
      key: "Көру кілті →", seal: "мөрі:", opens: "ЖАРАМДЫ, мемо оқылды", none: "ештеңе ашпайды",
      keysNote: (log) => `Әр кілт екі транзакцияда да сыналды; журнал: ${log}. Көру кілті тек өз әмиянының мөрлерін көрсетеді, жұмсау құқығын бермейді.`,
      api: "Әрқашан қосулы API-ден сұрау", apiSub: "/api/check: бұл мөр сол блокта ма?",
      explorer: "Транзакцияны блок шолғышында ашу", cert: "Дипломды «Диплом» қойындысында тексеру",
      cli: "Немесе офлайн, репозиторий көшірмесінде:",
      prev: "Артқа", next: "Әрі қарай", pause: "Кідірту", play: "Ойнату", replay: "Қайталау", skip: "Тексеруге өту ↓",
      step: (i, s) => `${i}-қадам: ${s}`,
    },
  };
  const CX_SIZE = () => (window.MOR_CERTS ? window.MOR_CERTS.size : "");
  const NAMES = { Registrar: { en: "Registrar", ru: "Деканат", kk: "Тіркеу бөлімі" },
                  Finance: { en: "Finance", ru: "Бухгалтерия", kk: "Бухгалтерия" } };
  const DUR = [4000, 4500, 4500, 4000, 3000];         // 20 s in all
  const SITE = "https://mor-seal.pages.dev";
  const CX = window.MOR_CERTS, Mor = window.Mor;
  const $ = (id) => document.getElementById(id);
  const box = $("story");
  if (!CX || !Mor || !box) return;
  const DOC = CX.docs.find((d) => /Final GPA: \d\.\d\d/.test(d.forged.find)) || CX.docs[0];
  const N = DUR.length;
  const reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const st = { scene: 0, playing: false, timer: null, res: null, ended: false };
  let lang = "en";

  const t = (k, ...a) => { const v = T[lang][k]; return typeof v === "function" ? v(...a) : v; };
  const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
  const short = (h) => `${h.slice(0, 8)}…${h.slice(-4)}`;
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  /* --- the real documents: original bytes, and the copy with one character changed (in memory only) ---------- */
  const orig = Mor.fromB64(DOC.b64);
  const copy = Mor.tamper(orig, DOC.forged.find, DOC.forged.replace);
  const text = new TextDecoder().decode(orig);
  const field = (k) => ((text.match(new RegExp("^- " + k + ": (.+)$", "m")) || [])[1] || "").trim();
  const diff = Mor.changedLine(orig, copy);             // {line, before, after}
  let at = 0;
  while (at < diff.before.length && diff.before[at] === diff.after[at]) at++;
  const gpaBefore = DOC.forged.find.replace("Final GPA: ", ""), gpaAfter = DOC.forged.replace.replace("Final GPA: ", "");
  const gpaRest = field("Final GPA").slice(gpaBefore.length);   // " of 4.00"

  async function verify() {
    const ref = { txid: CX.txid, via: "txid" };
    const registry = { seals: CX.seals, batches: CX.batches };
    const [a, b] = await Promise.all([Mor.verifyCertificate([orig], ref, { proof: DOC.proof }, registry),
                                      Mor.verifyCertificate([copy], ref, { proof: DOC.proof }, registry)]);
    st.res = { a, b };
    box.dataset.orig = a.valid ? "VALID" : "NOT_VALID";
    box.dataset.copy = b.valid ? "VALID" : "REJECTED";
    render();
  }

  /* --- drawing ---------------------------------------------------------------------------------------------- */
  function gpaHtml(changed) {
    if (!changed) return esc(gpaBefore + gpaRest);
    let i = 0;
    while (i < gpaBefore.length && gpaBefore[i] === gpaAfter[i]) i++;
    return esc(gpaAfter.slice(0, i)) + `<del>${esc(gpaBefore[i])}</del><ins>${esc(gpaAfter[i])}</ins>` +
      esc(gpaAfter.slice(i + 1) + gpaRest);
  }

  function renderStatic() {
    document.querySelectorAll("[data-s18n]").forEach((n) => { n.textContent = t(n.dataset.s18n); });
    $("dO").textContent = t("sealed"); $("dC").textContent = t("forged");
    for (const p of ["dO", "dC"]) {
      $(p + "Name").textContent = field("Graduate");
      $(p + "Deg").textContent = field("Degree");
      $(p + "No").textContent = field("Certificate number");
    }
    $("dOGpa").innerHTML = gpaHtml(false);
    $("dCGpa").innerHTML = gpaHtml(true);
    $("dCGpa").setAttribute("aria-label", `${diff.before.replace("- ", "")} → ${diff.after.replace("- ", "")}`);
    $("vO").textContent = t("valid"); $("vC").textContent = t("rejected");
    const r = st.res;
    $("dOHash").innerHTML = r ? (r.a.valid ? t("hashOk", short(r.a.commitment)) : t("hashBad", short(r.a.commitment))) : t("computing");
    $("dCHash").innerHTML = r ? (r.b.valid ? t("hashOk", short(r.b.commitment)) : t("hashBad", short(r.b.commitment))) : t("computing");
    if (r) { $("vO").hidden = !r.a.valid; $("vC").hidden = r.b.valid; }
    const ch = $("sChain");
    ch.replaceChildren();
    const a = el("a", short(CX.txid)); a.href = CX.explorerTx; a.target = "_blank"; a.rel = "noopener noreferrer";
    ch.append("tx ", a, t("chain", CX.height));
    renderKeys();
    renderOwn();
    const segs = $("sSegs");
    segs.setAttribute("aria-label", t("kick", 1, N).split("·")[1].trim());
    segs.replaceChildren(...T[lang].t.map((s, i) => {
      const b = el("button"); b.type = "button"; b.setAttribute("aria-label", t("step", i + 1, s));
      b.addEventListener("click", () => { pause(); go(i); });
      return b;
    }));
    $("sPrev").textContent = "◀ " + t("prev"); $("sNext").textContent = t("next") + " ▶";
    $("sSkip").textContent = t("skip");
  }

  function renderKeys() {
    const D = CX.departments;
    const k = $("sKeys");
    if (!D) { k.replaceChildren(); return; }
    const nm = (n) => (NAMES[n] && NAMES[n][lang]) || n;
    const tb = el("table"), head = el("tr");
    head.append(el("th", t("key")));
    for (const d of D.departments) {
      const th = el("th", `${t("seal")} ${nm(d.name)}`);
      const a = el("small"); const ln = el("a", short(d.txid)); ln.href = d.explorerTx; ln.target = "_blank"; ln.rel = "noopener noreferrer"; ln.style.color = "inherit";
      a.append(ln, ` · ${d.height}`); th.append(a); head.append(th);
    }
    tb.append(head);
    for (const kd of D.departments) {
      const tr = el("tr"); const th = el("th", nm(kd.name)); th.append(el("small", kd.fingerprint)); tr.append(th);
      for (const sd of D.departments) {
        const m = D.matrix.find((x) => x.key === kd.name && x.seal === sd.name);
        tr.append(el("td", m.valid ? "✓ " + t("opens") : "✗ " + t("none"), m.valid ? "y" : "n"));
      }
      tb.append(tr);
    }
    k.replaceChildren(tb, el("p", t("keysNote", D.log)));
  }

  function renderOwn() {
    const o = $("sOwn"), ul = el("ul");
    const link = (href, title, sub, ext) => {
      const li = el("li"), a = el("a"); a.href = href;
      if (ext) { a.target = "_blank"; a.rel = "noopener noreferrer"; }
      a.append(el("b", title), el("span", sub)); li.append(a); return li;
    };
    const api = `${SITE}/api/check?txid=${CX.txid}&height=${CX.height}&format=html`;
    ul.append(link(api, t("api"), `/api/check?txid=${short(CX.txid)}&height=${CX.height}`, true),
              link(CX.explorerTx, t("explorer"), CX.explorerTx.replace(/^https:\/\//, "").replace(CX.txid, short(CX.txid)), true),
              link("#certificate", t("cert"), "#certificate", false));
    const li = el("li"); li.append(el("code", `${t("cli")} python -m mor verify examples/certificates/documents/${DOC.name} --proof examples/certificates/proofs/${DOC.name}.mor-proof.json`));
    ul.append(li);
    o.replaceChildren(ul);
  }

  function render() {
    renderStatic();
    const i = st.scene;
    box.dataset.scene = String(i);
    $("sKick").textContent = t("kick", i + 1, N);
    $("sTitle").textContent = T[lang].t[i];
    const r = st.res;
    const x = { issuer: CX.issuer, size: CX.size, height: CX.height, time: CX.time.replace("T", " ").replace("+00:00", " UTC"),
                name: field("Graduate"), before: diff.before.replace(/^- /, ""), after: diff.after.replace(/^- /, ""),
                bytes: orig.length,
                ok: r ? (r.a.valid ? `${t("valid")}, ${t("okSum", r.a.index + 1, r.a.size)}` : t("rejected")) : t("computing"),
                bad: r ? (r.b.valid ? t("valid") : `${t("rejected")}, ${t("badSum")}`) : t("computing") };
    $("sCap").textContent = T[lang].c[i](x);
    [...$("sSegs").children].forEach((b, j) => {
      b.className = j < i ? "done" : j === i ? "now" : "";
      if (j === i) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
    });
    box.style.setProperty("--dur", DUR[i] + "ms");
    box.classList.toggle("playing", st.playing);
    $("sPlay").textContent = st.playing ? "❚❚ " + t("pause") : (st.ended ? "↻ " + t("replay") : "▶ " + t("play"));
    $("sPlay").setAttribute("aria-pressed", String(st.playing));
    $("sCap").setAttribute("aria-live", st.playing ? "off" : "polite");
    $("sPrev").disabled = i === 0; $("sNext").disabled = i === N - 1;
  }

  /* --- playback ---------------------------------------------------------------------------------------------- */
  function schedule() {
    clearTimeout(st.timer);
    if (!st.playing) return;
    st.timer = setTimeout(() => {
      if (st.scene < N - 1) { st.scene++; render(); schedule(); }
      else { st.playing = false; st.ended = true; render(); }
    }, DUR[st.scene]);
  }
  function go(i) { st.scene = Math.max(0, Math.min(N - 1, i)); st.ended = false; render(); schedule(); }
  function play() {
    if (st.ended || st.scene === N - 1) st.scene = 0;
    st.playing = true; st.ended = false; render(); schedule();
  }
  function pause() { st.playing = false; clearTimeout(st.timer); render(); }

  $("sPlay").addEventListener("click", () => (st.playing ? pause() : play()));
  $("sPrev").addEventListener("click", () => { pause(); go(st.scene - 1); });
  $("sNext").addEventListener("click", () => { pause(); go(st.scene + 1); });
  $("sSkip").addEventListener("click", () => {
    pause(); st.scene = N - 1; render();
    const tab = $("tabSeal");
    if (tab) { tab.scrollIntoView({ behavior: reduce ? "auto" : "smooth", block: "start" }); tab.focus({ preventScroll: true }); }
  });
  box.addEventListener("keydown", (e) => {
    if (e.target.closest("a")) return;
    if (e.key === "ArrowRight") { e.preventDefault(); pause(); go(st.scene + 1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); pause(); go(st.scene - 1); }
  });
  document.addEventListener("visibilitychange", () => { if (document.hidden && st.playing) pause(); });

  function applyLang() { lang = T[document.documentElement.lang] ? document.documentElement.lang : "en"; render(); }
  new MutationObserver(applyLang).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });

  box.hidden = false;
  lang = T[document.documentElement.lang] ? document.documentElement.lang : "en";
  st.playing = !reduce && !/[?&]story=off\b/.test(location.search) && !location.hash;
  render();
  schedule();
  verify().catch(() => { st.res = null; render(); });
  window.MorStory = { go: (i) => { pause(); go(i); }, state: () => ({ scene: st.scene, playing: st.playing, res: st.res && { orig: st.res.a.valid, copy: st.res.b.valid } }) };
})();
