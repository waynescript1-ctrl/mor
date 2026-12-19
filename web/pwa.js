/* mor as an installable app: registers sw.js (which keeps the static shell only, see sw.js) and shows how to
 * install it on this device. Nothing here reads or stores a file a person checks. No network request of its own. */
(function () {
  "use strict";
  const T = {
    en: {
      ios: "Install on iPhone or iPad: in Safari tap Share, then “Add to Home Screen”. It then opens without a network.",
      prompt: "Install this checker as an app: it opens without a network and checks files on this device.",
      macSafari: "Install on a Mac: in Safari choose File → “Add to Dock”.",
      btn: "Install", close: "Not now",
    },
    ru: {
      ios: "Установить на iPhone или iPad: в Safari нажмите «Поделиться», затем «На экран „Домой“». После этого открывается без сети.",
      prompt: "Установите проверку как приложение: открывается без сети и проверяет файлы на этом устройстве.",
      macSafari: "Установить на Mac: в Safari выберите «Файл» → «Добавить в Dock».",
      btn: "Установить", close: "Не сейчас",
    },
    kk: {
      ios: "iPhone не iPad-қа орнату: Safari-де «Бөлісу», содан кейін «Басты экранға қосу» түймесін басыңыз. Содан кейін желісіз ашылады.",
      prompt: "Тексерушіні қолданба ретінде орнатыңыз: желісіз ашылады және файлдарды осы құрылғыда тексереді.",
      macSafari: "Mac-қа орнату: Safari-де «Файл» → «Dock-қа қосу» таңдаңыз.",
      btn: "Орнату", close: "Қазір емес",
    },
  };
  const $ = (id) => document.getElementById(id);
  const servedOverHttp = location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1";

  if ("serviceWorker" in navigator && servedOverHttp) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("sw.js").catch(() => { /* the page works the same without it */ });
    });
  }

  const box = $("install");
  if (!box) return;
  const ua = navigator.userAgent || "";
  const standalone = (window.matchMedia && window.matchMedia("(display-mode: standalone)").matches) || navigator.standalone === true;
  const ios = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const macSafari = !ios && /Macintosh/.test(ua) && /Version\/(1[7-9]|[2-9]\d)/.test(ua) && /Safari/.test(ua) && !/Chrome|Chromium|Edg|Firefox/.test(ua);
  let dismissed = false;
  try { dismissed = localStorage.getItem("mor-install-hint") === "hidden"; } catch { /* storage off: show the hint */ }
  let deferred = null;
  let kind = !servedOverHttp || standalone || dismissed ? null : ios ? "ios" : macSafari ? "macSafari" : null;

  function lang() { return T[document.documentElement.lang] ? document.documentElement.lang : "en"; }
  function render() {
    box.hidden = !kind;
    if (!kind) return;
    const L = T[lang()];
    $("installText").textContent = L[kind];
    $("installBtn").textContent = L.btn;
    $("installBtn").hidden = !deferred;
    $("installClose").textContent = L.close;
  }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    if (standalone || dismissed) return;
    deferred = e; kind = "prompt";
    render();
  });
  window.addEventListener("appinstalled", () => { deferred = null; kind = null; render(); });
  $("installBtn").addEventListener("click", async () => {
    if (!deferred) return;
    deferred.prompt();
    try { await deferred.userChoice; } catch { /* closed */ }
    deferred = null; kind = null; render();
  });
  $("installClose").addEventListener("click", () => {
    try { localStorage.setItem("mor-install-hint", "hidden"); } catch { /* not kept */ }
    kind = null; render();
  });
  new MutationObserver(render).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
  render();
})();
