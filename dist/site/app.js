/* mor web checker UI: kk / ru / en. All work happens locally (see the CSP in index.html). */
(function () {
  "use strict";
  const T = {
    en: {
      tagline: "Check that a file was sealed on Zcash and has not changed",
      private: "Your file is hashed inside this browser and never leaves it. The page connects nowhere, except to one public block explorer, and only when you press “Check on the chain”.",
      step1: "1. Seal list", step1hint: "The JSON the sealer exported from a watch-only wallet: python -m mor export --ufvk-file KEY -o seals.json. A batch proof (step 3) can be checked without it.",
      step2: "2. File to check", drop: "Drop the file here or choose it",
      step3: "3. Only if you were given them", salt: "Salt (for a salted seal)", proof: "Batch proof (.mor-proof.json)",
      sealed: "Sealed, unchanged", notFound: "No matching seal", pending: "Seal sent, not mined yet",
      superseded: "Replaced by a newer version",
      revoked: "REVOKED by its issuer", revokedNote: (h, why) => `The file is unchanged since block ${h}, but the issuer withdrew it${why ? " (" + why + ")" : ""}: do not accept it as valid.`, revokedAt: "Revoked at block",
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
      stepOrg: "4. Who sealed it (optional)", orgKey: "The organization's published viewing key (UFVK)",
      orgHint: "Paste the viewing key the organization publishes on its own website. Only a viewing key: never a spending key or seed phrase. It is not sent anywhere (it never leaves this page) and the result shows only its fingerprint.",
      orgSpending: "That looks like a spending key or seed phrase. Do not paste it anywhere; use only the viewing key (uview1...).",
      orgFormat: "That is not a unified full viewing key (it starts with uview1...).",
      orgSame: (fp) => `The seal list was exported with this key (fingerprint ${fp}).`,
      orgDiff: (fp) => `The seal list was NOT exported with this key (key fingerprint ${fp}); do not treat it as this organization's seals.`,
      orgNoFp: "This seal list does not say which key it came from.",
      orgLimit: "This page cannot read the wallet's encrypted memos, so it only compares the key's fingerprint with the one written in the seal list; the list itself is not signed. To confirm against the chain with the organization's key, run: python -m mor who FILE --ufvk-file KEY. Either way it shows the seal came from the wallet behind that key, not who is behind the wallet: the key is the organization's only if you got it from the organization's own site.",
      listWins: "The seal list was used; it overrides what the proof says.",
      tryTitle: "Try it on real sealed documents",
      tryLead: "Ashyq Qor, a public fund on Zcash testnet, sealed these five reports in one shielded transaction. Pick one, press “Verify the original”, then “Verify a changed copy”: the page changes one number in memory and the check rejects it. Everything runs in this browser.",
      fTx: "Transaction", fBlock: "Block (Zcash testnet)", fMemo: "Memo (encrypted on chain)", fDoc: "Document",
      dlDoc: "download document", dlProof: "download proof",
      btnOrig: "Verify the original", btnChanged: "Verify a changed copy",
      ownTitle: "Check your own file",
      dOkTitle: "SEALED: this exact document is in the batch",
      dOkLead: (h, tm) => `It existed, byte for byte, no later than block ${h} (${tm} UTC), and has not changed since. Checked offline, against the seal list bundled with this page.`,
      dBadTitle: "NOT IN BATCH: the changed copy is rejected",
      dBadLead: (n) => `The page changed one character on line ${n}, in memory only:`,
      dLeafOk: (i, n) => `Leaf: sha256(salt + document) is leaf ${i} of ${n} in the proof.`,
      dLeafBad: (i, n) => `Leaf ${i} of ${n} is different: the document's hash is not the one that was sealed.`,
      dRootOk: "Root: rebuilt from this leaf and the proof path, it equals the sealed root.",
      dRootBad: "Root: rebuilt from the changed leaf, it is not the sealed root.",
      dChainOk: (h) => `Seal: that root is the memo of the transaction in block ${h}, per the seal list a watch-only wallet exported (bundled with this page).`,
      dChainSkip: "Not reached: an earlier step already failed.",
      dSealedBad: (n) => `Seal: no transaction of this wallet has a memo with this root (batch of ${n}). That root was never sealed here.`,
      dClaimOk: (h) => `Claim: the proof names the same transaction and block ${h}.`,
      dClaimBad: (ch, h) => `Claim: the proof says block ${ch}, but this root was sealed in block ${h}, in another transaction.`,
      dWhoOk: (fp) => `Who: the seal list came from the organization's published viewing key (fingerprint ${fp}).`,
      dWhoBad: (got, exp) => `Who: the seal list came from a wallet with key fingerprint ${got}, not the organization's published key ${exp}.`,
      dWhoNote: "The page compares key fingerprints only; python -m mor who checks the chain itself.",
      rejected: "REJECTED",
      cheatTitle: "Try to cheat",
      cheatLead: "Each attempt below is built in memory from the selected document and checked by the same function as the buttons above.",
      c_changed: "Change one character of the document",
      c_foreignRoot: "Bring a proof from another batch",
      c_wrongClaim: "Claim another transaction and block",
      c_indexSwap: "Move the leaf to another position",
      c_otherWallet: "Use seals from a wallet that is not the organization's",

      expected: "sealed", got: "this copy",
      chainTitle: "Check on the chain (optional)",
      chainWhat: "The check above runs offline, against the seal list bundled with this page. This button asks a public Zcash testnet block explorer (CipherScan) whether the transaction really exists and is mined in that block. It proves the transaction and its block are real. It cannot show the memo: that is encrypted, so whether this transaction carries this root still rests on the seal list or on python -m mor verify --ufvk-file KEY --chain zecd.",
      chainPrivacy: "Nothing is sent until you press the button. Then the explorer sees your IP address and this transaction id (never the document, the salt or the proof).",
      chainBtn: "Check on the chain",
      liveBtn: "Check online over the network",
      liveHint: "Opens mor-seal.pages.dev/api/check in a new tab: our always-on server asks the explorer the same questions and shows the verdict of mor check-explorer. It receives this transaction id and block, nothing else.",
      chainBusy: "Asking the explorer…",
      chainOkTitle: "ON THE CHAIN: the transaction is mined in the stated block",
      chainBadTitle: "DOES NOT MATCH THE CHAIN",
      chainErr: (m) => `Could not reach the explorer (${m}). The offline result above still stands; try again or run: python -m mor check-explorer`,
      chainMainnet: "The live check is available for Zcash testnet seals only.",
      ck_tx_pass: "The explorer knows this transaction.", ck_tx_fail: "The explorer does not know this transaction.",
      ck_mined_pass: (c) => `It is mined in the canonical chain (${c} confirmations).`, ck_mined_fail: "It is not mined, or not in the canonical chain.",
      ck_height_pass: (h) => `It is in block ${h}, the block the proof states.`, ck_height_fail: (g, h) => `It is in block ${g}, not ${h} as stated.`,
      ck_block_pass: (x) => `Block ${x}… lists this transaction.`, ck_block_fail: "The block does not match the transaction.",
      chainTime: (tm) => `Block time per the explorer: ${tm}.`,
      dChainNote: "Without the button above this page reads nothing from the network. The explorer shows the transaction in that block, but its memo is encrypted. To read the memo yourself with only the published viewing key, run (needs a watch-only zecd wallet, see the README):",
    },
    ru: {
      tagline: "Проверка: файл запечатан в Zcash и не изменён",
      private: "Файл хешируется прямо в браузере и никуда не уходит. Страница ни с чем не соединяется, кроме одного открытого обозревателя блоков, и только когда вы нажмёте «Проверить в блокчейне».",
      step1: "1. Список печатей", step1hint: "JSON, который владелец выгрузил из кошелька только для просмотра: python -m mor export --ufvk-file KEY -o seals.json. Доказательство из пакета (шаг 3) можно проверить и без него.",
      step2: "2. Файл для проверки", drop: "Перетащите файл сюда или выберите",
      step3: "3. Только если вам их дали", salt: "Соль (для печати с солью)", proof: "Доказательство из пакета (.mor-proof.json)",
      sealed: "Запечатан, не изменён", notFound: "Печать не найдена", pending: "Печать отправлена, блок ещё не добыт",
      superseded: "Заменён более новой версией",
      revoked: "ОТОЗВАН выдавшим", revokedNote: (h, why) => `Файл не менялся с блока ${h}, но выдавший его отозвал${why ? " (" + why + ")" : ""}: не принимать как действующий.`, revokedAt: "Отозван в блоке",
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
      stepOrg: "4. Кто запечатал (необязательно)", orgKey: "Опубликованный организацией ключ просмотра (UFVK)",
      orgHint: "Вставьте ключ просмотра, который организация публикует на своём сайте. Только ключ просмотра: никогда не ключ траты и не seed-фраза. Он никуда не отправляется (он не покидает страницу), в результате показывается только его отпечаток.",
      orgSpending: "Это похоже на ключ траты или seed-фразу. Нигде их не вставляйте; нужен только ключ просмотра (uview1...).",
      orgFormat: "Это не унифицированный полный ключ просмотра (он начинается с uview1...).",
      orgSame: (fp) => `Список печатей выгружен с этим ключом (отпечаток ${fp}).`,
      orgDiff: (fp) => `Список печатей выгружен НЕ с этим ключом (отпечаток ключа ${fp}); не считайте это печатями данной организации.`,
      orgNoFp: "В списке печатей не сказано, с каким ключом он выгружен.",
      orgLimit: "Страница не может прочитать зашифрованные мемо кошелька: она лишь сравнивает отпечаток ключа с записанным в списке печатей, а сам список не подписан. Чтобы сверить с цепочкой по ключу организации, выполните: python -m mor who FILE --ufvk-file KEY. В любом случае это показывает, что печать поставил кошелёк с этим ключом, но не кто за кошельком: ключ принадлежит организации, только если вы взяли его с её собственного сайта.",
      listWins: "Использован список печатей; он важнее того, что написано в доказательстве.",
      tryTitle: "Проверьте на настоящих запечатанных документах",
      tryLead: "Ashyq Qor, открытый фонд в тестовой сети Zcash, запечатал эти пять отчётов одной защищённой транзакцией. Выберите документ, нажмите «Проверить оригинал», затем «Проверить изменённую копию»: страница меняет одну цифру в памяти, и проверка её отклоняет. Всё работает в этом браузере.",
      fTx: "Транзакция", fBlock: "Блок (тестовая сеть Zcash)", fMemo: "Мемо (зашифровано в блокчейне)", fDoc: "Документ",
      dlDoc: "скачать документ", dlProof: "скачать доказательство",
      btnOrig: "Проверить оригинал", btnChanged: "Проверить изменённую копию",
      ownTitle: "Проверить свой файл",
      dOkTitle: "ЗАПЕЧАТАН: именно этот документ входит в пакет",
      dOkLead: (h, tm) => `Он существовал байт в байт не позднее блока ${h} (${tm} UTC) и с тех пор не менялся. Проверено без сети, по списку печатей, приложенному к странице.`,
      dBadTitle: "НЕТ В ПАКЕТЕ: изменённая копия отклонена",
      dBadLead: (n) => `Страница изменила один символ в строке ${n}, только в памяти:`,
      dLeafOk: (i, n) => `Лист: sha256(соль + документ) — это лист ${i} из ${n} в доказательстве.`,
      dLeafBad: (i, n) => `Лист ${i} из ${n} не совпадает: хеш документа не тот, что был запечатан.`,
      dRootOk: "Корень: собранный из этого листа и пути доказательства, он равен запечатанному корню.",
      dRootBad: "Корень: собранный из изменённого листа, он не равен запечатанному корню.",
      dChainOk: (h) => `Печать: этот корень — мемо транзакции в блоке ${h}, по списку печатей, выгруженному кошельком только для просмотра (приложен к странице).`,
      dChainSkip: "Не проверялось: предыдущий шаг уже не прошёл.",
      dSealedBad: (n) => `Печать: ни у одной транзакции этого кошелька нет мемо с этим корнем (пакет из ${n}). Этот корень здесь никогда не запечатывали.`,
      dClaimOk: (h) => `Заявление: доказательство называет ту же транзакцию и блок ${h}.`,
      dClaimBad: (ch, h) => `Заявление: в доказательстве блок ${ch}, но этот корень запечатан в блоке ${h}, другой транзакцией.`,
      dWhoOk: (fp) => `Кто: список печатей выгружен с опубликованным ключом просмотра организации (отпечаток ${fp}).`,
      dWhoBad: (got, exp) => `Кто: список печатей выгружен кошельком с отпечатком ключа ${got}, а не опубликованным ключом организации ${exp}.`,
      dWhoNote: "Страница сравнивает только отпечатки ключей; python -m mor who проверяет саму цепочку.",
      rejected: "ОТКЛОНЕНО",
      cheatTitle: "Попробуйте обмануть",
      cheatLead: "Каждая попытка ниже собирается в памяти из выбранного документа и проверяется той же функцией, что и кнопки выше.",
      c_changed: "Изменить один символ документа",
      c_foreignRoot: "Принести доказательство из другого пакета",
      c_wrongClaim: "Указать другую транзакцию и блок",
      c_indexSwap: "Переставить лист на другую позицию",
      c_otherWallet: "Взять печати из кошелька не организации",

      expected: "запечатано", got: "эта копия",
      chainTitle: "Проверить в блокчейне (необязательно)",
      chainWhat: "Проверка выше работает без сети, по списку печатей, приложенному к странице. Эта кнопка спрашивает открытый обозреватель тестовой сети Zcash (CipherScan), существует ли транзакция и добыта ли она в этом блоке. Это доказывает, что транзакция и её блок настоящие. Мемо она не покажет: оно зашифровано, поэтому то, что в этой транзакции именно этот корень, по-прежнему держится на списке печатей или на python -m mor verify --ufvk-file KEY --chain zecd.",
      chainPrivacy: "Пока вы не нажали кнопку, ничего не отправляется. После нажатия обозреватель видит ваш IP-адрес и номер этой транзакции (но не документ, соль или доказательство).",
      chainBtn: "Проверить в блокчейне",
      liveBtn: "Проверить онлайн по сети",
      liveHint: "Откроет mor-seal.pages.dev/api/check в новой вкладке: наш постоянно работающий сервер задаёт обозревателю те же вопросы и показывает вердикт mor check-explorer. Он получает только номер транзакции и блока.",
      chainBusy: "Спрашиваем обозреватель…",
      chainOkTitle: "В БЛОКЧЕЙНЕ: транзакция добыта в указанном блоке",
      chainBadTitle: "НЕ СОВПАДАЕТ С БЛОКЧЕЙНОМ",
      chainErr: (m) => `Не удалось связаться с обозревателем (${m}). Результат выше остаётся в силе; попробуйте ещё раз или выполните: python -m mor check-explorer`,
      chainMainnet: "Живая проверка доступна только для печатей в тестовой сети Zcash.",
      ck_tx_pass: "Обозреватель знает эту транзакцию.", ck_tx_fail: "Обозреватель не знает такой транзакции.",
      ck_mined_pass: (c) => `Она добыта в основной цепочке (подтверждений: ${c}).`, ck_mined_fail: "Она не добыта или не в основной цепочке.",
      ck_height_pass: (h) => `Она в блоке ${h}, как и сказано в доказательстве.`, ck_height_fail: (g, h) => `Она в блоке ${g}, а не ${h}, как заявлено.`,
      ck_block_pass: (x) => `Блок ${x}… содержит эту транзакцию.`, ck_block_fail: "Блок не соответствует транзакции.",
      chainTime: (tm) => `Время блока по обозревателю: ${tm}.`,
      dChainNote: "Без кнопки выше страница ничего не читает из сети. Обозреватель покажет транзакцию в этом блоке, но её мемо зашифровано. Чтобы прочитать мемо самому, имея только опубликованный ключ просмотра, выполните (нужен кошелёк zecd только для просмотра, см. README):",
    },
    kk: {
      tagline: "Файлдың Zcash-та мөрленгенін және өзгермегенін тексеру",
      private: "Файл осы браузердің ішінде хештеледі және одан шықпайды. Бет ешқайда қосылмайды, тек «Блокчейнде тексеру» батырмасын басқанда бір ашық блок шолушысына ғана.",
      step1: "1. Мөрлер тізімі", step1hint: "Иесі тек көруге арналған әмияннан шығарған JSON: python -m mor export --ufvk-file KEY -o seals.json. Топтама дәлелін (3-қадам) онсыз да тексеруге болады.",
      step2: "2. Тексерілетін файл", drop: "Файлды осында сүйреңіз немесе таңдаңыз",
      step3: "3. Тек сізге берілсе", salt: "Тұз (тұзды мөр үшін)", proof: "Топтама дәлелі (.mor-proof.json)",
      sealed: "Мөрленген, өзгермеген", notFound: "Сәйкес мөр жоқ", pending: "Мөр жіберілді, блок әлі өндірілмеген",
      superseded: "Жаңа нұсқамен ауыстырылған",
      revoked: "Берушісі КЕРІ ҚАЙТАРҒАН", revokedNote: (h, why) => `Файл ${h}-блоктан бері өзгермеген, бірақ берушісі оны кері қайтарды${why ? " (" + why + ")" : ""}: жарамды деп қабылдамаңыз.`, revokedAt: "Кері қайтарылған блок",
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
      stepOrg: "4. Кім мөрледі (міндетті емес)", orgKey: "Ұйым жариялаған көру кілті (UFVK)",
      orgHint: "Ұйым өз сайтында жариялаған көру кілтін қойыңыз. Тек көру кілті: ешқашан жұмсау кілтін немесе seed-фразаны емес. Ол еш жерге жіберілмейді (ол беттен шықпайды), нәтижеде тек оның таңбасы көрсетіледі.",
      orgSpending: "Бұл жұмсау кілтіне немесе seed-фразаға ұқсайды. Оларды еш жерге қоймаңыз; тек көру кілті (uview1...) керек.",
      orgFormat: "Бұл біріктірілген толық көру кілті емес (ол uview1... деп басталады).",
      orgSame: (fp) => `Мөрлер тізімі осы кілтпен шығарылған (таңбасы ${fp}).`,
      orgDiff: (fp) => `Мөрлер тізімі осы кілтпен шығарылМАҒАН (кілт таңбасы ${fp}); оны осы ұйымның мөрлері деп санамаңыз.`,
      orgNoFp: "Мөрлер тізімінде қандай кілтпен шығарылғаны жазылмаған.",
      orgLimit: "Бұл бет әмиянның шифрланған мемоларын оқи алмайды: кілт таңбасын мөрлер тізіміндегімен ғана салыстырады, тізімнің өзі қол қойылмаған. Ұйым кілті арқылы тізбекпен салыстыру үшін: python -m mor who FILE --ufvk-file KEY. Қалай болғанда да, бұл мөрді осы кілттің әмияны қойғанын көрсетеді, әмиян артында кім тұрғанын емес: кілт ұйымның өз сайтынан алынған болса ғана ұйымдікі.",
      listWins: "Мөрлер тізімі қолданылды; ол дәлелде жазылғаннан маңыздырақ.",
      tryTitle: "Нақты мөрленген құжаттарда тексеріп көріңіз",
      tryLead: "Zcash сынақ желісіндегі Ashyq Qor ашық қоры осы бес есепті бір жасырын транзакциямен мөрледі. Құжатты таңдап, «Түпнұсқаны тексеру», содан кейін «Өзгертілген көшірмені тексеру» батырмасын басыңыз: бет жадта бір санды өзгертеді, ал тексеру оны қабылдамайды. Барлығы осы браузерде орындалады.",
      fTx: "Транзакция", fBlock: "Блок (Zcash сынақ желісі)", fMemo: "Мемо (блокчейнде шифрланған)", fDoc: "Құжат",
      dlDoc: "құжатты жүктеу", dlProof: "дәлелді жүктеу",
      btnOrig: "Түпнұсқаны тексеру", btnChanged: "Өзгертілген көшірмені тексеру",
      ownTitle: "Өз файлыңызды тексеру",
      dOkTitle: "МӨРЛЕНГЕН: дәл осы құжат топтамада бар",
      dOkLead: (h, tm) => `Ол байтына дейін ${h}-блоктан кешіктірмей болған (${tm} UTC) және содан бері өзгермеген. Желісіз, бетке қоса берілген мөрлер тізімі бойынша тексерілді.`,
      dBadTitle: "ТОПТАМАДА ЖОҚ: өзгертілген көшірме қабылданбады",
      dBadLead: (n) => `Бет ${n}-жолда бір таңбаны өзгертті, тек жадта:`,
      dLeafOk: (i, n) => `Жапырақ: sha256(тұз + құжат) дәлелдегі ${n} жапырақтың ${i}-сі.`,
      dLeafBad: (i, n) => `${n} жапырақтың ${i}-сі сәйкес емес: құжат хеші мөрленгенмен бірдей емес.`,
      dRootOk: "Түбір: осы жапырақ пен дәлел жолынан құрастырылған түбір мөрленген түбірге тең.",
      dRootBad: "Түбір: өзгертілген жапырақтан құрастырылған түбір мөрленген түбір емес.",
      dChainOk: (h) => `Мөр: бұл түбір ${h}-блоктағы транзакцияның мемосы, тек көруге арналған әмиян шығарған мөрлер тізімі бойынша (бетке қоса берілген).`,
      dChainSkip: "Тексерілмеді: алдыңғы қадам өтпеді.",
      dSealedBad: (n) => `Мөр: бұл әмиянның ешбір транзакциясында осы түбірі бар мемо жоқ (${n} файлдық топтама). Бұл түбір мұнда ешқашан мөрленбеген.`,
      dClaimOk: (h) => `Мәлімдеме: дәлел сол транзакцияны және ${h}-блокты атайды.`,
      dClaimBad: (ch, h) => `Мәлімдеме: дәлелде ${ch}-блок жазылған, бірақ бұл түбір ${h}-блокта, басқа транзакциямен мөрленген.`,
      dWhoOk: (fp) => `Кім: мөрлер тізімі ұйымның жарияланған көру кілтімен шығарылған (таңбасы ${fp}).`,
      dWhoBad: (got, exp) => `Кім: мөрлер тізімін кілт таңбасы ${got} әмиян шығарған, ұйымның жарияланған ${exp} кілті емес.`,
      dWhoNote: "Бет тек кілт таңбаларын салыстырады; python -m mor who тізбектің өзін тексереді.",
      rejected: "ҚАБЫЛДАНБАДЫ",
      cheatTitle: "Алдап көріңіз",
      cheatLead: "Төмендегі әр әрекет таңдалған құжаттан жадта құрастырылады және жоғарыдағы батырмалармен бірдей функциямен тексеріледі.",
      c_changed: "Құжаттың бір таңбасын өзгерту",
      c_foreignRoot: "Басқа топтаманың дәлелін әкелу",
      c_wrongClaim: "Басқа транзакция мен блокты көрсету",
      c_indexSwap: "Жапырақты басқа орынға ауыстыру",
      c_otherWallet: "Ұйымдікі емес әмиянның мөрлерін алу",

      expected: "мөрленген", got: "бұл көшірме",
      chainTitle: "Блокчейнде тексеру (міндетті емес)",
      chainWhat: "Жоғарыдағы тексеру желісіз, бетке қоса берілген мөрлер тізімі бойынша жүреді. Бұл батырма Zcash сынақ желісінің ашық шолушысынан (CipherScan) транзакция шынымен бар ма және осы блокта өндірілген бе деп сұрайды. Бұл транзакция мен оның блогының нақты екенін дәлелдейді. Мемоны көрсете алмайды: ол шифрланған, сондықтан бұл транзакцияда дәл осы түбір бар екені әлі де мөрлер тізіміне немесе python -m mor verify --ufvk-file KEY --chain zecd командасына сүйенеді.",
      chainPrivacy: "Батырманы баспайынша ештеңе жіберілмейді. Басқаннан кейін шолушы сіздің IP-мекенжайыңызды және осы транзакция нөмірін көреді (құжатты, тұзды немесе дәлелді емес).",
      chainBtn: "Блокчейнде тексеру",
      liveBtn: "Желі арқылы онлайн тексеру",
      liveHint: "mor-seal.pages.dev/api/check жаңа бетте ашылады: үнемі жұмыс істейтін серверіміз шолушыға сол сұрақтарды қойып, mor check-explorer шешімін көрсетеді. Ол тек транзакция мен блок нөмірін алады.",
      chainBusy: "Шолушыдан сұрап жатырмыз…",
      chainOkTitle: "БЛОКЧЕЙНДЕ: транзакция көрсетілген блокта өндірілген",
      chainBadTitle: "БЛОКЧЕЙНМЕН СӘЙКЕС ЕМЕС",
      chainErr: (m) => `Шолушыға қосылу мүмкін болмады (${m}). Жоғарыдағы нәтиже күшінде; қайталап көріңіз немесе іске қосыңыз: python -m mor check-explorer`,
      chainMainnet: "Тірі тексеру тек Zcash сынақ желісіндегі мөрлер үшін қолжетімді.",
      ck_tx_pass: "Шолушы бұл транзакцияны біледі.", ck_tx_fail: "Шолушы мұндай транзакцияны білмейді.",
      ck_mined_pass: (c) => `Ол негізгі тізбекте өндірілген (растаулар: ${c}).`, ck_mined_fail: "Ол өндірілмеген немесе негізгі тізбекте емес.",
      ck_height_pass: (h) => `Ол ${h}-блокта, дәлелде айтылғандай.`, ck_height_fail: (g, h) => `Ол ${g}-блокта, мәлімделген ${h} емес.`,
      ck_block_pass: (x) => `${x}… блогында бұл транзакция бар.`, ck_block_fail: "Блок транзакцияға сәйкес емес.",
      chainTime: (tm) => `Шолушы бойынша блок уақыты: ${tm}.`,
      dChainNote: "Жоғарыдағы батырмасыз бет желіден ештеңе оқымайды. Шолушы осы блоктағы транзакцияны көрсетеді, бірақ оның мемосы шифрланған. Мемоны тек жарияланған көру кілтімен өзіңіз оқу үшін іске қосыңыз (тек көруге арналған zecd әмияны керек, README қараңыз):",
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
    if (typeof renderDemoStatic === "function" && window.MOR_EXAMPLE) { renderDemoStatic(); renderDemo(); }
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
    if (r.inBatch && r.claimed && Number.isInteger(r.claimed.height)) box.append(chainBox(r.claimed.txid, r.claimed.height, r.claimed.network));
    await orgNotes(box);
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
      const revoked = (r.revokedBy || []).length > 0;
      box.className = r.supersededBy.length || revoked ? "bad" : "ok";
      box.append(el("h2", revoked ? t("revoked") : r.supersededBy.length ? t("superseded") : t("sealed")));
      if (revoked) box.append(el("p", t("revokedNote", f.height, r.revokedBy[0].reason), "note"));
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
    for (const s of r.revokedBy || []) row(dl, t("revokedAt"), `${s.height}, ${t("tx")} ${s.txid}`);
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
    if (r.found && r.first) box.append(chainBox(r.first.txid, r.first.height, state.seals.network));
    await orgNotes(box);
    box.append(el("p", t("notProof"), "note"));
  }

  /** The organization's key field: compares fingerprints only; the key itself is never displayed. */
  async function orgNotes(box) {
    const text = $("orgkey").value.trim();
    if (!text) return;
    const bad = Mor.viewingKeyProblem(text);
    if (bad) { box.append(el("p", t(bad === "spending" ? "orgSpending" : "orgFormat"), "note")); return; }
    const fp = await Mor.keyFingerprint(text);
    const listFp = state.seals && state.seals.viewing_key_sha256;
    box.append(el("p", !state.seals ? t("orgLimit") : !listFp ? t("orgNoFp") : listFp === fp ? t("orgSame", fp) : t("orgDiff", fp), "note"));
    if (state.seals && listFp) box.append(el("p", t("orgLimit"), "note"));
  }

  /** "Check on the chain": one opt-in request pair to a public testnet explorer, only after a click.
   * Asks whether txid is mined at height; the memo stays encrypted and unseen (see Mor.chainCheck). */
  function chainBox(txid, height, network) {
    const wrap = el("div", undefined, "chain");
    wrap.append(el("h4", t("chainTitle")), el("p", t("chainWhat"), "note"));
    if (network !== "test") { wrap.append(el("p", t("chainMainnet"), "note")); return wrap; }
    const b = el("button", t("chainBtn")); b.type = "button";
    const res = el("div"); res.setAttribute("aria-live", "polite");
    // "Check online over the network": a plain link to our always-on checker (functions/api/check.js), opened in
    // a new tab, so the page itself still contacts no one but the explorer (CSP connect-src is unchanged).
    const live = el("a", t("liveBtn"), "live");
    const here = /(^|\.)mor-seal\.pages\.dev$/.test(location.hostname) || location.port === "8788";
    live.href = `${here ? "" : "https://mor-seal.pages.dev"}/api/check?txid=${txid}&height=${height}&format=html`;
    live.target = "_blank"; live.rel = "noopener noreferrer";
    wrap.append(b, " ", live, el("p", t("chainPrivacy"), "hint"), el("p", t("liveHint"), "hint"), res);
    b.addEventListener("click", async () => {
      const ask = (url) => fetch(url, { credentials: "omit", referrerPolicy: "no-referrer", cache: "no-store" });
      b.disabled = true;
      res.replaceChildren(el("p", t("chainBusy"), "note"));
      const r = await Mor.chainCheck(txid, height, "test", ask);
      b.disabled = false;
      const parts = [];
      if (r.status === "error") parts.push(el("p", t("chainErr", r.error), "note"));
      else parts.push(el("h4", r.ok ? t("chainOkTitle") : t("chainBadTitle"), r.ok ? "ok" : "bad"));
      const ol = el("ol", undefined, "steps");
      for (const st of r.steps) {
        const k = `ck_${st.id}_${st.status}`;
        const text = st.id === "mined" && st.status === "pass" ? t(k, st.confirmations)
          : st.id === "height" ? (st.status === "pass" ? t(k, st.expected) : t(k, st.got, st.expected))
          : st.id === "block" && st.status === "pass" ? t(k, String(st.hash || "").slice(0, 16)) : t(k);
        stepItem(ol, st.status, text);
      }
      parts.push(ol);
      if (r.ok && r.blockTime) parts.push(el("p", t("chainTime", r.blockTime.replace("T", " ").replace("Z", " UTC")), "note"));
      res.replaceChildren(...parts);
    });
    return wrap;
  }

  async function setFile(f) {
    if (!f) return;
    state.file = await f.arrayBuffer();
    state.fileName = f.name;
    applyLang();
  }


  /* --- the bundled example: five Ashyq Qor documents sealed in one testnet transaction --------------------- */
  const EX = window.MOR_EXAMPLE || null;
  const demo = { doc: 0, mode: null, cheat: null };

  function exDoc() { return EX.docs[demo.doc]; }
  function exBytes() { return Mor.fromB64(exDoc().b64); }
  function exChanged() { const d = exDoc(); return Mor.tamper(exBytes(), d.tamper.find, d.tamper.replace); }
  function blobLink(a, bytes, name, type) {
    if (a.href && a.href.startsWith("blob:")) URL.revokeObjectURL(a.href);
    a.href = URL.createObjectURL(new Blob([bytes], { type }));
    a.download = name;
  }

  function renderDemoStatic() {
    if (!EX) { $("try").style.display = "none"; return; }
    $("exTx").textContent = EX.txid; $("exTx").href = EX.explorerTx;
    $("exBlock").textContent = String(EX.height); $("exBlock").href = EX.explorerBlock;
    $("exMemo").textContent = EX.memo;
    const sel = $("exDoc");
    sel.replaceChildren(...EX.docs.map((d, i) => { const o = el("option", `${d.title[lang] || d.title.en} — ${d.name}`); o.value = String(i); return o; }));
    sel.value = String(demo.doc);
    const d = exDoc();
    blobLink($("exDownload"), exBytes(), d.name, "application/octet-stream");
    blobLink($("exProofDl"), JSON.stringify(d.proof, null, 2) + "\n", d.name + ".mor-proof.json", "application/json");
    $("cheatList").replaceChildren(...["changed", "foreignRoot", "wrongClaim", "indexSwap", "otherWallet"].map((id, i) => {
      const b = el("button"); b.type = "button"; b.dataset.cheat = id;
      b.append(el("b", String(i + 1) + "."), document.createTextNode(t("c_" + id)));
      b.addEventListener("click", () => { demo.mode = "cheat"; demo.cheat = id; renderDemo(true); });
      return b;
    }));
  }

  function preview(bytes, changedLineNo) {
    const lines = new TextDecoder().decode(bytes).replace(/\n$/, "").split("\n");
    const pre = $("exPreview");
    pre.replaceChildren(...lines.map((l, i) => {
      const s = el("span", l || " ");
      s.dataset.n = String(i + 1);
      if (i + 1 === changedLineNo) s.className = "changed";
      return s;
    }));
    const hit = pre.querySelector(".changed");
    if (hit) pre.scrollTop = Math.max(0, hit.offsetTop - pre.clientHeight / 2);
    else pre.scrollTop = 0;
  }

  function stepItem(ol, status, text, codes) {
    const li = el("li", undefined, status);
    li.append(el("span", text));
    for (const [label, value] of codes || []) {
      li.append(el("br"), el("span", label + ": "), el("code", value === null || value === undefined ? "—" : String(value)));
    }
    ol.append(li);
  }

  function stepText(s) {
    switch (s.id) {
      case "leaf": return [s.status === "pass" ? t("dLeafOk", s.index + 1, s.size) : t("dLeafBad", s.index + 1, s.size),
        s.status === "pass" ? [["sha256", s.got]] : [[t("expected"), s.expected], [t("got"), s.got]]];
      case "root": return [s.status === "pass" ? t("dRootOk") : t("dRootBad"),
        s.status === "pass" ? [["root", s.got]] : [[t("expected"), s.expected], [t("got"), s.got]]];
      case "sealed": return [s.status === "pass" ? t("dChainOk", s.height) : t("dSealedBad", s.size), s.status === "pass" ? [["tx", s.txid]] : [["root", s.root]]];
      case "claim": return [s.status === "pass" ? t("dClaimOk", s.height) : t("dClaimBad", s.claimedHeight, s.height),
        s.status === "pass" ? [] : [["tx", s.txid], [t("claimed"), s.claimedTx]]];
      case "who": return [s.status === "pass" ? t("dWhoOk", s.got) : t("dWhoBad", s.got, s.expected), []];
      default: return ["", []];
    }
  }

  let demoRun = 0;
  async function renderDemo(focus) {
    if (!EX) return;
    const box = $("demoResult");
    const runId = ++demoRun;
    const d = exDoc();
    if (!demo.mode) { box.className = ""; box.replaceChildren(); preview(exBytes(), 0); return; }
    let bytes = exBytes(), proof = d.proof, seals = EX.seals, diff = null;
    if (demo.mode === "changed" || (demo.mode === "cheat" && demo.cheat === "changed")) {
      bytes = exChanged();
      diff = Mor.changedLine(exBytes(), bytes);
    } else if (demo.mode === "cheat") {
      const c = (await Mor.cheats(exBytes(), d.proof, EX.seals, exChanged())).find((x) => x.id === demo.cheat);
      bytes = c.bytes; proof = c.proof; seals = c.seals;
    }
    const r = await Mor.verifyExample(bytes, proof, seals, EX.orgKeyFingerprint);
    if (runId !== demoRun) return;
    preview(bytes, diff ? diff.line : 0);
    const parts = [];
    if (r.ok) {
      parts.push(el("h3", t("dOkTitle")), el("p", t("dOkLead", r.hit.height, String(r.hit.time).replace("T", " ").replace("+00:00", ""))));
    } else {
      const title = demo.mode === "changed" ? t("dBadTitle") : `${t("rejected")}: ${t("c_" + demo.cheat)}`;
      parts.push(el("h3", title));
      if (diff) {
        parts.push(el("p", t("dBadLead", diff.line)));
        const box2 = el("div", undefined, "diff");
        box2.append(el("del", "− " + diff.before), el("br"), el("ins", "+ " + diff.after));
        parts.push(box2);
      }
    }
    const ol = el("ol", undefined, "steps");
    for (const s of r.steps) {
      if (s.status === "skip" && s.id !== "sealed") continue;
      if (s.status === "skip") { stepItem(ol, "skip", t("dChainSkip")); continue; }
      const [text, codes] = stepText(s);
      stepItem(ol, s.status, text, codes);
    }
    parts.push(ol);
    if (r.ok) parts.push(chainBox(r.hit.txid, r.hit.height, EX.seals.network));
    parts.push(el("p", t("dWhoNote"), "note"));
    parts.push(el("p", t("dChainNote"), "note"));
    parts.push(el("code", `python -m mor verify ${EX.source}/documents/${d.name} --proof ${EX.source}/proofs/${d.name}.mor-proof.json --ufvk-file ${EX.orgKeyFile} --chain zecd`, "cmd"));
    parts.push(el("p", t("notProof"), "note"));
    box.className = r.ok ? "ok" : "bad";
    box.replaceChildren(...parts);
    if (focus) box.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  if (EX) {
    $("exDoc").addEventListener("change", (e) => { demo.doc = Number(e.target.value) || 0; demo.mode = null; renderDemoStatic(); renderDemo(); });
    $("btnOrig").addEventListener("click", () => { demo.mode = "original"; renderDemo(true); });
    $("btnChanged").addEventListener("click", () => { demo.mode = "changed"; renderDemo(true); });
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
  $("orgkey").addEventListener("input", run);
  const drop = $("drop");
  drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
  drop.addEventListener("dragleave", () => drop.classList.remove("over"));
  drop.addEventListener("drop", (e) => { e.preventDefault(); drop.classList.remove("over"); setFile(e.dataTransfer.files[0]); });
  applyLang();
})();
