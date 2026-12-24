# RD CONTROL

Bitta bot: zaderjka nazorati, stavka, «доброе утро», tanaffus, jarimalar, kassa va haftalik oyliklar, Push, hisobotlar.

## Hozirgi ko'rinish — 📣 Push va 📎 Shablonlar (2026-12-09)

Egasi: «bu yerda xodimlar yo'q, biz bormiz. Biz o'zimizga o'zimiz xo'jayinmiz. Asosiy akk degan gap kerak emas».
«Har bir bo'lim alohida bo'lsin: Push'ga aloqasi bor narsalar Push bo'limida, shablonga aloqasi bor narsalar shablon
bo'limida» (2026-12-09).

- **◆ Bosh menyu:** 📣 Push, 📎 Shablonlar, ⏱ Avto-dojim, ⚙️ Sozlamalar, 🌐 til, 🔒 Qulflash. Tepada — hozirgi Push,
  ketayotgani (jonli son) yoki oxirgi natija va CRM akkaunti; alohida kartada ⏱ Avto-dojim: bot bugun matningizni
  necha marta ko'rdi, kutayotgan lidlar — lid kodi, shablon nomi va qachon ketishi (pastda, «⏱ Avto-dojim»).
- **📣 Push** — faqat Push: 🌅/☀️/🌙, ➕ Yangi Push, 📚 Push'lar, 🏷 Statuslar (🧊 javob bermaganlar ham), 🧾 Natija,
  ⚙️ Push sozlamalari (⛓ zanjir, 🧊). FD'dagi va bugun RD'ga o'tgan yangi lidga Push ketmaydi; baza sanasi yo'q.
- **📎 Shablonlar** — CRM'dagi oddiy shablonlar: qo'shish, 👁 ko'rish, ✏️ nomini o'zgartirish, 🗑 o'chirish,
  📥 guruhdan ko'chirish (pastda, «📎 Shablonlar» va «📥 Guruhdan» bo'limlari).
- **⏱ Avto-dojim** — CRM'da lidga o'z matningizni yozasiz → bot N daqiqadan keyin shablon yuboradi → javob bo'lmasa —
  yana matn (pastda, «⏱ Avto-dojim» bo'limi).
- **⚙️ Sozlamalar:** 🔗 CRM (CRM boti, akkaunt, 🔐 kirishni tekshirish va eslab qolingan PIN — 📣 Push ham,
  📎 Shablonlar ham, ⏱ Avto-dojim ham shu orqali),
  📲 Akkauntlar (Telegram akkauntlarini ulash; CRM qaysi biri orqali — ⚙️ → 🔗 CRM → 📲 Akkaunt),
  🤝 Sheriklar (hammamiz 👑 xo'jayin: yangi sherik — kontakt, @username yoki ID, daraja so'ralmaydi; eski darajasi
  qolgan bo'lsa — «👑 xo'jayin qilish»), 💾 Zaxira nusxa, ⛔ Botni to'xtatish.
- **Yashirilgan** (kodi va ma'lumoti o'chmagan, kerak bo'lsa qaytariladi): 🚨 Nazorat, 💵 Kassa, 👥 Xodimlar,
  📊 Hisobotlar, 👥 Hozir ishda, 📅 Bugun kim qayerda, bosh menyudagi bugungi raqamlar; ⚙️ dagi «Проёб», asosiy
  akkaunt, ishga kelish, tanaffus, jarimalar, zp, ko'chirish, chat qidirish, tozalash, qo'shimcha funksiyalar,
  🔍 CRM'ni o'rganish. Pastdagi «Nima qiladi» — shu bo'limlarning tavsifi.

## Nima qiladi

- **🚨 Nazorat.** Mijoz (vositachi bot) yozsa va 20 daqiqada javob bo'lmasa, «Проёб»ga «задержка» va
  «✅ Выполнено» tugmasi boradi. Faqat ish vaqtida hisoblanadi: kechasi kelgan xabarlar sanalmaydi.
  Javob — har qanday xodim xabari, papka akkauntidan yozilgani ham (Push yuborgan xabarlar sanalmaydi).
  Xodim yozgandan keyin bot yozsa — bu mijozning yangi xabari, unga ham javob kerak.
  Nazorat (🚨 → ⛔/✅), papka nazorati yoki botning o'zi o'chirib qo'yilib, keyin yoqilsa — o'chiq paytdagi javobsiz
  chatlar «задержка» bo'lmaydi, eslatma va jarima ham yo'q, doska ham ularni ko'rsatmaydi; 24 soatdan yangi ochiq
  «задержка» o'z holicha qoladi (javob bilan yopiladi). Yoqilishi bilan topik belgilari (⚡/💊) darhol yangilanadi.
  Ish vaqtida guruhlar har 2 soniyada tekshiriladi (akkaunt «online» qilinmaydi): bot jonli kelgan har xabar
  raqamini eslab qoladi, guruhda tushib qolgan raqam bo'lsa — faqat o'sha xabarlarni olib, tartib bilan ishlaydi.
  Xodim javobi kech topilsa — kutish javob vaqtida yopiladi (noto'g'ri «задержка» va jarima bo'lmaydi).
  Lid xabarini qayta ishlash «Проёб»ga yozishni kutmaydi: Telegram botni sekinlashtirsa ham xabarlar o'z vaqtida.
  Bir-biriga yaqin kechikkan lidlar — 40 soniya kutib (yana 10 soniyada kechikadiganlar ham), ko'pi bilan ~1 daqiqada
  bitta xabarda; keyingisi — pastga yangi xabar.
  Mijoz ketma-ket yozsa (birinchi xabaridan 5 daqiqa ichida) — zaderjka oxirgi xabaridan hisoblanadi
  (🚨 Nazorat → 🔁 Ketma-ket: 3/4/5/7/10/15/20 daqiqa yoki o'chiq).
  «Проёб»ga kim yozadi: 🤖 bot yoki 🔑 asosiy akkaunt (⚙️ → ✍️). Asosiy akkaunt guruhda anonim admin bo'lsa —
  xabarlar «Проёб» nomidan. Bunda «✅ Выполнено» tugmasi bo'lmaydi (zaderjka javob bilan o'zi yopiladi).
  Lid statusi ⚡/💊 (Клоун, Мариновка) — zaderjka emas: status qo'yilsa kutish bekor, ochiq zaderjka yopiladi.
  Xodimning `/status` buyrug'i va vositachi botning status menyusi mijoz xabari hisoblanmaydi.
  **Papkalar:** 🚨 Nazorat → 📁 Papkalar — asosiy akkauntdagi papkalar ro'yxati; ➕ — qo'shish (guruhlari o'zi
  keladi), ✅ — ochish: 👤 javob beradigan xodimlar, nazorat, o'chirish. Har papkada 🔥 lidlar soni.
- **🎬 Stavka.** Yangi chatda birinchi stavka 20 daqiqada, keyingilari ham 20 daqiqada kelishi kerak.
  Kelmasa, «ставка» deb eslatadi (eng ko'pi 3 marta). Xodimning o'z videosi ham stavka hisoblanadi.
  3 ta stavka kelsa — stavka tugaydi. Kelmasa — 3-eslatmadan keyin stavka tugaydi va keyingi xabarlar oddiy
  zaderjka hisoblanadi (vaqt chegarasi yo'q). Stavka paytida lid ham, xodim ham nima yozsa — zaderjka emas.
  Topik ma'lumoti kech kelsa ham (yangi lid aniqlanmay qolsa) — birinchi stavka videosi kelganda yoki topik
  ochilgan vaqti bilinganda stavka o'sha paytdan boshlanadi. Stavka videosi kech topilsa ham (Telegram kech bersa) —
  stavka sifatida sanaladi. (Eski versiyada «🔒 Qattiq rejim» tugmasi aslida
  stavkani o'chirardi — yangilangach stavka bir marta o'zi qayta yoqiladi.)
- **🔔 Eslatmalar** (🚨 Nazorat → 🔔), faqat xodimlarga, «Проёб»da, faqat ish vaqtida:
  - 🆕 **Yangi lid jim** — bugun kelgan yangi lidga stavkadan keyin 2 soat hech kim yozmasa (lid ham, xodim ham,
    Push ham) — har RD alohida xabar, o'sha kuni ishdagi xodimlar belgilanadi.
  - 💳 **To'lov eslatmasi** — xodim kartani yubordi (/rek /dep /cash), keyin 15 daqiqa hech kim yozmadi —
    kartani yuborgan xodim belgilanadi: «уточните у клиента оплату». Mijozga hech narsa ketmaydi.
  Vaqtlar (yoki o'chirish) — shu ekranda.
- **🌙 Kun oxiri.** Ish vaqti tugagach (23:01) javobsiz chatlar ro'yxati «Проёб»ga boradi:
  «доведите работу до конца». Ertalab ular uchun zaderjka yozilmaydi.
- **💸 Jarimalar** (🚨 Nazorat → 💸 Jarimalar). Summalarni o'zingiz yozasiz va o'zgartirasiz.
  - ⏰ **Zaderjka** — «zinapoya», masalan `0 5 10 20`: 1-si 0 $, 2-si 5 $, 3-si 10 $, 4-si va keyingilari 20 $
    (oxirgisi takrorlanadi). Har kuni noldan. 1 ta zaderjka = «задержка» → eslatma (3/5/10/15/20/30 daqiqa) → muhlat
    (3/5/10/15) → javob bo'lmasa. Bir vaqtda va keyingi 30 daqiqada kechikkan lidlar — o'sha 1 ta (5 lid ≠ 5 jarima).
    Eslatma: «⏰ Ответьте в течение 5 мин — иначе штраф 5 $ (каждому)» (summalar har xil bo'lsa — har kimniki
    alohida). Jarima: «💸 @xodim, вам штраф 10 $ за задержку (2-я за сегодня)».
  - 🕘 **Kech qolish** — necha daqiqa kech qolganiga qarab (🚨 Nazorat → 💸 Jarimalar → 🕘 → ✏️ Jadvalni
    o'zgartirish). Hozirgi jadval: 30 daq → 10 $, 40 daq → 15 $, 1 soat → 25 $, 2 soat → 50 $. Har summa o'sha
    daqiqadan boshlab (35 daq → 10 $); birinchisidan kam (masalan, 20 daq) — 0 $, faqat xabar. 15 daqiqadan kam —
    xabar ham yo'q. Jadvalni shunday yozasiz: `30-10`, `40-15`, `60-25`, `2ч-50` (har biri yangi qatorda), `0` — o'chirish.
    «🕘 @xodim, вы опоздали на 40 мин — вам штраф 15 $ (2-е опоздание за неделю)» (haftadagi nechanchisi — dushanbadan).
  - ✍️ **Qo'lda** — «Проёб»da `@xodim штраф 5` (yoki xodim xabariga javob qilib `штраф 5`). Eski xabarga javob
    bo'lsa — o'sha kunga yoziladi: kechagi hisobotga `бонус 5` — hisobotdagi kunga (bugunga emas).
  Bitta RD — bitta xodim (📅 Bugun kim qayerda). Tanaffusdagi xodimga jarima yo'q.
  Jarimalar o'chiq bo'lsa — «штраф» so'zi hech qayerda chiqmaydi va hech narsa sanalmaydi.
  Guruhdagi e'lon yoki qoida (masalan «bugun 10 000 kassa qilganga 20 $ бонус») jarima/bonus deb o'qilmaydi —
  faqat xodim ko'rsatilgan qisqa buyruq.
- **🧹 «Проёб»ni tozalash.** Zaderjka xabari — xodim javob berganidan 10 daqiqa keyin o'chadi; boshqa avtomat
  xabarlar (soviyotgan va jim yangi lidlar, to'lov eslatmasi, kechikish, Push tugadi, jarima ogohlantirishi,
  stavka) — 1 soatdan keyin. Vaqtni o'zingiz
  tanlaysiz: 🚨 Nazorat → 🧹 Tozalash (0 — o'chmaydi). Jarima yozilgan xabar («💸 штраф», jarimali
  kechikish) o'chmaydi. Buyruqqa javoblar va doska ham o'chmaydi; hisob botda qoladi. Botga guruhda «Xabarlarni
  o'chirish» huquqi kerak.
- **📌 Doska.** «Проёб» tepasida qadalgan «Задержки сейчас», har RD bitta qisqa qator (bosh menyudagi bilan bir xil):
  «🔴 RD 7 — задержка: 2 · ждут 5» · «🟡 RD 9 — скоро задержка: 1 · ждут 3» (15+ daqiqa kutgan, zaderjkaga 5
  daqiqa qoldi) · «☕ RD 3 — перерыв до 21:05 · ждут 4» (xodim tanaffusda, soat to'xtagan) · «🟢 RD 1» — hammasi
  joyida. «ждут N» — shu RD da javob kutayotgan lidlar. Pul yo'q. Taxminan har 10 soniyada o'z joyida
  yangilanadi (boshqa xabarlar uni to'xtatmaydi); Telegram «kuting» desa — kutib davom etadi; doska o'chirilsa —
  qayta yozib, qadaydi. 🚨 Nazorat → 📌 Doska (yoqish / o'chirish). Botga guruhda «Xabarlarni qadash» huquqi kerak.
- **🙋 Ishga kelish.** «Проёб»ga istalgan xabari (kechki kassa hisobotidan tashqari) YOKI lidga birinchi yozuvi —
  ishga keldi (qaysi biri oldin bo'lsa). 15+ daqiqa kech kelsa «Проёб»ga:
  «🕘 @xodim, вы опоздали на 25 мин …» (tagida mayda: «начало в 10:25 · по графику 10:00»).
  Ish boshlanib 15 daqiqada hali ko'rinmaganlarga eslatma boradi; dam olayotganlar belgilanmaydi.
  «Ishga kelish» nazorati o'chiq bo'lsa ham bot kim ishdaligini jim belgilaydi — bosh menyuda «🙋 Ishda» va
  «👥 Hozir ishda» to'g'ri ko'rsatadi; lekin kech qolish xabari, eslatma va jarima bo'lmaydi.
- **☕ Tanaffus.** «атайду», «отойду 30», «перерыв», «obedga», «perekur» va h.k. (o'z so'zlaringizni ham qo'shasiz:
  ⚙️ → ☕ Tanaffus → ➕ Boshlash so'zlari / ➕ Qaytish so'zlari) — bot javob beradi: «☕ @xodim — перерыв до 14:30 (1)» ((1) — bugungi nechanchi tanaffus). Zaderjka xabarida:
  «☕ Baxa на перерыве до 14:30». Tanaffus vaqtida lidga yozsa — tanaffus davom etadi; vaqt tugagach lidga yoki
  «Проёб»ga yozsa — qaytdi; «тут» / «keldim» — istalgan payt qaytdi (bot 👍 bosadi). Vaqt tugab 3 daqiqa
  hech qayerga yozmasa — «☕ перерыв · @xodim — время перерыва вышло!» (tanaffus oxirida lidga yozib turgan bo'lsa —
  eslatma yo'q, u allaqachon ishlayapti).
  Xodim tanaffusda bo'lsa — uning RD si bo'yicha «задержка», eslatma va jarima chiqmaydi (vaqt to'xtab turadi).
  Qaytgach 8 daqiqa beriladi (⚙️ → ☕ Tanaffus → ⚡): tanaffusdan oldin chiqqan «задержка»ning eslatmasi shu
  vaqtgacha suriladi, keyin odatdagidek: 5 daqiqada javob bo'lmasa — jarima. Qaytgan xodimga «ускорьтесь» xabari
  yuborilmaydi (egasi, 2026-11-11).
- **👥 Hozir ishda** (bosh menyu). Har 3 soniyada tekshiriladi, nimadir o'zgarsa — o'z joyida yangilanadi. Har xodim: 🟢 ishda · ☕ tanaffus (qachongacha) ·
  ⚪ hali kelmagan · 🛌 dam olishda; ⏱ uning RD sida javob kutayotgan lidlar (🔴 — zaderjka); ✍️ lidga oxirgi
  yozgani; 🚨 bugungi «задержка»lar.
- **📅 Bugun kim qayerda** (bosh menyu yoki 👥 Xodimlar). Har RD da bugun bitta xodim. «🛌 Kim ishlamaydi» (shu kunga) va
  bo'sh qolgan RD ga boshqa xodimni qo'yish. 👑 Siz ham shu ro'yxatda (dam olsangiz — belgilaysiz); RD ingiz belgilanmagan
  bo'lsa, ekranda qayerdan belgilash yozilgan (👥 Xodimlar → siz → ⚙️ → 📁 Papkalar). Belgilash, jarima, eslatmalar shu ro'yxat
  bo'yicha. Bo'sh qolgan RD menyudagi «📅 Bugun kim qayerda» tugmasida ❗ bilan ko'rinadi.
- **🏆 Haftalik ball** (👥 Xodimlar → 🏆). Har xodimga 0–100: ⚡ tezlik · 🚨 zaderjka · 💳 karta · 🕘 intizom (har
  biri 25). 🔥 — ketma-ket zaderjkasiz ish kunlari, bir qator maslahat. Haftada 20 tadan kam javob — ball yo'q.
  «Проёб»da /statistika — ball bo'yicha 🥇🥈🥉; xodim o'z balini haftalik zp xabarida ko'radi. Pulga bog'lanmagan.
- **💵 Kassa.** Kassa — cheklar yig'indisi (1950 + 2600 = 4 550); zp — $ da. «Проёб»dagi cheklar, jarima, bonus, avanslar.
  - **Hisobotni botning o'ziga yozish mumkin:** tepasida ism bilan, masalan `Baxa` / `rd 19.10` / `1950` / `2600`.
    Ism bo'lmasa yoki bot tanimasa — «Kimning hisoboti?» deb so'raydi, tagida «➕ Yangi xodim» tugmasi bor
    (ism yozilgan bo'lsa — o'sha ism bilan qo'shadi, bo'lmasa — ismni so'raydi).
    Telefon raqami (`+998 90 123 45 67`, `998901234567`, `90 123 45 67`) hisobot hisoblanmaydi.
    Ism notanish bo'lsa — «➕ Yangi xodim: Baxa» tugmasi chiqadi (shunday tanishtirasiz). Jarima ham:
    `@ivan штраф 5`. Guruhda ham xuddi shunday. Botga yozilgani bugunga yoziladi; boshqa kun uchun bo'lsa —
    «✍ YOZILDI» ostidagi kunni bosasiz (oxirgi 7 kun).
  - **Xodim kartasidan ⚠️ Jarima / 🎁 Bonus / 💸 Avans** — bot «qaysi kun uchun?» deb kunni tugmalar bilan
    ko'rsatadi: kartada o'tgan hafta ochiq bo'lsa — o'sha hafta kunlari (oldindan — haftaning oxirgi kuni),
    joriy davrda — oxirgi 7 kun (oldindan — bugun).
  - **👑 Bu menman** — xodim kartasida (faqat egaga). Bosilsa, bot shu xodimni siz deb biladi: uning kassasidan
    foizingiz va boshqa xodimlardan ulushingiz «👑 Siz» kartasida birga; uning zp si «Xodimlar zp si»ga
    qo'shilmaydi; «Проёб»ga ismsiz yozgan hisobotingiz — sizniki. Qaytarish: ⚙️ Sozlamalar → 🏷 Turi.
  - **🤝 Artur (hamkor)** — botda «🤝 Hamkor» turida bo'lishi kerak (👥 Xodimlar → Artur → ⚙️ → 🏷 Turi). Shunda:
    Artur — o'z ulushi (50%, yoki 🧮 Haftalik zp dagi «qolgani») + jarimalar − bonuslar (bonusni Artur to'laydi,
    jarimalar unga). Belgilanmagan bo'lsa,
    «💼 Siz» kartasida «⚠️ Artur (hamkor) botda belgilanmagan» chiqadi va 🧮 Tekshiruv ⚠️ bo'ladi.
    **Artur botga qanday kiradi (oddiy yo'l):** 👥 Xodimlar → alohida **«🤝 Artur — botga ulash»** tugmasi → uning
    @username ini yozing; keyin Artur botda /start bossin — bot uni o'zi taniydi (admin qilish shart emas). Ulangach
    tugma «🤝 Artur · ✅ botda» bo'ladi. Botda hamkor yozuvi hali yo'q bo'lsa — shu tugma «Artur @artur» deb yozganda
    uni qo'shadi. Artur faqat ko'radi: 💵 Kassa (📊 Hisobot —
    hamma zp lar foizlari bilan, 📅 Kunma-kun, 👥 Xodimlar), 🚨 zaderjka doskasi, lidlar (📊 Hisobotlar). Foiz
    o'zgartirish, 🧮 Haftalik zp, Push, sozlamalar, pul amallari va PDF — unda yo'q. Xodim hisobot tashlaganda sizga
    keladigan kunlik xulosa (Дата · Касса · Кол-во рд, 🎯 bonus bilan) va kunlik 📊 hisobot (daromadingizsiz) unga
    ham boradi. Artur sizni ham xodim sifatida ko'radi: kassangiz, cheklaringiz va zp ingiz (har xodimdan ulushingiz
    bilan — egasi, 2026-11-12: «ha, ko'rinsin»).
    Daromadingiz va pul amallari — faqat sizda. Boshqa adminlar sizni ko'rmaydi. (Artur admin bo'lsa ham —
    ⚙️ → 👮 Adminlar — avvalgidek ishlaydi.)
  - **🚪 Artur endi yo'q** (egasi, 2026-11-17: «men va bitta odam, 2 papka»): 👥 Xodimlar → Artur → «🚪 Artur endi
    yo'q» → qaysi kundan (shu hafta dushanbasidan / bugundan / o'tgan hafta dushanbasidan). O'sha kundan: Artur ulushi
    yo'q — kassa xodimlar zp si va sizga; 🎯 papka bonusi — ishlaganga; sizning o'z ishingiz 100% (`× 100%`); 💼 kartada
    «🤝 Hamkor yo'q» (⚠️ emas); Artur arxivga o'tadi va botga kira olmaydi; uning tugmalari yo'qoladi. **O'tgan kunlar
    o'zgarmaydi** — Artur o'sha kungacha hisoblanadi. Qaytarish: 🗄 Arxiv → Artur → ♻️ Qaytarish. Ikkinchi odam o'z
    kassasini to'liq olsa — uning 💯 Foizi → 100.
  - **🤝 Artur o'zi ishlagan kun** — 🔁 Kim ishladi → kun → pastdagi alohida **«🤝 Artur ishladi (foiz bilan)»**
    tugmasi (xodimlar orasida emas; faqat sizga) → foiz (30 / 36 / 40 / 50 yoki o'zingiz yozasiz). O'sha kungi cheklar × shu foiz Artur jamisiga qo'shiladi: «− Artur: … + o'zi ishlagan 8 $».
    🧮 Tekshiruv ✅ bo'lib qoladi (pul yo'qolmaydi).
  - **💼 Siz kartasi:** Kassa − Artur (ulushi + jarimalar − bonuslar) − Xodimlar zp si (zp + bonuslar − jarimalar)
    = Daromadingiz. O'z akkauntingizda siz ishlagan qismdan ham o'z foizingiz olinadi, qolgani Arturga (egasi,
    2026-11-12: «bu hafta yaxshi ishlayapman — foizimni oshirdim»; oldin u yerda 50/50 bo'linardi). 👑 Kabinetingizda
    ham «🔁 Kim ishladi» bor — dam olgan kuningiz akkauntingizda kim ishlaganini belgilaysiz. Xodim akkauntida o'zingiz ham ishlagan bo'lsangiz — o'sha qismdan sizga o'z foizingiz (masalan
    50%), qolgani Arturga; «siz %» (masalan 14%) faqat xodimning o'zi ishlagan qismidan olinadi. Masalan: Bayzed
    621 $, siz ishlagan 372 $ → 372 × 50% + (621 − 372) × 14% = 186 + 34.86 = 220.86 $. Akkauntda o'rniga boshqa
    xodim ishlagan bo'lsa — o'sha qismdan «siz %» ishlagan xodimning o'z foizi: Adam o'rniga Cred ishlasa — 125 × 20%
    (Credniki) = 25 $, Adamning 14% i emas; qolgani Arturga.
  - **👑 Sizning zp ingiz — o'z ishingiz + har xodimdan ulushingiz, bitta joyda** (💰 Zp ichida, tepada; egasi,
    2026-11-12: «faqat o'zimning 50% im turibdi, ulushim eng pastida — bunday demagandim»):
    `o'z akkaunti: 24 $ × 50% = 12 $` · `Cred · RD 9: 288 $ × 20% = 57.60 $` ·
    `Adam · RD 3 · Cred ishlagan: 125 $ × 20% = 25 $` (o'rniga ishlagan — uning foizi) · «siz %» yozilmagan akkaunt —
    `Lazarus: sizga 39.20 $`; oxirida `= 12 + ulush 121.80 + 10 = 143.80 $` — bu «Daromadingiz» bilan teng.
    Shunday — 📊 Hisobotda, 👑 kabinetingizda, 📅 Kunma-kunda, 👥 Xodimlar kassasi ro'yxatida («zp 12 $ + ulush … =
    …») va PDF da. «💼 Siz» kartasining pastidagi alohida «📈 Ulushingiz» bloki olib tashlandi.
  - **Xodim zp si (kartada, hisobotda, PDF da, xodimga xabarda)** — qisqa va tartibli:
    `RD 3: 119 $ × 41% = 48.79 $` (boshqa akkauntda ishlagan bo'lsa — `RD 1 · Bayzed akk: 372 $ × 50% = 186 $`,
    keyin `Zp jami`); `+ Bonuslar: 116 $` va `− Jarimalar: 15 $` — jami bilan, ostida kunma-kun
    (`29.10 — zaderjka 10 $ · RD 3`, `28.10 — kech qolish 15 $`, `28.10 — 5 $ · Adam akk · RD 3`); oxirida hisob:
    `= 48.79 + 116 − 15 − 20 = 129.79 $`. Guruh buyrug'i matni va avtomatik uzun izohlar ko'rsatilmaydi.
  - **Kimdir o'rniga ishlasa — bonus/jarima ishlaganga.** Biror kuni xodimning akkauntida butun kun boshqa odam
    ishlagan bo'lsa (🔁 Kim ishladi) va xodimning o'zi o'sha kuni hech qayerda ishlamagan bo'lsa — o'sha kunga
    unga yozilgan bonus va jarima (qo'lda, guruhdan, zaderjka) o'rniga ishlagan odamga hisoblanadi. Uning kartasida:
    «+ bonus 5 $ (28.10 · Adam akkauntida)»; xodimnikida: «↪ bonus 5 $ (28.10) → Cassius o'rniga ishlagan» (hisobga
    kirmaydi). Kech qolish jarimasi va avans — shaxsiy, o'tmaydi. Bir kunda ikkalasi ham ishlagan bo'lsa — kimniki
    ekanini bot bilmaydi, yozilgan odamda qoladi. Kassa hisobotiga javob qilib yozilgan bonus — o'sha hisobotni kim
    ishlagan bo'lsa, o'shanga. «🔁 Kim ishladi» belgisi o'sha kunda saqlanadi: hisobot xabari tahrirlansa, o'sha kunga
    to'liqroq hisobot kelsa yoki chek qo'lda qo'shilsa ham zp belgilangan odamga (umumiy akkauntda har hisobot
    avvalgidek alohida so'raladi).
  - Bosh menyuda — 💰 **Cash**: dushanbadan beri jami kassa ($, faqat egaga); **🔗 Bugungi cheklar** (faqat egaga) —
    xodimlar bugun botga yozgan cheklar, har xodim bir qatorda: `Cred — 8 550 · 3 rd · 34 $` (kassa · nechta rd ·
    $ prays bo'yicha; ❓ — praysda yo'q summa bor) va «Jami»; /delete qilinganlari kirmaydi. Va «Задержки сейчас» — har RD
    bitta qisqa qator (📌 doskadagi bilan bir xil: 🔴 задержка · 🟡 скоро задержка · ☕ перерыв · 🟢, «ждут N»).
    Hammasi bitta ramkada. Menyu o‘z joyida yangilanadi: 5 soniyada bir tekshiriladi, faqat raqam o'zgarsa
    tahrirlanadi (tugma bosilgan paytda tegmaydi). Soatda soniya yo'q: har soniya tahrirlansa, Telegram tugmalarni
    sekinlatadi. «🙋 Ishda — 3 / 4» — bugun ishlaydigan 4 xodimdan 3 tasi kelgan; «🚨 Bugungi zaderjkalar» — bugun
    nechta lid zaderjkaga tushgan (👥 Hozir ishda va 📊 hisobotlarda ham shu hisob).
    Kassa bo'limida — cheklar yig'indisi, har birining $ i va jami, 🏆 top 3.
  - **Kassa menyusi — 7 tugma** (ishlatilish tartibida): ❓ Savollar · ✅ Kunni yopish · 📊 Hisobot · 📅 Kunma-kun ·
    🧮 Haftalik zp · 👥 Xodimlar · ⚙️ Sozlamalar. Hech qaysi funksiya o'chmagan — joyi o'zgargan:
    🗓 Oy yakuni, 🏆 Reyting, 📄 PDF — 📊 Hisobot ichida; 📋 To'lov ro'yxati — 🧮 Haftalik zp ichida (📊 Hisobot
    ostidan olib tashlandi);
    💲 Prays, 🤝 Ulushlar, 📜 Tarix, ⚙️ Zp hisoblash usuli — ⚙️ Sozlamalar ichida.
  - **📅 Kunma-kun** (💵 Kassa → 📅 Kunma-kun; 📊 Hisobot ostidagi kun qatori va ✅ Kunni yopish dan ham): bugundan
    boshlanadi; eng pastda («‹ Orqaga» ustida) `◀ 11.11 · 📅 12.11 · 13.11 ▶` — 📊 Hisobotdagi bilan aynan bir joyda
    (tugma pastdan tepaga sakramaydi); ertangi kun hali yo'q — ▶ ko'rinmaydi.
    Har kim alohida: kassa, Кол-во рд, $ (faqat sizga), zp, bonus, jarima, avans va jami; pastda jami kassa va
    xodimlarga jami (hafta hisoblanmagan bo'lsa — «≈ taxminiy»); sizga — 🤝 Artur ulushi va 🎯 kassa bonusi (qaysi RD,
    nima uchun). Cheklar (🧾), 📜 Tarix va 🔒 Kunni yopish — avvalgidek. ◀ ▶ bilan kun almashtirilsa ham «‹ Orqaga» —
    kirgan joyingizga (kunlar birma-bir qaytib chiqmaydi).
  - **📊 Hisobot.** Davr (bugun / kecha / hafta / oy / sana) → kassa; eng pastda («‹ Orqaga» ustida) kun qatori:
    `◀ 11.11` · `📅 12.11` · `13.11 ▶` — o'rtadagisi davrning oxirgi kunini (bugundan keyin emas) ochadi, chetlari —
    oldingi va keyingi kun (ertangi kun hali yo'q bo'lsa ▶ chiqmaydi). Keyin 🏆 Reyting, 📄 PDF, oy tanlansa —
    🗓 Oy yakuni. «📋 To'lov ro'yxati» va «📅 Kunlar bo'yicha» bu yerdan olib tashlandi. O'tgan hafta bilan
    solishtirish (↑ / ↓ %).
  - **🏆 Umumiy reyting** — 📊 Hisobot → «🏆 Reyting — boshidan»: boshlang'ich (oldingi haftalar) kassa + 19.10 dan
    keyingi cheklar. Guruhda `/topall`. Boshlang'ich raqamlar: o'sha ekranda 📌.
  - **🧮 Haftalik zp** — bitta joyda 2 qadam. 1) Hafta (Du–Ya) tugagach bosasiz, bot o'tgan haftadagi foizlarni
    ko'rsatadi: «Bayzed: Bayzed 41% · Siz 14% · Artur qolgani». O'zgarmagan bo'lsa — «✅ O'zgarmadi — hisoblash».
    O'zgargan bo'lsa — ismni bosib yangi sonni yozasiz (masalan `41 14`). Yangi xodim bo'lsa, bot o'zi so'raydi.
    O'zgarish faqat shu haftadan: o'tgan haftalar buzilmaydi. 2) **📋 To'lov ro'yxati** — kimga qancha,
    «✅ To'landi». Keyingi hafta noldan. Akkauntda o'rniga boshqasi ishlagan bo'lsa — alohida qatorda:
    «↳ Cred ishlagan: 125 $ — Cred 36% (45 $), sizga 20% (25 $), Artur — qolgani (55 $)». «Siz %» yozilmagan
    akkaunt (masalan yangi xodim) eski usulda hisoblanadi (Artur 50%, sizga qolgani) — hisobotdagi 🧮 Tekshiruvda
    «⚠️ … «Siz %» yozilmagan» chiqadi.
  - **👥 Xodimlar** (kassa ichida) — shu / o'tgan hafta har xodim bir qatorda: kassa · Кол-во рд · $ · zp
    («≈» — hafta hali hisoblanmagan). Ismni bosing — xodim kartasi (jarima, bonus, cheklar, PDF).
  - **🤝 Ulushlar** (⚙️ Sozlamalar). Masalan «Baxa oyligidan 5% → Bayzed». Kim to'laydi: xodimdan ushlanadi, siz yoki Artur.
    Sizga yozilgan ulush — «Daromadingiz»ga, Arturga yozilgani — Arturga qo'shiladi.
  - **✅ Kunni yopish.** Hamma hisobot tushgach bosasiz. Ro'yxatda faqat cheki bor kunlar: «⏳ 29.10 — 5 chek ·
    10 550». Yopilgan kunni faqat siz o'zgartira olasiz. Yopilgan kunga yangi hisobot kelsa, sizga xabar keladi.
  - **📜 Tarix** (⚙️ Sozlamalar). Kim, qachon, nimani o'zgartirgani (eski → yangi).
  - **🧮 Tekshiruv.** Hisobotda: Kassa = Artur (jarima/bonus bilan) + xodimlar (zp + bonus − jarima) + ulushlar +
    sizga ✅.
  - Zp hisoblash usuli: **tugma bilan** (odatiy) / **avtomatik** / **o'chiq** (o'zingiz hisoblaysiz).
  - Har hisobotdan keyin sizga xodimning shu kungi xulosasi keladi (eski kassa botidagidek, doim ruscha — menyu
    o'zbekcha bo'lsa ham):
    `Adam` / `Дата: 19.10` / `Касса: 17,100` / `Кол-во рд: 8` / `Касса ($): 64$`. Shu kunga yana hisobot kelsa —
    eskisi o'chadi, kunning jami bilan yangisi keladi.
  - **🎯 Kassa bonusi — har RD papka × kun alohida.** Artur bor kunlarda — Arturniki (pastda). **Artur yo'q kunlarda —
    o'sha kuni shu papkada ishlagan odamniki** (egasi, 2026-11-17): xodimning zp jamisiga qo'shiladi («+ 🎯 Kassa
    bonuslari: 20 $ · 16.11 · RD 3 — 20 $», xodimga xabarda «Бонус за кассу: +20 $»), sizniki — daromadingizga
    («+ 🎯 kassa bonusingiz 20 $»). Kassadan tashqari pul: 🧮 Tekshiruvga kirmaydi. Panelda va 📅 Kunda har bonus
    yonida kimga ketgani: «→ Cred». Bir RD ning bir kunlik kassasi 20 000 va undan
    ko'p — 20 $, 27 000 va undan ko'p — 30 $ (20 o'rniga); 11 va undan ko'p chek — yana 15 $. Cred bugun o'z RD
    si va Lazarus o'rniga RD 8 da ishlasa — ikkala RD ning kassasi qo'shilmaydi, har biri o'zicha. RD — achotdagi
    `Rd3 04.11` dan (bot har chekda saqlaydi); RD raqami yo'q eski hisobot — akkaunt bo'yicha. Sizga keladigan xulosada:
    `Касса: 22,560 = 20$+` / `Кол-во рд: 8` / `Бонус: 20$` / `Касса ($): 88$` / `Итого: 88 + 20 = 108$` (bir kunda
    ikki RD bo'lsa — har RD alohida qator). Bonus haftalik hisobda Artur jamisiga qo'shiladi («🎯 Arturga kassa
    bonuslari: 65 $ (RD 8 30 · RD 9 35) · Artur jami …» — 📋 To'lov ro'yxatida ham), daromadingiz va xodimlar zp si
    o'zgarmaydi. **Alohida panel:** 📊 Hisobot → «🎯 Kassa bonuslari» — qaysi kuni, qaysi RD, nima uchun, qancha
    (`05.11 · RD 9 — kassa 22 000 → 20 $ · 11 rd → 15 $ = 35 $`), jami; xodimlar zp sisiz; davr tugmalari va 📄 PDF.
    Buni faqat siz ko'rasiz (adminlar, xodimlar va «Проёб» — yo'q). Summalar: `kbonus_kassa`, `kbonus_checks`.
  - **🔗 Xodim chekni botga yozadi** (shaxsiy chatda): topik havolasi va pastida summa
    (`https://t.me/c/…/56` / `1950`, yoki `11) 1950`, `3.500`; 3 xonali summa ham: `39)290`). Bot 👍 bosadi va
    hisoblab boradi; havoladan
    RD va lid kelgan kun (topik ochilgan) aniqlanadi. Xato — o'sha xabarga javob qilib
    `/delete`: hisobdan chiqadi, xabar chatda qoladi, bot 👎 bosadi. Xabar tahrirlansa — bot qayta o'qib
    javob yozadi («✏️ Изменено: 2000 → 1970 ✅» yoki «✅ Принято»), u 5 daqiqada o'chadi. Kechqurun `/gaz` —
    bot bitta tayyor achot beradi, har chekda RD raqami: `10.09 1818` / `Rd3 11.10` (bo'sh qator, keyingi chek;
    `10.09` — lid kelgan kun, `Rd3` — havola qaysi RD dan, `11.10` — chek kuni). Xodim uni «Проёб»ga tashlaydi —
    kassa o'sha yerda hozirgidek hisoblanadi. Havola qaysi RD dan bo'lishidan qat'i nazar, kassa ham, zp ham
    achotni tashlagan xodimniki. Har `/gaz` — faqat hali achotga kirmagan cheklar (achotga kirgani qayta kirmaydi —
    kassada ikki marta sanalmaydi); cheklar bir necha kunniki bo'lsa (kecha `/gaz` qilinmagan) — har kun alohida
    achot xabari (eskisi oldin), xodim har birini «Проёб»ga tashlaydi — kunlar aralashmaydi. Bunday achot «Проёб»da
    eski hisobotni almashtirmaydi (summalar mos kelsa ham); o'sha achot ikki marta tashlansa — «takrormi?» so'raladi.
    Kecha `/gaz` qilinmagan bo'lsa (masalan kechagi cheklar ertalab yuborildi) — `/gaz` bosilganda bot avval bir marta
    so'raydi: «📅 Отчёта за 10.11 не было. Чеки, отправленные сегодня (2), — за какой день?» [10.11] [11.11]; tanlangan
    kunga achot beradi. Keyingi `/gaz` (bugungi cheklar) — savolsiz, faqat yangilari: ertalabkisi bilan qo'shilmaydi.
    `/gaz` dan keyin 3 soat ichida yangi chek kelsa — bot so'raydi:
    «📅 Отчёт за 04.11 уже был. Этот чек за какой день?» [04.11] [05.11]. Kechagi (yoki oldingi) chekni tahrirlasa
    yoki `/delete` qilsa — kuni o'zgarmaydi; achot «Проёб»da qabul qilingan bo'lsa kassadagi chek ham o'zgaradi/
    o'chadi («✅ Касса за 03.11 исправлена»); hali tashlanmagan bo'lsa — o'sha kun keyingi `/gaz` ga to'liq kiradi;
    kun yopilgan bo'lsa — kassaga tegilmaydi, sizga xabar keladi. «RD 3.1» papkasi ham achotda `Rd3`. Topik bizning RD larda topilmasa (xodim
    bizga aloqasi yo'q RD da ishlagan) — chek qabul qilinadi va bot chek ostida so'raydi «Когда пришёл лид?»; xodim
    sanani yozadi (`10.09` — savolga javob qilib yoki shunchaki) — achotda `10.09 4000` / `Rd 11.10` (RD raqamisiz).
    Javob bo'lmasa — sanasiz, `/gaz` da «⚠️ Без даты лида». Botga yuborilgan chek kassaga faqat «Проёб»ga tashlangan
    achot orqali tushadi; achotdan keyin xabarga yangi summa qo'shilsa — kassaga emas, keyingi `/gaz` ga
    («➕ 2600 — новый чек: войдёт в отчёт при /gaz»). Asosiy akkaunt ko'rmaydigan RD da xodim havolasiz
    yozadi — summa va lid kelgan kun: `1950 10.09`, `1950` / `10.09` (pastida), `1950. 10.09`; bot 👍 bosadi va
    so'ramaydi (faqat `1950` — sanani so'raydi). Guruhimizdan, lekin lid topigidan emas («General» yoki topiksiz
    xabar) havola — bot 🧐 bosadi (Telegram bermasa — 🤨), chek hisobga kirmaydi. Pereslat qilingan xabar — ichida havola
    va summa bo'lsa qabul qilinadi. «Проёб» `Rd3 11.10`, `Rd 3 11.10`, `Rd3.1 11.10` dagi sanani o'qiydi (eski
    `Rd 11.10` avvalgidek); `Rd` li achotda 3 xonali summa ham chek (`03.11 290` / `Rd3 04.11`), `Rd` siz matnda —
    avvalgidek 300 dan kichik son summa emas. Narxlar ro'yxatida yo'q summa (masalan 290) — bot narxini sizdan
    so'raydi. Xabar matni saqlanmaydi — faqat summa, topik raqami, RD va vaqt.
    **Siz (ega) ham** RD da ishlasangiz — panel chatiga xuddi xodimdek yozing: havola + summa yoki havolasiz
    `1950 10.09` — 👍, «Когда пришёл лид?», tahrir, javob qilib `/delete`, `/gaz` (cheklar «👑 Bu menman» yozuvingizga).
    Xodimning chekini (havola + summa) panel chatiga **pereslat** qilsangiz — chek asl yozgan xodimniki (Credning
    cheki — Credga, sizga emas), kuni — u yozgan vaqt; o'sha xodimning `/gaz` achotiga kiradi. Bitta xabarni ikki
    marta pereslat qilsangiz — bir marta sanaladi. Bot tanimaydigan odamniki — 👎 va «⚠️ «…» xodimlar ro'yxatida
    yo'q». Pereslat chekka ham javob qilib `/delete`, lid kuni va «за какой день?» ishlaydi.
    Tepasida ism bilan yoki `Rd 04.11` bilan yozilgan achot esa avvalgidek darhol kassaga: `Adam` + achot — Adam
    akkauntiga, o'z nomingiz + achot (yoki o'z `/gaz` achotingiz) — sizning kassangizga. Ism bilan yozganda sana faqat
    `Rd 04.11` ko'rinishida (ismdan keyin `1950 10.09` desangiz — 10.09 chek kuni deb olinadi). Kassada yozuvi bor
    admin uchun ham shunday.
  - Pul amallari (to'landi, avans, ulushlar, foizlar) — faqat siz. Adminlar cheklarni tuzatadi.
  - Xodim o'z zp sini bot orqali ko'rmaydi (botda faqat 🔗 cheklar va `/gaz` achoti). Daromadingizni faqat siz
    ko'rasiz.
  - **👤 Xodim kabineti** (👥 Xodimlar → xodim): kassa, Кол-во рд, Kassa ($), bonus, jarimalar va zp — 🧮 hafta
    hisoblanmagan bo'lsa ham «≈ taxminiy» (foizlar yozilmagan bo'lsa ham), 📄 PDF. Ochilganda — **shu hafta**
    (dushanbadan bugungacha), oxirgi to'lovdan emas; boshqa davr — tepadagi tugmalardan.
  - **📤 Xodimga yuborish** (kabinetda, 🧮 Haftalik zp hisoblangandan keyin): xodimga ruscha boradi — zp, штрафы,
    бонусы va итого; «⏱ Средний ответ: 4.0 мин» (shu davrda o'rtacha necha daqiqada javob bergan); «🚨 Задержек:
    2» (yoki «Задержек нет»); «📈 К прошлой неделе: касса +12%, зп +8%» (o'tgan haftaning shu kunlari bilan).
  - **🧾 Xodim · kun** (cheklar ro'yxati, chekni bosib 🚫/✅): tepada alohida blok — kunlik xulosa, xodimga
    boradiganidek: ism · `Дата` · `Касса` · `Кол-во рд` · `Касса ($)` (sizda 🎯 bonus bo'lsa — `Бонус` va `Итого`
    ham). Chek 🚫/✅ qilinsa — darhol yangilanadi.
  - **📅 Sana xatosi.** Hisobotda bitta chek boshqa (eski) sanada bo'lsa yoki hamma cheklar eski sanada bo'lsa —
    bot yozishdan oldin so'raydi: «1 950 — 25.10 ga yozilgan, qolgan cheklar esa 29.10. Xato emasmi?».
  - Hisobot qabul qilinsa «Проёб»da hisobotga reply: «✅ Baxa · 29.10 · 3 чека · 8 550» — bu xabar endi o'chmaydi
    (🧹 tozalash unga tegmaydi; egasi, 2026-11-17).
  - **💵 Faqat zp** admini (⚙️ → 👮 Adminlar): faqat jami kassa, jami zp va har xodimning kassa / $ / zp si.
    Foizlar, PDF, o'zgartirish, sizning va Arturning ulushi — ko'rinmaydi.
- **📣 Push** — endi CRM orqali: pastdagi «📣 Push (CRM orqali, vaqtincha)» bo'limi. Eski Telegram Push (📁 Papkalar,
  papkaga akkaunt, 🔎 Lupa push, matn/media, «Проёб»dagi Push paneli) 2026-12-08 da menyudan olib tashlandi (egasi:
  «eski keraksizlarini olib tashla», «papkalar kermas», «lupa push keremas»); chatda qolgan eski xabardagi tugmalar
  ham endi yangi 📣 Push'ni ochadi. Kodi va eski natijalari saqlangan (📈 Tahlil → 📣 Push natijasi).
  Baza — 28.08.2026 dan keyin o'zi yozgan har bir lid (📊 Lid bazasi uchun): bot Telegram topiklarini bir marta to'liq
  tekshiradi (tugagach xabar keladi), 📅 baza sanasi (eski sozlama) o'zgarsa — qaytadan. CRM'ning o'z xabarlari
  («Статус: …», «Реквизиты отправлены», /rek /status buyrug'iga javob va menyusi) «lid o'zi yozdi» hisoblanmaydi.
- **📊 Hisobotlar.** Faqat buyruq bilan: shaxsiy chatda `/hisobot`, guruhda `/statistika` (🥇🥈🥉 bilan).
- **📊 Lid bazasi** (📊 Hisobotlar → 📊 Lid bazasi). Har RD: 📦 jami (baza sanasidan keyin o'zi yozganlar), 🆕 bugun va
  shu hafta yangi; 💬 bugun va 7 kunda yozganlar, 💤 qotib qolgan, 📉 soviyotgan; ⏱ javob kutyapti (🔴 zaderjka),
  🎬 stavkada, ⚡💊 chiqarilgan. RD ni bossangiz — qotib qolgan va soviyotgan lidlar havolalari bilan.
- **📈 Tahlil** (📊 Hisobotlar → 📈). Hammasi faqat vaqt va kim yozgani bo'yicha — matn o'qilmaydi:
  - 🕐 Soatlar — har soatda nechta lid yozdi va nechtasi zaderjkaga tushdi (bugun / 7 kun, RD bo'yicha).
  - 💤 Qotib qolgan — N kun (3) hech kim yozmagan lidlar; 📉 Soviyotgan — mijoz odatdagidan 3 barobar uzoq jim.
    Soviyotganlarni bot «Проёб»da o'zi eslatadi (har RD alohida, xodim belgilanadi). Faqat kecha va undan oldin
    kelgan lidlar — bugun kelgan yangi lid «soviyotgan» hisoblanmaydi.
  - 💳 Kartalar — xodim topikda `/rek /dep /cash` yozsa, «lidga karta ketdi». Har RD: necha marta, qaysi lidga.
  - ⚡ Tezlik → karta va 🏆 G'oliblar — javob tezligi kartaga qanday ta'sir qiladi, eng yaxshi xodimlar formulasi.
  - 📣 Push natijasi (eski Telegram Push'lar) — har raqam bo'yicha: 90 daqiqada nechta lid yozdi, 24 soatda
    nechtasiga karta.
  - 📈 G'ayrioddiy o'zgarish — har dushanba ertalab sizga: o'tgan hafta oldingi 3 haftadan keskin farq qilgan narsalar
    (javob tezligi, zaderjka, kech qolish, karta, kassa; RD bo'yicha — yangi lidlar, karta, zaderjka).
  - Hammasini yoqish/o'chirish, kunlar va karta buyruqlari: ⚙️ Sozlamalar → 🧩 Qo'shimcha funksiyalar.
- **🛡 Akkaunt himoyasi.** Har kuni 09:00 dan keyin Push akkauntlar @SpamBot da tekshiriladi. Cheklov bo'lsa —
  o'sha akkauntdan Push to'xtaydi va sizga xabar keladi; cheklov olinsa — o'zi qaytadi.
  Akkaunt ulanmasa — aniq sababi: «Telegram serveri javob bermayapti — hech narsa qilmang, o'zi ulanadi» /
  «seans o'chgan — 🔑 Qayta kirish» / «akkaunt bloklangan — boshqa akkaunt ulang». O'chgan va bloklangan seansga bot
  qayta-qayta urinmaydi. Asosiy akkaunt 3 daqiqa, Push akkaunt 10 daqiqa ulanmasa — sizga xabar; ulansa — xabar
  o'chadi. 🔑 Qayta kirish — Push akkauntda ham (papkaga bog'langani saqlanadi).
  «🆕 Yangi lidlar» — shu kuni ochilgan topiklar (eski lid bugun yozsa, yangi hisoblanmaydi). Bosh menyuda «Bugun»
  ostida ham: «🆕 Yangi lidlar — N» (hisobotdagi bilan bir xil hisob).
- **🌐 Til.** Har admin o'z tilini tanlaydi (bosh menyuning pastida). Savol va ogohlantirishlar ham har kimga
  o'z tilida boradi.
- **🧼 Toza chat.** Chatda doim bitta panel. «‹ Orqaga» — oldingi ekranga. Amaldan keyin (masalan 🔁 Kim ishladi →
  kun → kim) bot kabinetga qaytadi va «‹ Orqaga» endi kabinetdan oldingi ekranga boradi — kun tanlash qaytib chiqmaydi.
  Hamma menyuda bitta qoida: bir amalning ichki qadamlari (📤 Xodimga yuborish → ✅ Yuborish, tasdiqlash, kun
  tanlash) «Orqaga» tarixida bitta joy — yuborgandan keyin boshqa oynaga o'tib «‹ Orqaga» bossangiz, yuborish oynasi
  qaytib chiqmaydi, kabinetga qaytasiz.
- **⚡ Tugmalar tezligi.** Bot tugmani bosganda Telegramning «qabul qilindi» javobini kutmaydi — ekran darhol
  chiziladi; haftalik 💾 zaxira nusxa olinayotganda ham bot to'xtamaydi. Bot ichidagi hisob 2–20 ms (katta bazada
  ham) — sekinlik bo'lsa, sababi Telegram yoki server (Railway) tomonda.
  Savol bir nechta egaga borsa —
  biringiz javob bersangiz, boshqalardagi nusxa o'chadi. Har hisobotga alohida xabar kelmaydi (guruhda 👌).
- **👥 Xodimlar.** Bot xodimni @username bo'yicha taniydi (guruh a'zolaridan ham), topikda ham, «Проёб»da ham.
  Bitta odamning 2 yozuvi bo'lsa (kassadagi «Baxa» va nazoratdagi «@baxa») — bot so'raydi, «🔗 Birlashtirish» tugmasi bilan.
  ➕ qo'shish, ⚙️ → 🗑 O'chirish (yoki 🗄 Arxiv). ⚙️ Sozlamalar → 🧹 Tozalash: kassa / xodimlar /
  Push akkauntlarni o'chirib, boshidan kiritish (prays va boshlang'ich kassa qoladi).

Bot mijoz va xodim xabarlarining matnini o'qimaydi va saqlamaydi. Faqat kim yozgani va qachon yozgani
olinadi.

## O'rnatish — yangi bot sifatida (iPhone, taxminan 30 daqiqa)

Eng yaxshi vaqt — kechasi, ish vaqtidan tashqari.

**A. Eski botlardan ma'lumot olish (ular hali ishlab turadi)**
1. Kassa botining GitHub repozitoriyasida `bot.py` ni `kassa_bot_uchun/bot.py` bilan almashtiring
   (Add file → Upload files → Commit). 1–2 daqiqa kuting.
2. Kassa botga `/export` yozing → `kassa.db` fayli keladi.
3. Eski zaderjka botida: 📈 Hisobotlar → 💾 Zaxira nusxa → `.sqlite3` fayli keladi.

**B. Yangi bot va kod**
1. @BotFather → `/newbot` → nom → username → **token**ni nusxa oling.
2. Yangi botni oching va **Start** ni bosing (shunda u sizga yoza oladi).
3. iPhone «Fayllar» ilovasida ZIP ni bosing — papka ochiladi.
4. github.com → ➕ → New repository → nom (masalan `rdcontrol`) → Private → Create.
5. «uploading an existing file» → papkadagi hamma fayllarni tanlang (`kassa_bot_uchun` dan tashqari) → Commit.

**C. Eski botlarni to'xtatish** (bir akkaunt ikki joyda ishlamasligi kerak)
- Railway → eski zaderjka servisi → Deployments → oxirgi deploy → ⋮ → Remove.
- Kassa servisi uchun ham shunday. Volume'lar o'chmaydi, ma'lumot saqlanadi.

**D. Railway**
1. New Project → Deploy from GitHub repo → yangi repozitoriyani tanlang.
2. Variables:
   - `BOT_TOKEN` — yangi token
   - `ADMIN_IDS` — sizning Telegram ID (eski servis Variables'idan oling)
   - `API_ID`, `API_HASH` — eski zaderjka servisidan nusxa oling
   - `DATA_DIR` = `/data`
   - `TZ_NAME` = `Asia/Tashkent`
3. Volume: loyiha ekranida ➕ → Volume → shu servisga → Mount path `/data`.
4. Deploy tugagach bot sizga «✅ RD CONTROL ishga tushdi» deb yozadi.

**E. Yangi botda**
1. ⚙️ Sozlamalar → 📥 Ko'chirish → eski zaderjka botining zaxira faylini yuboring (forward).
2. Yana 📥 Ko'chirish → `kassa.db` ni yuboring.
3. ⚙️ → 🔑 Asosiy akkaunt → telefon, kod (va parol) bilan kiring. Zaxira faylda bu seans bo'lmaydi.
   Push akkauntlar fayl bilan birga keladi — ularga qayta kirish shart emas.
4. Yangi botni «Проёб» guruhiga qo'shing va **admin** qiling.
5. Bosh menyuda tekshiring: 🟢 Akkaunt · 🟢 Push · 🟢 «Проёб».
6. 👥 Xodimlar: bir odam ikki marta chiqsa — uni oching → ⚙️ → 🔗 Birlashtirish.
7. 💵 Kassa → 🧮 Haftalik zp: shu hafta foizlarini bir marta kiriting.
8. Xodimlarga ayting: yangi botda **Start** ni bossin (oylik so'rash uchun).

> `ADMIN_IDS` dagi odamlar «ega» hisoblanadi va hamma narsani ko'radi, sizning daromadingizni ham.
> Sheriklarni bot ichidan qo'shing: ⚙️ → 🤝 Sheriklar → ➕ Sherik qo'shish → kontakt / @username / ID — darhol
> 👑 xo'jayin (daraja so'ralmaydi; egasi, 2026-12-08: «biz o'zimizga o'zimiz xo'jayinmiz»).

## Egalikni yo'qotmaslik

- **Zaxira ega.** Railway → Variables → `ADMIN_IDS` ga ikkinchi akkauntingiz ID sini vergul bilan qo'shing:
  `111111111,222222222`. Ikkalasi ham to'liq ega.
- **Yangi ega — xodimlar ro'yxatidan (eng oson; egasi, 2026-11-12):** 👥 Xodimlar → yangi akkaunt yozuvi (yo'q bo'lsa
  ➕ Yangi xodim: `Ism @username`) → ⚙️ → 🏷 Turi → **«👑 Ega (siz) — botda to'liq»** → «✅ Ha, bu mening yangi
  akkauntim». Shu akkaunt botda to'liq ega bo'ladi (yo'qolgan akkauntingiz kabi), kassadagi «👑 siz» yozuvi unga o'tadi
  (kassa va zp tarixi o'sha yerda qoladi). Bot uni hali tanimasa — u botga /start bosishi bilan ega bo'ladi, sizga
  «🔐 @… botga kirdi — 👑 Ega» xabari keladi. Eski akkaunt yozuvdan uziladi; adminlarda bo'lsa — «🗑 Eski akkauntni
  adminlikdan olib tashlash» tugmasi chiqadi.
- **Yoki ⚙️ → 🤝 Sheriklar → ➕ Sherik qo'shish:** kontakt (📎 → Kontakt), @username yoki ID — darhol **👑 xo'jayin**.
  Bot @username ni hali tanimasa ham bo'ladi: daraja saqlanadi va u botga /start bosishi bilan beriladi (7 kun ichida; ro'yxatda «⏳ @… —
  botga /start bosishi kutilmoqda», ✖️ — bekor qilish).
- **Yo'qolgan ega akkauntini olib tashlash:** ⚙️ → 🤝 Sheriklar → eski akkaunt → 🗑. Ro'yxatda «Railway» deb turgan bo'lsa —
  u Railway → Variables → `ADMIN_IDS` dan olib tashlanadi (ma'lumot o'chmaydi).
- **🔒 Begona akkaunt (xavfsizlik).** Bot tanimaydigan akkaunt /start bossa yoki nima yozsa ham — faqat
  «Бот сейчас не работает.» (tugmasiz; ID ham, «Запросить доступ» ham yo'q). Shu chatga 🔒 qulf kodini (yoki 🔐 tiklash
  kodini) yozsangiz — o'sha akkaunt 👑 ega bo'ladi va panel ochiladi; kod xabari darhol o'chadi, boshqa egalarga
  «🔐 Yangi 👑 ega … kirdi» xabari boradi. Noto'g'ri kod: bir akkauntga kuniga 5 ta, hammaga 20 ta urinish
  (/start kabi buyruqlar sanalmaydi).
- **🔐 Tiklash kodi:** ⚙️ → 🤝 Sheriklar → 🔐 Tiklash kodi → kamida 8 belgili kod yozing va qog'ozga yozib qo'ying.
  Akkauntingiz yo'qolsa — yangi akkauntdan botga shu kodni (yoki `/ega KOD`) yozasiz va ega bo'lasiz. Kod bir marta
  ishlaydi.
- Akkaunt o'g'irlangan bo'lsa: Railway → `ADMIN_IDS` dan eski ID ni olib tashlang (ma'lumot o'chmaydi).

## 🔍 CRM'ni o'rganish (vaqtincha)

Yangi CRM (Telegram mini app) uchun avtomatik Push qilishdan oldin uning tuzilishini bilish kerak (egasi,
2026-12-08). ⚙️ Sozlamalar → «🔍 CRM'ni o'rganish» → CRM'ga ruxsat berilgan xodim akkaunti (avval ⚙️ → 📲 Push
akkauntlar orqali ulanadi) → CRM botining username'i. Bot mini app manzilini oladi va saytning **faqat hammaga ochiq
dastur fayllarini** (.html .js .css .map) bitta zip qilib egaga yuboradi.

- Saytga hech qanday ruxsat yuborilmaydi (Telegram initData, cookie, parol yo'q), API ga murojaat qilinmaydi —
  **lidlar va yozishmalar olinmaydi**.
- Bot chatidagi xabarlar matni o'qilmaydi, faqat mini app tugmasining manzili olinadi; username bazaga yozilmaydi.

**2-qadam (🦴 kirib, skelet):** bot shu akkaunt bilan CRM'ga kiradi — Telegram'dan har safar yangi kirish ruxsati
(initData) olinadi; yangi qurilma bo'lsa CRM 6 xonali PIN so'raydi — bot shu chatda so'raydi, egasi yozadi (xabar darhol
o'chadi; 3 urinish, 3 daqiqa; to'g'ri PIN shifrlab eslab qolinadi — pastda «🔐 PIN»). CRM bergan qurilma kaliti bazada saqlanadi (`crm_key:<akkaunt>`), keyingi
safar PIN so'ralmaydi. Bosh sahifa, chatlar ro'yxati va bitta chat olinadi va **hamma yozuv olib tashlanadi**: matn (…),
ism, xabar, raqam (0), ID ({id}), @username, telefon, tashqi havolalar, ichki skriptlar; asl sahifa saqlanmaydi. Zip'da —
skelet sahifalar va `summary.json` (formalar, maydon nomlari, qaysi manzilga so'rov ketadi).
📎 menyu va shablonlar: chatdagi 📎 menyu (Шаблоны, Быстрые кнопки, Отправить позже, Заметка;
`#attachmenu` ichidagi hamma GET manzil), chatlar tepasidagi «Шаблоны», manzilida shu bo'limlar so'zi yoki yonida nomi
yozilgan havolalar (yozuv bo'yicha topilganda ID'li — lid chati — olinmaydi) — 2 qavatgacha, eng ko'pi 12 sahifa —
`menyu_N` (skelet; JSON bo'lsa faqat kalitlar tuzilishi). Faqat GET: hech narsa yaratilmaydi, o'chirilmaydi, yuborilmaydi;
lidning rasm/video/hujjatlari (`/media/`, fayl kengaytmalari, html/json bo'lmagan javob) olinmaydi.
**Cheklar bo'limiga kirilmaydi** (egasi): `/money/…`, «receipt/чек/квитанция» manzillari, 📎 «Чек без квитанции» tugmasi
va shu bo'lim dastur fayllari olinmaydi.
`dastur/` — kirgandan keyin yuklanadigan CRM dastur fayllari (`/static/`, `/chats/static/`, `/push/static/` … `*.js`,
kutubxonalarsiz). Bitta chat — ro'yxatdagi ID'li lid chati (voronka/shablon bo'limlari emas); menyu ichidagi tablar va
alohida yozuvlar (masalan bitta chek) olinmaydi.

## 📣 Push (CRM orqali, vaqtincha)

CRM'ning o'z avto Push'i ishlamayapti — Push'ni bot CRM orqali qiladi (egasi, 2026-12-08: «uzim vaqtinchalik qib
turishim uchun kerak sherigim ikkalamizga»). Menyudagi 📣 Push — shu. Sherik ham botdan to'liq foydalanadi (⚙️ →
🤝 Sheriklar orqali qo'shiladi, 👑 xo'jayin) — **har kim o'z CRM akkaunti bilan** (pastda, «👥 Har sherik — o'z akkaunti»).

**🔗 CRM ulanishi — ⚙️ Sozlamalar → 🔗 CRM** (📣 Push ham, 📎 Shablonlar ham shu orqali; ulanmagan bo'lsa 📣 Push'da
«🔗 CRM ulash» tugmasi chiqadi):
- **🤖 CRM boti** — CRM ochiladigan botning username'i (`crm_bot`).
- **📲 Akkaunt** — har kimniki o'zi: CRM shu akkauntda ochiladi, Push va shablonlar shu akkaunt orqali ketadi. Tanlov —
  botga ulangan akkauntlar (⚙️ → 📲 Akkauntlar). Asosiy egasi tanlagani — umumiy (`crm_acc`; hali tanlanmagan bo'lsa —
  oldin yoqilgan birinchi akkaunt); sherik tanlagani — faqat uniki (`crm_acc:<Telegram ID>`).
- **👥 Har sherik — o'z akkaunti** (egasi, 2026-12-10: «u push qilsa — unikidan emas, manikidan ketib qoldi va undan
  hech qanday PIN so'ramadi»). Botni kim ishlatsa, CRM o'shaning akkauntida ochiladi — 📣 Push, 📎 Shablonlar,
  ⏱ Avto-dojim, 🔐 tekshirish va PIN ham. Asosiy egasi — umumiy akkaunt (u kimning Telegram'i bo'lsa, o'sha; bo'lmasa —
  sozlamadagi birinchi egasi). Sherik — o'zi 📲 da tanlagani → bo'lmasa botga ulangan o'z Telegram akkaunti (u botga
  qaysi akkauntdan yozsa) → bo'lmasa eski sozlamadagi ikkinchi akkaunt (`crm2_acc`). Hech biri topilmasa — Push **boshlanmaydi**
  («⚠️ Sizning CRM akkauntingiz tanlanmagan — ⚙️ → 🔗 CRM → 📲 Akkaunt»): boshqaning akkauntidan ketib qolmasin.
  - **📣 Push bir vaqtda** — har akkauntniki alohida ketadi (biri ikkinchisini kutmaydi); ⏹ — faqat o'zinikini
    to'xtatadi; jonli son, 🧾 natija va «Oldi» soni — har kimniki o'zi (`crm_runs.acc_id`).
  - **⚙️ Push sozlamalari — har kimniki o'zi** (egasi, 2026-12-21: «sherik o'zi 15 ta belgilasa menda ham 15 ta bo'lib
    qolyapti — aralashmasin»): 🔢 Soni, ⚡ tezlik, ⏱ bo'lib, ⏳ jim turgan, 🔁 takror, 🗓 davr, ⛓ zanjir yoqilgan/o'chiq,
    🧊 javobsiz, 🏷 statuslar va 📚 hozirgi Push. Asosiy egasi — oddiy kalitlar, sherik — `kalit:uid` (birinchi marta —
    o'sha paytdagi umumiy qiymatdan nusxa). Push hisobi (davr, tezlik, bo'lib) ham o'sha sherikniki.
  - **📚 Push ro'yxati umumiy** — № ro'yxati bitta. ➕ Yangi Push — avval o'zingizning
    CRM'ingizga, keyin sheriklarning CRM'iga ham («🔁 Ikkinchi CRM'ga ham ✅» yoki sababi). Shabloni CRM'ingizda yo'q
    Push (oldin qo'shilgan yoki sherik CRM'i keyin ulangan) — 📣 ochilganda bot o'zi ko'chiradi: sherik CRM'idagi
    nusxasidan, o'sha nom va fayl bilan («⏳ N ta Push sizning CRM'ingizga ko'chirilmoqda»; bo'lmasa — sababi, 2 daqiqadan
    keyin o'zi qayta uradi). Nomi va fayli faqat ko'chirish paytida xotirada.
  - **⏱ Avto-dojim** — bot hamma sheriklarning akkauntlarini navbat bilan kuzatadi; har kim faqat o'z qoidalarini
    ko'radi; «✅ Yuborildi» — o'sha akkaunt egasiga.
  - **📎 🔁** — kim qo'shsa, ikkinchisiga ham (pastda, «🔁 Shablon — ikkala CRM'ga»).
- **🔄 Lidlar** (📣 da; egasi, 2026-12-21: «CRM lidlarni yana bir ko'rib chiqadigan knopka — bot CRM'dagi aniq lidlar
  va nima bo'layotganini tushunib olsin») — bot hamma ro'yxatni qaytadan oladi (300 dan ortig'i — statuslar bo'yicha)
  va faqat SONLARNI ko'rsatadi: 📲 qaysi akkaunt, 📋 jami = faol («Все») + 🗄 arxivda, 🏷 har status, 🆕 bugun RD'ga
  o'tgan yangi lid (kodlari bilan), 📣 bugun Push olgan (№ bo'yicha va 📱 APK), ✅ hozir ☀️ / 🌙 Push'ga tayyor va «O'tkazildi (N): …». Hisob ☀️ / 🌙 kartasi bilan BIR XIL (bir funksiya,
  faqat faol lidlar): faol = tayyor + o'tkazildi (egasi, 2026-12-21: «Push'ga 60 ta tayyor deyapti, kechki Push'ni bossam
  21 ta; bugun 4 ta yangi lid keldi, bot 5 ta deyapti — raqamlarni solishtirib chiq»). Ism va yozishma
  ko'rsatilmaydi — faqat bugun RD'ga o'tgan lidlarning kodi.
- **🚀 Push bir bosishda** (egasi, 2026-12-22: «botga Push yubordim — ko'p 1) 2) qilib yoki bitta; bot nechta lidga
  ekanini so'raydi, jim turganlarni so'ramasin — sozlamada to'g'rilab qo'yaman; sonini yozsam — "ish boshlandi" desin.
  Bu — faqat botga Push'ni bersam; ba'zan o'zim qo'lda qilaman, sozlamalaridan»; «Push tashlaganimda kechki, kunduzgi,
  ertalabki tugma chiqarsin, keyin sonini so'rasin»). ➕ Yangi Push yoki botga shunchaki yuborilgan matn / media (hech
  narsa kutilmayotganda; buyruq, faqat raqam va forward — emas) → nimaligi (🎲 nechta xil matn, birinchilari) va
  «Qaysi Push?» — 🌅 Ertalabki / ☀️ Kunduzgi / 🌙 Kechki → «🔢 Nechta lidga yuboray?» (‹ Orqaga — yana 🌅/☀️/🌙).
  Son yozilmaguncha CRM'ga hech narsa ketmaydi. Son (1–5000) → «🚀 Ish boshlandi: 🌙 Push №N — K tagacha lidga» →
  Push CRM'ga qo'shiladi va darhol shu Push tanlangan qoida bilan K tagacha lidga ketadi (zanjirsiz; qolgan qoidalar —
  ⏳ jim turgan, 🔁 takror, 🏷 statuslar, 🗓 davr — ⚙️ dagidek; ⚙️ 🔢 Soni o'zgarmaydi). «✅ qo'shildi» xabari
  chiqmaydi (chat toza) — faqat xato yoki ♻️ takror matn bo'lsa; oxirida natija (o'zi o'chadi). «📚 Faqat qo'shish —
  keyin o'zim» — avvalgidek (🌅/☀️/🌙 bilan o'zi boshlaydi). Boshqa Push ketayotgan bo'lsa — faqat ro'yxatga qo'shiladi.
- **💤 Xayrli tun** (🌅 / ☀️ / 🌙 yonida; 🚀 da ham; egasi, 2026-12-22: «xayrli tun tilash — bugun gaplashilgan
  lidlarga va undan keyin aloqada bo'lib turgan, issiqroqlarga»; «bunda jim turgan lid demoqchi edim»; «bugun shu oxirgi
  besh soat ichida kelgan yangi lidga yubormaydi; o'rin bosish bo'lib kelgan lidlarga esa bemalol bo'laveradi»). Tartib
  — oxirgi yozishmasi eng yangisidan (bugun gaplashganlar birinchi). ⏳ jim turgan vaqti — o'zining: ⚙️ → «💤 Xayrli
  tun» (`push_night_idle`; «-» — umumiy ⏳ bilan bir xil). Yangi lid — faqat oxirgi 5 soatda RD'ga o'tgani o'tkaziladi
  (bugun ertaroq kelgani — oladi); 🔁 o'rin bosish — oddiy liddek. FD, 🔁 Takror, 🗓 Davr, 🧊 — boshqa Push'lardagidek.
  📱 AI ham: `"slot": "night"` (yoki morning / day / evening).
- **🎲 Variantlar: tasodifiy / navbat bilan** (⚙️ → 🎲; har sherikniki o'zi; egasi, 2026-12-22: «10 xil Push, 100 ta
  lidga — 1-variant 10 taga, 2-si 10 taga…; 105 desam qolgan 5 tasi random»). Navbat bilan: N ta lid / K ta variant —
  1-variant birinchi N÷K taga, 2-si keyingi N÷K taga…, ortgan N mod K tasi — tasodifiy (`var_plan`). Tasodifiy — har
  lidga (avvalgidek).
- **📚 Yangi Push — hamma sherikda hozirgi Push** (egasi, 2026-12-22: «men kiritgan Push sherigimda ham hozirgi bo'lib
  belgilansin»): ➕ / 🚀 / 📱 AI bilan qo'shilgan Push CRM'larga ko'chirilgach — har sherikning 📚 hozirgi Push'i
  (`set_current_all`). Keyin har kim o'zinikini 📚 dan almashtirsa bo'ladi.
- **🆕 Sherikka «Push qo'shildi»** (egasi, 2026-12-22: «Push qo'shsam — sherigimga xabar borsin, u bilmay qolyapti;
  nimaligi ko'rinsin, 🚀 Start va 👌 OK; Start'ni bossa — mendan qanday so'rasa, shunday so'rab Push qilsin»). Push
  qaysi yo'l bilan qo'shilmasin (➕, botga yuborilgan, 📱 AI), boshqa sheriklarga: media bo'lsa — avval faylning o'zi
  (ko'rib / eshitib), keyin «🆕 Sherigingiz yangi Push qo'shdi: №N», nomi va nimaligi (🎲 matnlar), «🚀 Start» va
  «👌 OK». 👌 — xabar (va fayl) o'chadi. 🚀 — o'chadi va 🌅/☀️/🌙 → «Nechta lidga?» → shu Push sherikning O'Z CRM
  akkauntidan (`xps`, `xpn`). Sherikning CRM'ida hali yo'q bo'lsa — ko'chiriladi va «bir-ikki daqiqadan keyin sonni yana
  yozing». 🔒 qulf paytida — xabar kutib turadi (faylsiz).
- **▶️ Start** (◆ bosh menyuda, birinchi qator — egasi, 2026-12-22: «startni bosh menyuga!»; 📣 Push'da endi yo'q;
  `panel_work.py`; egasi, 2026-12-22: «ertalab turib matnni tashlab "smenani boshla" desam — CRM'ga kirib javob
  kutayotganlarni yopib chiqsa; CRM'da javob berish vaqti uzog'i bilan 20 daqiqa»; 2026-12-25: «Start bosilganda matn
  so'rasin, matn yuborgach "shuncha lidga ketadi, rozimisiz?" degan yozuv chiqsin — adashib bosib yuboribman, 5 tasiga
  "ofisga keldim" deb ketibdi soat 2 da. Matnni yuborib bo'lgach o'chirib yuborsin, eslab qolmasin, har safar yangisini
  so'rasin va ehtiyot rejimida yuborsin»). ▶️ Start bosilsa — har safar javob so'raladi: matn (🎲 variantlar ham) yoki
  📎 CRM'dagi shablon. Javob yozilgach CRM'da smena boshlanadi (pauzada bo'lsa — davom etadi; CRM tugmalari bilan bir
  xil) va karta chiqadi: smena holati, nechta lid javob kutyapti, nima ketadi, «🐢 ehtiyot rejimi» va **«N ta lidga
  ketadi. Rozimisiz?»** — «✅ Ha, N ta lidga yuborish» / «✖️ Yo'q, yubormaslik». ✅ bosilmaguncha hech kimga hech narsa
  ketmaydi; ✖️ yoki 10 daqiqa bosilmasa (`door.PLAN_TTL`) — ketmaydi, javob unutiladi. Javob kutayotgan lid yo'q bo'lsa —
  «hech narsa ketmadi». Yuborish — 🐢 ehtiyot tezlikda (har lidga 3–5 soniya, ⚙️ dagi tezlikdan qat'i nazar; APK ishiga
  `"speed": "slow"`). Javob kutayotgan lidlar (CRM «Ждут ответа» va o'qilmagani borlar) — faqat ⚙️ Push sozlamalaridagi
  🏷 statuslarda (belgilanmagan bo'lsa — hammasi). **Хайрол / Клоун / Мариновка** statusidagi lidga ▶️ Start (va 📱 AI'ning
  «javob kutayotganlarga» ishi) hech qachon yozmaydi — 🏷 da belgilangan bo'lsa ham (egasi, 2026-12-22). Status nomi CRM'da
  qanday yozilgan bo'lsa ham (kirill/lotin, «Хайроллер») taniladi; bot faqat CRM'ning status ro'yxatini oladi — xabar
  o'qilmaydi (`START_BAN`, `ban_chats`). FD'dagi va bugun RD'ga o'tgan yangi lidga — yo'q (yangi lidga RD'ga o'tgach CRM
  o'zi 3 ta video va matn yuboradi). Ishi — 📱 APK ishi bilan bir xil (⏰ Rejalar'da, natija 👌). Yuborish paytida qayta
  tekshiriladi: orada siz javob bergan lid o'tkaziladi, lekin yaqinda yozgan / o'qilmagani bor lid — o'tkazilmaydi.
  **Javob eslab qolinmaydi:** xotirada faqat karta turguncha; ish tugagach (yoki bekor qilinsa) bazadagi ish yozuvidan ham
  matn o'chiriladi (`"forget": true` → `Door.forget`). Ilgari saqlangan `work_text:<uid>` / `work_tpl:<uid>` — bir marta
  o'chiriladi. Chatlar ochilmaydi, yozishmalar o'qilmaydi.
- **🎬 Bot orqali tayyorlash** (📎 Shablonlar'da; `panel_svc.py`; egasi, 2026-12-22: «video yasaydigan bot, ElevenLabs
  boti… qaysi botga kirib qilinishini o'zim o'rgataman; u botda tugma chiqsa — menga yuboradi "qaysi biri?" deb, men
  unga o'rgataman»). ➕ Bot qo'shish (username; bot ekanligi tekshiriladi) → botga yuboriladigan matn / ovoz / video /
  кружок / rasm (bir nechta — ketma-ket, shu tartibda) → ▶️ Botga yuborish. Sherikning o'z akkaunti (CRM'ga kiradigan)
  ularni pereslat belgisisiz yuboradi; bot bilan yozishma bo'lmasa — avval /start va bot jim bo'lguncha kutadi. Keyin
  FAQAT shu botning YANGI xabarlariga qaraydi (3 s da bir; boshqa chatlar ochilmaydi, oldingi yozishma o'qilmaydi):
  tugmali xabar — sizga «Qaysi birini bosay?» (botning matni, 🔗 havolalar, 🧠 Eslab qolish ✅, ⏭, ⏹); tanlangani
  bosiladi va 🧠 eslab qolinadi — keyingi safar shu joyda o'zi bosadi. Oddiy xabar — bitta holat xabarida (joyida
  yangilanadi); javob kerak bo'lsa — ✍️ Javob yozish (🧠 bilan — keyingi safar o'zi yoziladi). Fayl — sizga yuboriladi:
  ✅ Shablon qilish (📁 papka → nomi → CRM, 👥 ikkinchi CRM'ga ham — 📎 dagi kabi), 🚀 Push qilish (🌅/☀️/🌙 → son),
  🗑. Bot 20 daqiqa jim tursa yoki 1 soat o'tsa — ish tugaydi («🎬 @bot — tugadi: N ta fayl keldi»). Bazada: botlar
  ro'yxati (`svc_bots`) va o'rganilgani (`svc_learn:<bot>`: xabar izi — xesh, tugma nomi, javob — shifrlangan); botning
  xabarlari va fayllari saqlanmaydi (fayl — 2 soat xotirada). 🧠 Unutish, 🗑 botni olib tashlash.
- **🗄 Avto-arxiv** (`crm_tidy.py`; egasi, 2026-12-22: «lidlar ba'zilari bloklaydi yoki chatni o'chirib yuboradi —
  ularni arxivga tiqish kerak bo'ladi»). Har soatda (ishga tushgach 10 daqiqada) har sherikning CRM'idagi «Все»
  ro'yxatidan CRM o'zi «chatni o'chirgan / bloklagan» deb belgilagan (data-gone) chatlar CRM'ning o'z «В архив»
  tugmasi bilan (`POST /chats/<id>/archive-blocked`) arxivga o'tkaziladi — bir martada ko'pi bilan 20 ta, 2–4 s oraliq
  bilan. Chat ochilmaydi, o'qilmaydi, lidga hech narsa ketmaydi. CRM rad etgan chat bir kun qayta urinilmaydi (faqat
  xotirada); 401/403/423 (kirish yo'q, pauza) — o'sha safar to'xtaydi. 🔄 Lidlar'da «🗄 bugun bot arxivga o'tkazdi: N»
  (`crm_tidy_day:<akkaunt>`). ⚙️ Push sozlamalari → 🗄 Avto-arxiv — o'chirish / yoqish (hamma sheriklar uchun,
  `crm_tidy_off`). 🩺 nazorat `archive-blocked` CRM dasturida borligini ham tekshiradi.
- **Bo'sh karta — sababi bilan.** «Hozir yuboriladigan lid yo'q» bo'lsa, eng katta sababga qarab 💡 maslahat:
  №N ni hamma olgan → «➕ Yangi Push»; yaqinda Push olgan → 🔁 Takror (0 — cheklovsiz); 🗓 davr; bugungi yangi → 🔄 Lidlar.
- **🩺 CRM nazorati** (`crm_watch.py`; egasi, 2026-12-21: «CRM'da nimadir o'zgarsa, skeletni olib ko'rib menga xabar
  bersin — bot ishlamay qoladigan darajada bo'lsa»). Har 30 daqiqada (ishga tushgach 3 daqiqada) bot ishlatadigan
  narsalarni tekshiradi: kirish, chatlar ro'yxati (o'qiladimi, vaqtlari bormi), lid statuslari, «javob kutyapti», FD
  papkasi (ochilmasa — Push FD'dagi lidlarni bilmaydi), smena holati (`/api/v1/shifts/me` — ▶️ Start va 📱 APK smena
  buyruqlari), shablon papkalari, shablon menyusi (egasi, 2026-12-25: CRM xaritasi bo'yicha Push, shablon va smena
  qismlari ham kuzatilsin). CRM sahifasidagi dastur fayllari ro'yxati o'zgarsa (yoki kuniga bir marta)
  CRM'ning chats*.js fayllarini o'qib, bot ishlatadigan yo'llar (`/chats/list`, `/send`, `/catalog/send`, `tpl/feed`,
  `tpl/folders`, `templates/files`, `/api/v1/shifts/`…) joyidami — tekshiradi. Lid chatlari ochilmaydi. Muammo bo'lsa — egalariga bitta
  xabar: nima ishlamaydi, «Claude'ga yuboring» qatori (`crm-watch … fp=…`, lid ma'lumotisiz), 👌 OK. O'sha muammo
  qayta aytilmaydi; tuzalsa — «✅ CRM yana joyida». O'tkinchi xato (tarmoq, 5xx) — ikki marta ketma-ket bo'lsagina.
  PIN kerak yoki CRM ulanmagan bo'lsa — tekshirmaydi, xabar yo'q. ⚙️ → 🔗 CRM: «🩺 HH:MM — ✅ CRM joyida» va
  «🩺 CRM ishlayaptimi — tekshirish» tugmasi. Bazada faqat holat (`crm_watch`: kalitlar, fayl ro'yxati xeshi).
  Bot o'z kodini o'zi o'zgartira olmaydi: qayta urinadi, qayta kiradi, buzuq chatni o'tkazadi, tizimli xatoda
  to'xtaydi va xabar beradi — tuzatishni Claude qiladi.
- **🔐 Kirishni tekshirish** — CRM'ga kirib ko'radi: «PUSH» papkasidagi shablonlar, chatlar va lid statuslari soni.
  Yangi qurilmaga CRM PIN so'rasa — bot shu chatda so'raydi (xabar darhol o'chadi), qurilma kaliti
  `crm_key:<akkaunt>`. Ekranlar (🏷, ☀️ hisob, 📎) PIN kutmaydi: CRM'ga kirib bo'lmasa — sababi,
  «🔄 Qayta urinish» va «🔗 CRM» tugmasi.
- **🔐 PIN eslab qolinadi** (egasi, 2026-12-09: «pinni ko'p so'rayabdi — eslab qolsin»): CRM seansi yopilsa yoki
  qurilmani unutsa, qayta kirishda bot eslab qolingan PIN'ni o'zi kiritadi — egasidan so'ramaydi (ekranlar, ⏱ fon va
  📣 Push ham). Bazada ochiq yozilmaydi: bot tokenidan olingan kalit bilan shifrlanadi (`crm_pin:<akkaunt>:<bot>`;
  💾 zaxira nusxadan PIN o'qib bo'lmaydi, token o'zgarsa — qaytadan so'raladi). Eslab qolingani to'g'ri kelmasa
  (CRM'da PIN o'zgargan) — unutiladi va egasidan so'raladi (sababi bilan). 🔗 CRM'da: «🔐 PIN — ✅ eslab qolingan» va
  «🗑 PIN unutilsin».
- **🔁 Shablon — ikkala CRM'ga** (egasi, 2026-12-10: «sherik yozuvi kerak emas, undan ko'ra kim shablon qo'shsa,
  ikkalasiga ham qo'shilsin»). Sozlash yo'q: «👥 Sherik CRM» bo'limi olib tashlandi (eski xabardagi tugmasi 🔗 CRM'ni
  ochadi). Kim 📎 Shablonlar'ga qo'shsa (📥 guruhdan ko'chirilgan ham) — o'z CRM'iga va boshqa egalarning CRM'iga ham
  (har kimning o'z akkaunti — yuqorida), o'sha nomli papkaga; ✏️ nomi va 🗑 o'chirish ham ikkala tomonda (qaysi tomonda
  qo'shilgan bo'lsa ham). Natija shu ekranda: «🔁 Ikkinchi CRM'da ham ✅» yoki sababi (o'z CRM'ga baribir qo'shiladi).
  **📤 Hammasini ikkinchi CRM'ga** (📎 Shablonlar ekranida, ikkinchi egasi bo'lsa) — oldin qo'shilgan shablonlarni bir
  marta ko'chiradi: o'z papkalarimizdagi (📣 «PUSH»siz) o'zimizning shablonlar — o'sha nomli papkalarga, fayli bilan
  (fayl CRM sahifasi ko'rsatgan manzildan olinadi). Zanjir va albom ko'chmaydi (CRM ularni bir bo'lakda bermaydi —
  CRM'da qo'lda), jamoa/umumiy shablonlar — ikkalasiga o'zi ko'rinadi. Natija shu chatga: ✅ ko'chirildi, ⏭ oldin
  ko'chirilgan, ⛓ zanjir/albom, 📦 50 MB dan katta, ✖️ bo'lmadi (sababi bilan). Qayta bosilsa hech narsa ikki marta
  ko'chmaydi. Bazada faqat ikki shablon ID'si bog'lanadi (`crm_mirror`, `src_acc` — asli qaysi akkauntda); nom va fayl
  faqat ko'chirish paytida xotirada.

1. **⚙️ Push sozlamalari** — 🔢 bir martada nechta (0 — hammasiga), ⚡ tezlik, ⏱ bo'lib yuborish, ⏳ jim turgan,
   🔁 takror (o'zingiz qo'yasiz: daqiqa yoki «2 soat», 0 — cheklovsiz, ko'pi bilan 7 kun; egasi, 2026-12-21: «180
   qat'iy ekan, o'zgartirsa bo'ladigan qil». Yangilanishda avvalgi qiymat — kamida 180 — saqlandi, hech kimda o'zi
   o'zgarmadi), 🗓 davr (7 / 14 / 30 / 60 kun, hammasi yoki 📆 sana oralig'i), ⛓ zanjir (yoqilgan),
   🧊 javobsiz — nechta Push'dan keyin (3). 📅 baza sanasi yo'q (egasi: «bazani men emas, bot tekshirsin — eski CRM yo'q,
   yangisiga eskidagi hamma lid o'tmagan»): CRM'dagi har bir lid — baza, qanchalik eskisiga ketishini 🗓 davr belgilaydi.
2. **🏷 Statuslar** — CRM'dagi lid statuslari tugma bo'lib turadi (ro'yxat CRM'ning o'zidan). Push faqat belgilangan
   (✅) statusdagi lidlarga ketadi; hech biri belgilanmasa — hammasiga (egasi: «lid statuslarini tanlab chiqaman qolda
   knopka bosib»). Birinchi tugma — **🧊 Javob bermaganlar (3+ Push)** (egasi: «javob bermaganlarga ham alohida Push
   qilinadi»): oxirgi 3 ta (⚙️ da o'zgartiriladi) Push'ga javob yozmagan lidlar. Belgilanmasa — ularga Push ketmaydi
   (akkaunt spamdek ko'rinmasin); belgilansa — Push faqat ularga ketadi (boshqa video/matn bilan alohida Push).
   Ikkinchi tugma — **📭 Bugun Push olib javob bermaganlar** (egasi, 2026-12-21): bugun Push olgan va undan keyin chatda
   hech kim yozmagan lidlar; belgilansa — Push faqat ularga, 🗓 davr, 🔁 takror va 🧊 hisobga olinmaydi (FD, bugungi yangi,
   javob kutayotgan va shu Push'ni olganlar — baribir yo'q). 🧊 va 📭 — bittasi (birini belgilasangiz, ikkinchisi olinadi).
   Kartada «📭 Faqat bugun Push olib…» va o'tkazilganlar: «Push'dan keyin yozishgan», «bugun Push olmagan».
3. **➕ Yangi Push** — botga 🎤 ovozli, ⭕ кружок, 🎬 video, 🖼 rasm, fayl (20 MB gacha — Telegram bot shundan kattasini
   yuklab bermaydi) yoki matn yuboriladi yoki pereslat qilinadi. **Nomni bot o'zi beradi** — «Push №N · kun.oy»
   (egasi: «har doim pushga bot o'zi nom bersin»). Bot uni CRM'dagi **alohida «PUSH» papkasiga** shablon qilib qo'shadi
   (oddiy shablonlarga aralashmaydi; papka yo'q bo'lsa — yaratadi). CRM кружок'ni qabul qilmasa — video bo'lib qo'shiladi.
   Har Push — raqam (№); oxirgi qo'shilgani hozirgi Push bo'ladi (📚 Push'lar — tanlash, ro'yxatdan olib tashlash;
   CRM'dagi shablon o'chmaydi).
   - **🎲 Variantlar** (egasi: «10–15 lidga bitta matn, keyingisiga boshqa — Telegram qoidalari»; «har biriga tasodifiy
     ketsin»). Matnda ikki usul (ikkalasi birga ham bo'ladi):
     - `{Assalomu alaykum|Salom|Hayrli kun}! {Narxlar tushdi|Chegirma boshlandi}` — bot bo'laklardan turli matnlar yig'adi
       (3×2 = 6 xil); ichma-ich `{…{a|b}…}` ham bo'ladi; `|` siz `{…}` — oddiy matn;
     - tayyor matnlar alohida qatordagi `---` bilan ajratiladi — iPhone o'zi qiladigan `—-`, `—`, `--` ham bo'ladi
       (egasi, 2026-12-21: iPhone «---» ni «—-» qilgan, 10 ta matn bitta bo'lib 3 ta lidga ketgan);
     - yoki raqamlab: `1) Xayrli kech` / `2) Assalomu alaykum` / `3) Salom` (`1.` ham, raqam alohida qatorda, matn
       ostida ham: `1⏎matn⏎2⏎matn`). Faqat matn «1» bilan boshlansa
       va raqamlar 1, 2, 3… tartibida bo'lsa — oddiy matn ichidagi ro'yxat («Bizda: 1) … 2) …») bo'linmaydi.
     Qo'shilgach xabarda doim ko'rinadi: «🎲 N xil matn» + misollar yoki «✏️ Bitta matn — hamma lidga bir xil ketadi».
     **Tayyor matn aynan yozilgandek ketadi** — bitta harfi ham o'zgarmaydi (egasi, 2026-12-21: «tayyor 10 xil matn
     berdim — o'zgartirmasdan yuborsin»; «Salom» va «salom» — ikki xil). Faqat `{…|…}` dan yig'ilgan matnda bot ortiqcha
     bo'shliqni, tinish belgisi oldidagi bo'shliqni, gap boshidagi kichik harfni tuzatadi. Aynan bir xil takrorlar
     olinmaydi — xabarda «♻️ N tasi aynan bir xil» deyiladi; ko'pi bilan 20 xil. Hammasi o'sha bitta Push № ichida variant bo'lib CRM'ga qo'shiladi («Push №N · kun.oy ·
     1/5» …) — **har lidga tasodifiy biri** ketadi. Bitta lid bitta Push № dan faqat bitta variant oladi, ⛓ zanjir
     buzilmaydi. Bot matnni o'zi o'ylab topmaydi — faqat egasi yozgan bo'laklardan yig'adi.
4. **🌅 / ☀️ / 🌙** — tasdiqlab, yuborish (soatga qaramaydi). Tasdiqlashda: oxirgi yozishmasi bugun · kecha · shu hafta ·
   eskiroq — nechtadan, jami va taxminiy vaqt, nechtasi mos kelgani va kimlar nima uchun o'tkazilgani. Kimga:
   - faqat **faol** lidlar — CRM «Все» ro'yxati (🏷 statuslar belgilangan bo'lsa — o'sha statuslardagi faol lidlar).
     **🗄 Arxivdagilarga — yo'q** (o'chirgan / bloklagan, CRM'da arxivga tushgan; egasi, 2026-12-21: «arxivdagilarga
     Push yuborish shart emas»). Ular status ro'yxatlarida bor, «Все»da yo'q — kartada «🗄 Arxivda yana N ta» deb
     sanaladi;
   - «Ждут ответа» va o'qilmagan xabarli chatlarga — yo'q (ularga javob kerak);
   - hozir gaplashayotganlarga (⏳ jim turgan daqiqasi ichida lid yoki xodim yozgan) — yo'q; yuborish paytida ham har
     daqiqada qayta tekshiriladi (natijada «⏭ Gaplashib qolgani uchun o'tkazildi: N»);
   - 🌅 — faqat bugun gaplashmaganlar; ☀️ / 🌙 — hammasi;
   - bitta raqamli Push bitta chatga hech qachon ikki marta ketmaydi; bir chatga Push'lar orasida kamida 🔁 takror;
   - 🗓 davr — oxirgi yozishma vaqti bo'yicha;
   - **FD'dagi lidga — yo'q** (stavka ketayotgan payt; egasi: «stavka ketayotgan payti lidga nimadir ketib qolmasligi
     kerak»). CRM'ning FD papkasi har safar tekshiriladi;
   - **bugun RD'ga o'tgan yangi lidga — o'sha kuni yo'q** (egasi: «bugun yangi lid kelsa u birinchi FD'da turadi va
     bizga o'tgan payti FD tarixi menda ko'rinadi»). Lid bizga «Назначен оператор · … / Переведён в RD» paytida
     birinchi marta ko'rinadi — ungacha u bizning ro'yxatda umuman yo'q; FD'da necha kun turgan bo'lsa ham, oxirgi
     yozishmasi FD'dagi, eski bo'lsa ham (egasi, 2026-12-21: «lid FD'da eskiroq bo'lishi mumkin, ammo menga shu
     yozuvdan keyin o'tadi; ungacha u men uchun yo'q»). Shuning uchun: chat ro'yxatda bugun yakka o'zi birinchi marta
     paydo bo'lsa yoki bugun FD papkasida bo'lgan bo'lsa — «bugun RD'ga o'tgan yangi lid», ertadan oddiy lid. Eski lid
     FD'ga qaytmaydi (egasi). **🔁 O'rin bosish** (hamkasbdan vaqtincha o'tgan lid — ro'yxatda «o'rin bosish» /
     «на время» belgisi): yangi lid emas, Push boshqalarga qanday ketsa unga ham shunday — bugun kelgan bo'lsa ham
     (egasi, 2026-12-22: «bugun o'rin bosish bo'lib keldimi — unga Push qilish kerak»). Bot faqat qisqa belgini
     o'qiydi (ism va xabar emas); 🔄 Lidlar'da «🔁 O'rin bosish: N» va kodlari. Boshqa operatordan to'da bo'lib ko'chib
     kelgan chatlar (90 soniyada 8+
     chat) — yangi lid emas (egasi, 2026-12-21: «boshqa operatorning lidlari menga o'tadi … bot ularni yangi lid deb
     Push yubormayapti»). Bot akkauntni birinchi marta ko'rayotgan bo'lsa (sherik akkaunti bugun ulandi) yoki ro'yxat
     300 ga yetgan bo'lsa — bugun yozishmagan chat eski lid: bot uni endi ko'rdi xolos (egasi, 2026-12-21: «sherigimda
     lidlar yo'qdek»). Tartib: FD → bugun RD'ga o'tgan → javob kutyapti — har lid bitta sababda sanaladi. Bot buni o'zi
     kuzatadi (⏱ fon ro'yxatni muntazam ko'radi; bazada faqat chat ID va vaqt — `crm_seen`);
   - **⛓ zanjir** (yoqilgan; egasi: «doimiy zanjir — birinchisiga javob bergan lid jim bo'lib qolib ketishi mumkin»):
     har lid navbatdagi Push'ni oladi — №1 ni olgan keyingi safar №2 ni, keyin №3 ni. Javob yozgan lid ham zanjirda
     qoladi: yana jim bo'lsa — navbatdagisi ketadi. Zanjirni tugatganga — hech narsa (yangi Push qo'shsangiz — unga
     o'shasi ketadi). ⛓ o'chirilsa — hamma hozirgi (📚) Push'ni oladi;
   - 🧊 — yuqorida (🏷 Statuslar).

   Tartib — eski Push'dagidek: oxirgi yozishmasi eng yangisidan eskisiga. ⏹ — to'xtatish; 🧾 Natija — oxirgi 10 ta.

- **Matn tarjima qilinmaydi** (egasi: «man nima yuborsam nima bolishidan qattiy nazar shu tilda ketishi kerak»):
  shablonning ikkala tili (`text_ru`, `text_uz`) — aynan siz yozgan matn, shuning uchun lid tili adashib o'zgartirilgan
  bo'lsa ham o'sha matn ketadi. CRM bir yuborish yo'lini rad etsa (409/422 — masalan «Переводить мои ответы» sozlamasi
  boshqacha bo'lsa), bot boshqa yo'l bilan qayta yuboradi (ovozli — tilsiz) va keyingi chatlarga ishlagan yo'lni oladi.
- **Chatni o'chirgan / bloklagan lid** (egasi, 2026-12-21: «ba'zi lidlar chatni o'chirib yuboradi — CRM «xabar
  ketmaydi» deb belgilaydi, bot tanimayapti»): CRM ro'yxatidagi shu belgi (`data-gone`) o'qiladi — Push ketmaydi
  («chatni o'chirgan / bloklagan — N»). CRM bitta chatga yubormasa (403/404/410 — o'chirilgan, boshqa operatorda) —
  Push to'xtamaydi, qolganlariga ketadi; o'sha chat 1 kun qayta urinilmaydi («CRM kecha-bugun yubormagan»;
  `crm_seen.dead_ts`). 20 ta chat ketma-ket rad etsa — to'xtaydi.
- **Ommaviy ko'chirish — suhbat emas** (egasi, 2026-12-21: «ertalab chatlar mendan boshqa operatorga o'tdi, qaytarib
  oldim — endi 110 tasi «hozir gaplashayotgan» bo'lib qoldi»): kamida 8 ta chatning oxirgi vaqti 90 soniya ichida
  bo'lsa — bu ko'chirish (boshqa operatorga o'tdi/qaytdi, o'rin bosish), suhbat emas. Bunday chatlarga oxirgi
  **haqiqiy** yozishma vaqti olinadi (bot uni ⏱ fonda kuzatib boradi — `crm_seen.talk_at`), tasdiqlashda «🔀 N ta chat
  birdaniga ko'chgan». Botning o'z Push'i (u ham ketma-ket ketadi) bunga kirmaydi.
- **Xato bo'lsa:** CRM'ning o'z sababi ko'rsatiladi («CRM rad etdi: … (409)»). CRM'ning umumiy xatosi ketma-ket 3 ta
  bo'lsa — Push to'xtaydi («3 ta ketma-ket, to'xtatildi»). Akkauntda shu Push shabloni bo'lmasa — «➕ Yangi Push» bilan qayta qo'shing.
- **Yozishmalar o'qilmaydi:** chat ochilmaydi, «прочитано» bo'lmaydi; ro'yxatdan faqat chat ID, oxirgi xabar vaqti va
  o'qilmaganlar soni olinadi (ism, xabar, raqam — yo'q). Yuborish — xodim shablonni chatga yuborgandagidek
  (`/chats/<chat>/catalog/send`), har Push+chat o'z kaliti bilan (CRM bir xil kalitni ikki marta yubormaydi).
- **«Oxirgi yozishma»** — CRM'dagi oxirgi xabar vaqti (lid yoki xodim yozgan; lid qachon kelgani CRM ro'yxatida yo'q).
  Oxirgi xabar bizning Push bo'lsa — Push'dan oldingi vaqt olinadi.
- **«Переведён в RD» yozuvi** (lid bizga o'tganda chatda turadigan) o'qilmaydi — chat ochilmaydi. O'rniga yuqoridagi
  qoida ishlaydi: lid ro'yxatimizda aynan shu paytda paydo bo'ladi.
- **Faol va 🗄 arxiv; 300 nima.** Bot «Все» bilan birga har status ro'yxatini ham oladi. CRM'da status ro'yxatlari
  arxivdagi chatlarni ham beradi, «Все» esa — faqat faollarini (2026-12-21: «Все» 119, statuslar bilan 159 — farqi
  40 ta o'chirgan / bloklagan, arxivda). Shuning uchun «Все» 300 dan kam bo'lsa: Push faqat «Все»dagilarga, qolganlari
  🗄 arxiv deb sanaladi. CRM ro'yxatni bitta so'rovda eng ko'pi 300 ta (eng yangilari) qilib beradi: «Все» 300 ga
  yetsa, eskilari faqat status ro'yxatlarida ko'rinadi — bot ularni birlashtiradi (bu holda arxivni ajratib bo'lmaydi,
  karta ogohlantiradi). Yuborish paytidagi «gaplashib qoldimi» tekshiruvi ham shu ro'yxat bilan.
- **Tezlik** (egasi, 2026-12-21: «bot knopkalari sekin javob beryapti»): ro'yxatlar CRM'dan bir vaqtda olinadi (6 tadan;
  «Все», statuslar, FD va «Ждут ответа» birga). CRM 0,4 soniyada javob bermasa, panel darhol «⏳ CRM'dan lidlar
  olinmoqda…» bo'ladi (tugmalar yashiriladi — ikki marta bosilmaydi). Seans tugasa, parallel so'rovlardan faqat bittasi
  qayta kiradi; yangi seans to'liq tayyor bo'lgach almashtiriladi. 2 soniyadan uzoq CRM so'rovi logga yoziladi
  («CRM sekin: GET /chats/list?folder=all — 3.1 s»; faqat yo'l, papka va status — lid ma'lumoti yo'q). Tasdiqlashda — «📋 CRM'dan olindi: N ta lid». Status
  ro'yxati ham 300 ga yetsa — ogohlantiradi (eng eskilari ko'rinmadi). Kartada «📋 Faol lidlar (CRM «Все»): N» va
  «🗄 Arxivda yana M ta — ularga Push ketmaydi». 🔢 Soni chegarasi kesgan bo'lsa — «Mos keladi:
  N ta, bir martada — M ta».

## 📎 Shablonlar (alohida bo'lim)

Bosh menyudagi **📎 Shablonlar** — CRM'dagi oddiy shablonlar: chatda 📎 → «Шаблоны» orqali yuboriladi (egasi,
2026-12-09: «shablon qo'shish tushunarsiz va g'alati — to'g'rila»). Push shablonlari bu yerda yo'q — ular 📣 Push'da
(CRM'dagi «PUSH» papkasi bu ro'yxatda ko'rinmaydi). Shablon CRM'da «Мои» bo'limiga qo'shiladi — 📲 CRM akkaunti ko'radi.

1. **Papkalar** — «📁 Шаблоны» (asosiy, papkasiz) va CRM'dagi papkalar; **➕ Yangi papka** — nomini yozasiz (40
   belgigacha, «PUSH» va «DOJIM» — mumkin emas), bot uni CRM'da darhol ochadi (bor bo'lsa — ikkinchisi ochilmaydi).
   «📥 Guruhdan» — guruhdagi shablonlarni ko'chirish (pastda).
   **CRM'dagi hamma shablon** (egasi, 2026-12-09: «faqat bot orqali kiritilgani ko'rsatyapti, hammasini emas»): 📁
   papkalardan keyin — jamoa va umumiy bo'limlar, soni bilan: **👥 FD+RD · 12**, **👥 FD**, **👥 RD**, jamoaning
   papkalari (📁), **🌐 Umumiy** («Общие»). Ular CRM'da chatdan «📎 → Шаблоны» ochilgandagi katalogdan olinadi (bot
   ro'yxatdagi birinchi chatdan ochadi — chatning o'zi o'qilmaydi). Bu bo'limlarda shablonni bosib 👁 ko'rasiz (CRM
   o'zgartirishga ruxsat bersa — ✏️ 🗑 ham); yangi shablon bu yerga qo'shilmaydi — 📁 o'z papkalaringizga. Katalog
   olinmasa — 📁 papkalar baribir ishlaydi, sababi bir qatorda. CRM'da birorta chat bo'lmasa — faqat 📁 papkalar.
2. **📁 Papka** — ichidagi shablonlar tugma bo'lib (🎤 / ⭕ / 🎬 / 🖼 / 📄 / ✏️ / ⛓ belgisi va nomi; 20 tadan ko'p
   bo'lsa — «◀ 1/3 ▶» sahifalar). Shu ekranda yangi shablon kutiladi:
   - 🎤 ovozli, ⭕ кружок, 🎬 video, 🖼 rasm, 📄 fayl (20 MB gacha) yoki ✏️ matn yuborasiz yoki pereslat qilasiz
     (media ostidagi yozuv ham shablonga qo'shiladi; matn bo'lsa — o'zi ko'rinadi);
   - bot «✅ Qabul qilindi» deydi va **nomini** so'raydi (80 belgigacha); «✖️ Bekor qilish» — papkaga qaytish;
   - nom yozilgach panelda «⏳ … CRM'ga qo'shilmoqda…», keyin **natija shu ekranning o'zida**: «✅ «nom» qo'shildi» va
     yangilangan ro'yxat, yangisi «🆕» bilan (alohida xabar kelmaydi). Bot darhol keyingisini kutadi. Qo'shilmasa —
     CRM'ning o'z sababi.
   - CRM кружок'ni qabul qilmasa — oddiy video bo'lib qo'shiladi (ekranda aytiladi). Matn tarjima qilinmaydi.
3. **Shablonni bossangiz** — uning kartasi: nomi, turi, izohi, yozuvi yoki matni (egasi, 2026-12-09: «🗑 O'chirish,
   ✏️ nomi, 👁 Ko'rish»):
   - **👁 Ko'rish** — bot shablonni shu chatga yuboradi (ovozli — ovozli, video — video, matn — matn, CRM'dan olib),
     panel uning ostiga tushadi. Telegram turini olmasa — fayl bo'lib; 50 MB dan katta bo'lsa — sababi kartada.
     ⛓ zanjirni CRM'ning o'zida ko'rasiz.
   - **✏️ Nomini o'zgartirish** — yangi nomni yozasiz (80 belgigacha). CRM'ning o'z «Изменить»i: izoh, matn va
     bosqich o'zgarmaydi. CRM'da boshqa joyda o'zgargan bo'lsa — sababi chiqadi, qayta yozsangiz o'tadi.
   - **🗑 O'chirish** — avval so'raydi («🗑 Ha, o'chirilsin» / «✖️ Yo'q»), keyin CRM'ning o'z «Удалить»i. Natija
     papka ekranida: «🗑 «nom» o'chirildi».
   - Jamoaning (o'zimizniki bo'lmagan) shablonini faqat ko'rish mumkin — kartada «🔒».
4. **🔁 Ikkinchi egasi bo'lsa** — qo'shish, ✏️ nomi va 🗑 o'chirish uning CRM'ida ham; oldingilari — 📎 → 📤 Hammasini
   ikkinchi CRM'ga.

## 📥 Guruhdan ko'chirish (📎 Shablonlar → 📥 Guruhdan)

Egasi (2026-12-09): «menda bo'limlar ajratilgan guruh bor, u yerda shablonlar bor — unga botni qo'shib, u yerdagi
shablonlarni CRM'ga ko'chirish kerak va har biriga nom berish kerak».

1. Botni shablonlar guruhiga qo'shasiz (oddiy a'zo yetadi) — bot guruhni eslab qoladi va egaga xabar yuboradi:
   birinchi tugma «📥 Shablonlarni CRM'ga ko'chirish» (keyin «Проёб» savoli — avvalgidek). Guruh 📎 → 📥 ro'yxatida ham
   turadi; botni guruhdan chiqarishsa — ro'yxatdan yo'qoladi.
2. Guruhni bosasiz — bot guruhni **botga ulangan akkauntlardan biri orqali** o'qiydi (Telegram bot'ga eski xabarlarni
   bermaydi; o'sha akkaunt guruhda bo'lishi kerak, bo'lmasa — shuni aytadi). Oxirgi 3000 ta xabar.
3. Ekranda — bo'limlar (topic) va har birida nechta xabar: har bo'lim CRM'da **o'sha nomli papka** bo'ladi, har xabar —
   shablon (🎤 ovozli, ⭕ кружок, 🎬 video, 🖼 rasm, 📄 fayl, ✏️ matn; xizmat xabarlari va stikerlar — yo'q). Bo'limni
   bosib ✅/⚪ — ko'chiriladi/yo'q. «PUSH»/«DOJIM» nomli bo'lim — «push ·» papkasiga (📣 Push'ga aralashmaydi).
4. Nom:
   - **✍️ Birma-bir: ko'rib, nom berib** (birinchi tugma; egasi, 2026-12-09: «qo'shmoqchi bo'lganini menga tashlashi
     kerak — ko'rib, eshitib keyin nom beraman») — bot har shablonning **o'zini** shu chatga yuboradi (🎤 ovoz — ovoz,
     ⭕ кружок, 🎬 video, 🖼 rasm, 📄 fayl, ✏️ matn) va ostida «✍️ NOM 3/40 · 👆 CRM'ga shu ketadi — nomini yozing»:
     nom yozasiz yoki «✅ «taklif»» ni bosasiz, «⏭ O'tkazish», «⏹ To'xtatish». Avval guruhdan nusxa; bot nusxa ololmasa
     (guruhda nusxa olish yopiq va h.k.) — akkaunt faylni yuklab oladi va bot faylning o'zini yuboradi (o'sha fayl
     CRM'ga ham ketadi — ikkinchi marta yuklanmaydi; mp3 — audio bo'lib). 30 daqiqa javob bo'lmasa — to'xtaydi.
   - **⚡ Hammasini birdan (avtomatik nom)** — xabar ostidagi yozuvning birinchi qatori (matn bo'lsa — boshi), yozuv
     bo'lmasa «Bo'lim 3». Panelda «⏳ Ko'chirilmoqda: 12/40», ⏹ — to'xtatish.
   Keyin nomni 📎 Shablonlar'da ✏️ bilan o'zgartirsa bo'ladi.
5. Natija: ✅ nechta ko'chdi, ⏭ o'tkazildi, ✖️ bo'lmadi (sababi bilan: 50 MB dan katta fayl — nom ham so'ralmaydi;
   CRM ketma-ket 3 marta rad etsa — to'xtaydi). 👥 Sherik CRM ulangan bo'lsa — u yerga ham. Qayta bosilsa — **faqat
   yangilari** ko'chadi (ko'chirilgani eslab qolinadi: bazada faqat «guruh:xabar ID → shablon ID», `tpl_import`).
   Kuzatish: guruhdagi xabar matni faqat xotirada (nom taklifi va shablon uchun), bazaga yozilmaydi.
   **To'xtagan joyidan** (egasi, 2026-12-09: «to'xtatib, keyin qaytsam — boshidan pereslat qilyapti»): ⏭ o'tkazilgani
   ham eslab qolinadi (bazada faqat ID) — qayta boshlansa ko'chirilgan ham, o'tkazilgan ham chiqmaydi; guruh ekranida
   «qolgani — N (⏭ o'tkazilgan: K)» va «↩️ O'tkazilganlar yana chiqsin». ✍️ paytida boshqa bo'limga (📣 Push) chiqib
   ketsangiz — guruh ekranida «▶️ Davom ettirish»: o'sha xabar qaytadan ko'rsatiladi.
   **Ovoz/video bo'limidagi matnlar olinmaydi** (egasi: «golos guruhida textlar bor — golosdan golos olishi kerak, text
   emas»): bo'lim nomida «golos», «ovoz», «голос», «video», «кружок»… bo'lsa yoki unda media ko'pchilik bo'lsa — matnlar
   izoh deb o'tkazib yuboriladi (ekranda aytiladi). Faqat matnli bo'limdan matnlar olinadi.
   **Chat toza** (egasi, 2026-12-09: «nom beryapman, keyin u chatda turibdi — toza tursin»): ✍️ da ko'rsatilgan xabar
   nom berilgach (yoki ✅ / ⏭ / ⏹ dan keyin) chatdan o'chadi. CRM PIN so'rovi ham PIN yozilgach (yoki 3 daqiqa o'tib)
   o'chadi; siz yozgan PIN darhol o'chadi.

## 🧹 Chat toza va bot qotmaydi (egasi, 2026-12-21)

«Bot sekin ishlayapti va qotishlar bor. Shaxsiy chat to'lib ketyapti xabarga — toza tursin deganman.»

- **Bot yuborgan xabarlar o'zi o'chadi** — natija 📣 va bosh menyuda baribir ko'rinib turadi:
  ➕ Yangi Push — bitta qisqa xabar (✅ qo'shildi, 🎲 variantlar, 🔁 ikkinchi CRM) — 20 soniyada (xato yoki 🎲 misollar
  bo'lsa — 1 daqiqada); Push tugadi / to'xtadi — 1 daqiqada; 🔐 Kirishni tekshirish natijasi — 1 daqiqada; 📤 ko'chirish
  natijasi — 2 daqiqada; 👁 Ko'rish'da yuborilgan shablon — 2 daqiqada. ⏱ «✅ Yuborildi» — avvalgidek «👌 OK» bilan
  (yoki 🔕 bilan umuman kelmaydi); 💾 haftalik zaxira fayli o'chmaydi.
- **Jonli yangilanish (bosh menyu, 📣) CRM'ni kutmaydi**: ilgari 📣 har daqiqada Push nomlarini CRM'dan olishda 15
  soniyagacha kutar va shu paytda panel qulfda turardi — tugma bosilsa qotib qolardi. Endi jonli chizish qulfsiz va
  CRM'siz (`ui.LIVE`): nomlar fonda olinadi, keyingi yangilanishda chiqadi. Tugma bosilganda ekran nomni ko'pi bilan
  1,5 soniya kutadi (⏱ Avto-dojim — 3 soniya), qolgani fonda.
- 3 soniyadan sekin chizilgan ekran logga yoziladi (faqat ekran nomi) — qayerda qotayotgani ko'rinadi.

## ⏱ Avto-dojim (bosh menyuda)

Egasi (2026-12-09): «man CRM'da qaysidir lidga o'zimning matnimni yuborganimdan keyin bot unga 10–20 yoki men belgilagan
vaqt ichida men aytgan shablonni yuborishi kerak. Shablon lidga ketgach, u javob bermasa — men xohlagan matnni
yuborsin». «Man botga shu matnni yozaman, u eslab qoladi va shu matnni yozganimda bilib olishi kerak — faqat shu matnni
ko'rishi kerak bo'ladi».

**Qoida yaratish** (➕ Yangi qoida — qadamma-qadam):
1. **💬 Matningiz** — CRM'da lidga yozadigan matn, aynan shunday (kamida 8 harf).
2. **⏱ Qachon shablon** — «10–20 daq» (har lidga tasodifiy), «5–10», «20–40» tugmasi yoki o'zingiz yozasiz (`15`, `10-30`).
3. **📎 Shablon** — CRM'dagi hamma shablondan (egasi, 2026-12-09: «faqat bot orqali kiritilgani ko'rsatyapti»):
   bo'limlar soni bilan — 👥 FD+RD / FD / RD, 📁 papkalar, 🌐 Umumiy, 👤 Meniki; 📌 mahkamlanganlari birinchi, 20 tadan
   ko'p bo'lsa — «◀ 1/3 ▶». Push va Avto-dojim'ning o'z papkalari yo'q. **⛓ Zanjir ham tanlanadi** (egasi, 2026-12-09:
   «zanjir shablon ko'rinmayapti, ular kerak»): CRM katalogi zanjirning qismlari orasidagi pauzalarni beradi — bot
   oxirgi qismi qachon ketishini biladi (kartada: «oxirgi qismi ~3 daq keyin»). 2-matn vaqti zanjir tugagandan keyin
   hisoblanadi; zanjirning keyingi qismlari (bizniki) «javob» yoki «matningiz» deb olinmaydi; zanjir qismlarining
   matnida sizning matningiz bo'lsa — qabul qilinmaydi.
4. **💬 Javob bo'lmasa — matn** (ixtiyoriy, «⏭ Kerak emas»): lidga **oddiy xabar** bo'lib ketadi — xodim chatda yozib
   yuborgandek (`/chats/<c>/send`), tarjimasiz, aynan siz yozgandek (tarjimali chatda o'zbekchasi ham shu matn;
   tarjimasiz chatda — CRM 409 desa — o'zi). **CRM'da shablon yaratilmaydi** (egasi, 2026-12-09: «avto dojim deb shablon
   qo'shilib qolibdi, shablon qilmasdan qilsa bo'lmaydimi»). Matn bot bazasida **shifrlangan** (`dojim_rules.text2`,
   «t1:», bot tokenidan olingan kalit, HMAC-SHA256) — bazada, zaxira nusxada va GitHub'da ochiq ko'rinmaydi; bot
   tokeni o'zgarsa ochilmaydi — 2-matnni qayta yozasiz (⏱ ekranida sababi). Oldingi versiya qo'ygan «DOJIM» papkasi:
   bot bir marta matnlarni olib (shifrlab), DOJIM shablonlari va papkasini CRM'dan o'zi o'chiradi (ulgurmasa — 10
   daqiqada bir qayta; `dojim_t2_moved`).
5. **⏱ Qachon matn** — shablondan necha daqiqa keyin (30 / 60 / 120 yoki yozasiz).
Karta: har qismini o'zgartirish, ⏸ to'xtatish / ▶️ yoqish, ✖️ 2-qadamsiz, 🗑 o'chirish. Bot yuboradigan shablon yoki matn ichida sizning matningiz bo'lsa — qabul qilinmaydi (bot uni sizniki deb
o'ylab, qayta-qayta yuborib qo'ymasin). Bir nechta qoida bo'lishi mumkin. ⏱ ekranida: 🟢 ishlayapti (oxirgi tekshiruv),
⏳ nechta lid kutilmoqda, bugun nechta shablon / matn ketdi, nechtasi javob berdi, ✖️ yuborilmaganlar sababi bilan.

**◆ Bosh menyuda** — qisqa karta (egasi, 2026-12-09: «bosh menyuda ko'p xabar bo'lishi shart emas — shuncha ko'rdimi,
undan keyin lid kodi, belgilangan shablon nomi va nechida yuborilishi tursa bo'ldi»), jonli (5 soniyada bir):
```
⏱ Avto-dojim — bugun ko'rdi: 3
• 4821 — 🎤 «Video-instruksiya» — 14:45
• 4790 — ✏️ «Вы посмотрели видео?…» — 15:30
```
Kutayotgan lid yo'q bo'lsa — faqat birinchi qator; 5 tadan ko'p bo'lsa — «… yana N ta». Muammo bo'lsagina ⚠️ qatori
(CRM xatosi / «14:20 dan beri tekshirmadi» / «CRM ulanmagan»). Qoida yo'q — karta yo'q. Lid kodi — CRM ro'yxatidagi
«код» (`data-code`), faqat xotirada (bot qayta ishga tushsa — birinchi tekshiruvgacha «…»). Shablon nomi — CRM'dan,
xotirada 1 daqiqa (2-matn — botning o'zida, shifrlangan); menyu ochiq turganda bot ularni fonda yangilab turadi (menyu kutib qolmaydi).

**✅ Yuborildi** (egasi, 2026-12-09: «yuborilgan — yuborildi deb xabar kelsin lid kodi bilan; OK ni bosganimda xabar
o'chib ketsin»): shablon yoki 2-matn ketgach 🤝 Sheriklar'dagi har 👑 xo'jayinga «✅ Yuborildi · lid 4821» va nima
ketgani; «👌 OK» bosilsa xabar o'chadi (boshqalardagi nusxasi ham). Har kim o'zi tanlaydi (egasi, 2026-12-09): ⏱ Avto-dojim
→ «🔔 Yuborildi xabari: yoqilgan / 🔕 o'chiq» (`dojim_note_off:<id>`; yo'q — keladi). Bazada faqat xabar kaliti
(`sent`), lid kodi va nom yo'q.

**🌐 CRM tarjimasi** (egasi, 2026-12-09: «o'zbekcha yozgandim, tepasida ruscha bo'lib qoldi, tagida soya bo'lib
o'zbekchasi»): CRM o'zbekcha matnni ruschaga o'giradi — chatlar ro'yxatida ruschasi ko'rinadi va bot o'zbekchasini
tanimaydi (shuning uchun ketmagan). Qoida kartasida **🌐 Ruscha** — CRM'dagi xabaringiz ustidagi ruscha matnni
yuborasiz, bot ikkalasini ham taniydi (`dojim_rules.trig_ru`; bot yuboradigan shablon / 2-matnda u ham bo'lmasligi
kerak). ✖️ Ruschasiz — olib tashlanadi.

**Qanday ishlaydi:**
- Bot har 20 soniyada (qoida bo'lmasa — 10 daqiqada) CRM chatlar ro'yxatini oladi: chat ID, oxirgi xabar vaqti, kimniki
  (✓ — bizniki) va o'sha xabarning ro'yxatdagi qisqa ko'rinishi. **Chat ochilmaydi, «прочитано» bo'lmaydi.** Qisqa
  ko'rinish faqat sizning matnlaringiz bilan solishtiriladi va darhol tashlab yuboriladi — bazaga, logga yozilmaydi
  (ism, raqam, teglar umuman olinmaydi). Bazada faqat chat ID va vaqtlar (`dojim_chats`).
- Taniladi: oxirgi xabar bizniki (✓), oxirgi 30 daqiqada yozilgan va sizning matningiz (katta-kichik harf, emoji, tinish
  belgisi farqi yo'q; ro'yxatda «…» bilan kesilgan bo'lsa — boshi bo'yicha; matningiz uzunroq xabar ichida bo'lsa ham).
  Qisqa «Здравствуйте!» uzun «Здравствуйте! Сейчас …» matnini ishga tushirmaydi.
- 1-qadam (shablon) — vaqti kelganda; lid javob yozgan bo'lsa ham ketadi (egasi: «hozirgidek qolsin»). Faqat
  matningizdan keyin siz (yoki xodim) yana yozgan bo'lsangiz — ketmaydi: suhbatni o'zingiz davom ettiryapsiz (egasi,
  2026-12-09). Shu matnni o'sha lidga yana yozsangiz — eski davra to'xtaydi, yangisi boshlanadi. 2-qadam (matn) — faqat shablondan keyin hech kim yozmagan bo'lsa (lid
  ham, xodim ham; lid yozib, xodim o'qigan bo'lsa ham — ketmaydi).
- **FD'dagi lidga hech narsa ketmaydi** — matn FD'dagi chatda yozilsa ham. Lid doim FD'dan RD'ga o'tadi, RD'dan
  FD'ga hech qachon qaytmaydi (egasi, 2026-12-21).
- Botning o'zi yuborgani (📣 Push, dojim) — 1,5 daqiqa ichida ko'ringan xabar — sizning matningiz deb olinmaydi.
- Bot yoki CRM ishlamay qolib, qadam vaqtidan 6 soat o'tib ketgan bo'lsa — yuborilmaydi.
- Har qadam o'z kaliti bilan (CRM bir xil kalitni ikki marta yubormaydi). Matningizni o'sha lidga yana yozsangiz —
  yangi davra.
- CRM PIN so'rasa — eslab qolingani kiritiladi; bo'lmasa egasidan so'ralmaydi, ⏱ ekranida sababi ko'rinadi
  (⚙️ → 🔗 CRM → 🔐 Kirishni tekshirish).
- **Cheklov:** bot ro'yxatni 20 soniyada bir ko'radi (egasi, 2026-12-09: «ketmadi — xabarimdan keyin lid yozgandi»;
  oldin daqiqada bir edi) — matningizdan keyin 20 soniya ichida lid javob yozsa yoki siz yana biror narsa yozsangiz, oxirgi xabar boshqasi bo'lib qoladi va matningiz tanilmay qolishi mumkin. CRM ro'yxati
  300 ta eng yangi chatni beradi.
- Shu fon 📣 Push uchun yangi lidlarni ham kuzatadi (bugun kelgan lidga Push yo'q).

## 🔒 Shablon nomlari serverda saqlanmaydi

Egasi (2026-12-09): «serverga va senga shablonlar ko'rinmasin — bu shaxsiy mulk, bilimlar hisoblanadi»; «bot shablon
so'raganimda qisqa soniyaga ko'rsin va esidan chiqarsin, bazada ham qolib ketmasin, ammo CRM'da yo'qolib qolmasin».
- Shablonlar (fayli, matni, nomi) CRM'da turadi. Bot bazasida faqat raqami (ID), turi va vaqtlar: 📣 Push nomi
  (`crm_pushes.title`), ⏱ Avto-dojim shablon nomi (`dojim_rules.tpl_title`), 📥 guruh bo'limi nomi
  (`tpl_import.folder`) — bo'sh. ⏱ 2-matn — shablon emas, bot bazasida shifrlangan (`text2`, «t1:»; ochiq yozilgan eski
  qiymat bo'lsa — o'chadi).
- Ekran ochilganda nom CRM'dan olinadi va **bir daqiqa** xotirada turadi, keyin unutiladi (`Brief`); ochiq ro'yxat
  (tugmalar uchun) — 10 daqiqa. CRM javob bermasa (15 soniya) — nom o'rnida «📄 shablon» / «matn», № va turi; Push va
  Avto-dojim baribir ishlaydi (ular ID bilan yuboradi). 👁 Ko'rish va ✍️ guruhdan ko'chirish — fayl faqat sizga
  yuboriladi, saqlanmaydi.
- Yangilanganda eski versiya yozgan nomlar bir marta o'chiriladi — fayldan ham (`secure_delete` + `VACUUM`).
- Bazada qoladigani: ⏱ Avto-dojim uchun **o'z matningiz** (bot lidga ketgan xabarni shu bilan solishtiradi) va 👥 xodim
  CRM'idagi papka nomi (nusxani topish uchun).
- Logga nom yozilmaydi (faqat xato turi). Kodda va testlarda haqiqiy nom yo'q — testlardagi nomlar o'ylab topilgan.
- Eski 💾 zaxira nusxalarda (Telegram'ga yuborilgan fayllar) eski nomlar bo'lishi mumkin.
- CRM ekranlarida akkaunt nomi botning o'zi qo'ygan «Push N» va @username siz ko'rinadi (egasi, 2026-12-09).

## 📱 APK — AI yordamchi (⚙️ → 📱 APK · AI)

Egasi (2026-12-21): «ha bo'lsin bitta ruxsat va ish bajarilsin»; «chalkash va tushunarsiz bo'lib qolmasin — ideal va
xatosiz ishlasin». AI yordamchi telefondagi APK'da: egasining so'zini tushunadi, karta ko'rsatadi, egasi **bitta ✅**
bosadi. CRM orqali ketadigan hamma ish (📣 Push, lidlarga oddiy matn, belgilangan vaqtda) — shu bot orqali, Push'ning
hamma qoidalari bilan. Shunda lidga ikki marta xabar ketmaydi. Kod — `door.py` (eshik va ⏰ ishlar), `panel_door.py`
(ekranlar); APK bilan kelishuv — Duet'ga berilgan reja-fayl.
- **Ulash:** ⚙️ → 📱 APK · AI → «🔑 Ulash kodi» — 8 belgili kod, 10 daqiqa, bir marta. APK'da: AI yordamchi → ⚙️ →
  «Botga ulash». Telefon kalit oladi; bazada faqat kalitning xeshi (`door_devices`). Ulanganda egasiga xabar keladi
  («🗑 Uzish» / «👌 OK»). Telefon — kodni olgan sherikniki: CRM akkaunti va ⚙️ Push sozlamalari o'shaniki.
  🗑 bilan uziladi; sherik 🤝 dan olib tashlansa — telefoni ham ishlamaydi.
- **Karta (`/plan`)** — hech narsa yuborilmaydi: kimga (lid kodlari), nechta, nima o'tkazildi (FD, bugungi yangi,
  yaqinda gaplashgan, javob kutyapti, chatni o'chirgan, oldin olgan, davrdan tashqari, CRM'da topilmagan kod).
- **Bitta ✅ (`/confirm`)** — ish bazaga yoziladi (`door_jobs`) va vaqti kelganda o'zi bajariladi, qayta so'ralmaydi.
  Ro'yxat yuborish paytida qayta tuziladi (shu orada javob yozgan lidga ketmaydi). Shu akkauntda boshqa
  Push ketayotgan bo'lsa — tugashini kutadi (1 soatgacha). Bot qayta ishga tushsa — ish qaytadan, yuborilganlarga qayta
  ketmaydi. Natija — qisqa xabar, «👌 OK» bossangiz o'chadi.
- **Kimga:** ro'yxat (hamma lidlar, 🏷 CRM statuslari, 🧊 javob bermaganlar) + davr (bugun, kecha, 7 kun, eskilar,
  hammasi — **yuborish kuniga nisbatan**) yoki aniq lid kodlari. Aniq lidlarga qat'iy qoidalar qoladi (FD, bugungi yangi
  lid, chatni o'chirgan, shu Push'ni olgan); «javob kutyapti» va «gaplashyapti» — egasi aynan shu lidni aytgan. Soni —
  sherikning 🔢 Soni, ko'pi bilan 300.
- **Matn** — aynan egasi yozgani (AI yozmaydi), tarjimasiz; `{a|b}` va `---` — 🎲 har lidga tasodifiy variant. Bazada
  matn va lid kodlari shifrlangan («t1:»). Oddiy matn 🧾 Push natijalariga yozilmaydi, lekin «oldi» deb belgilanadi
  (🔁 oraliq va ⏱ Avto-dojim uni egasining matni deb o'ylamasin).
- **⏰ Rejalar** (📣 Push'da — ish bo'lsa; ⚙️ → 📱 da doim): kutayotgan, ketayotgan va oxirgi ishlar; «✖️ bekor» —
  boshlanmagani bekor, ketayotgani shu liddan keyin to'xtaydi.
- **Xavfsizlik:** telefon daqiqada 60 tadan ko'p so'rasa — 429; noto'g'ri kod ko'p bo'lsa — ulash 10 daqiqa to'xtaydi;
  so'rov 64 KB gacha; kirish logi yozilmaydi. Lid yozishmalari o'qilmaydi va AI'ga hech narsa bormaydi — bot faqat chat
  ID, vaqt, status va lid kodini ko'radi. Push nomlari bazaga yozilmaydi (katalog uchun CRM'dan olinadi).
- Guruhda `/ai` va `🤖` bilan boshlangan xabarlarga bot javob bermaydi (javob — APK'dan, egasining akkauntidan).
- **Manzil:** eshik Railway bergan `PORT` da ishlaydi; telefon unga ulanishi uchun Railway'da bot servisiga ochiq domen
  kerak (Settings → Networking → Generate Domain). Manzil ⚙️ → 📱 ekranida ko'rinadi; APK'ga u `BOT_DOOR_URL` sirri
  bo'lib qo'yiladi.

API (`/api/v1`, JSON; `Authorization: Bearer <kalit>`, `X-Device: <telefon>`): `POST /pair`, `GET /me`, `GET /catalog`,
`POST /plan`, `POST /confirm`, `GET /jobs`, `DELETE /jobs/{id}`, `GET /stats?day=YYYY-MM-DD`. Xato —
`{"error": {"code", "message"}}` (o'zbekcha): `unauthorized`, `rate`, `no_crm`, `bad_push`, `bad_list`, `bad_time`,
`bad_request`, `too_many`, `expired_plan`, `not_found`, `server`, `bad_template`, `shift_paused`, `need_confirm`.

**AI uchun to'liq imkoniyat** (egasi, 2026-12-22: «AI'ga ish buyursam "botda yo'q ekan" demasin; lekin mening ekranimda
katta menyu bo'lib tugmalar terilib turmasin»; «matnni men yozaman, AI yuboradi; CRM'dagi chatlarni hech qachon
o'qimaydi»). Hammasi faqat shu eshikda — botning ekranlariga tugma qo'shilmagan. `GET /caps` — AI uchun to'liq ro'yxat
(qoidalar, hamma buyruq va qiymatlari).
- O'qish: `GET /state` (CRM smenasi, ketayotgan Push va uning holati, hozirgi Push, shu sherikning Push sozlamalari,
  🩺 oxirgi tekshiruv, ⏱ Avto-dojim qoidalari, kutayotgan rejalar), `GET /leads` (🔄 Lidlar bilan bir xil hisob — faqat
  sonlar va kodlar), `GET /templates` (CRM'dagi hamma shablon: `template_id`, nomi CRM'dan — bazaga yozilmaydi).
- Darhol: `POST /stop` — ketayotgan Push shu lidda to'xtaydi; `POST /check` — 🩺 CRM'ni hozir tekshirish.
- **`POST /do`** — lidga hech narsa yubormaydigan ish (smena, sozlamalar, ➕/📚/🗄 Push): kartasiz, darhol
  (egasi, 2026-12-22: «AI'ga shunchaki yozib aytaman, u qiladi»; «boshqa ishlar kartasiz bo'lsin»). Javobda nima
  qilingani va `undo` — «↩️ Qaytarish» uchun o'sha `/do` ga yuboriladigan so'rov (vaqtli smena uchun
  `{"cancel_job": id}`). Hozirgi smena buyrug'i natijasi shu javobda, chatga xabar yo'q.
- **Karta qoladi** — lidlarga xabar ketadigan ishlar: `push`, `text`, `template` va ⏱ `dojim` (egasi: «lidlarga xabar
  ketadigan ishlar (Push, matn, shablon, avto-dojim) — karta qolsin»). `/do` ularni rad etadi (`need_confirm`) — faqat
  `/plan` → karta → ✅ → `/confirm`.
- `POST /plan` → karta → bitta ✅ (`POST /confirm`), `action`:
  - `push`, `text` (avvalgidek), `template` — CRM'dagi istalgan shablon (`template_id`) lidlarga (kimga/soni/vaqti —
    Push kabi). Ro'yxat `waiting` — «💬 javob kutayotganlar» (CRM «Ждут ответа» yoki o'qilmagani bor): egasining
    matni aynan shularga; chat ochilmaydi, faqat belgi.
  - `shift` — `op`: `pause` (`minutes` bilan — N daqiqadan keyin ▶️ o'zi davom etadi, ⏰ Rejalar'da ko'rinadi),
    `resume`, `start`, `end`; `at` — vaqtida. CRM'dagi «Пауза / Продолжить / Начать смену / Закончить» bilan bir xil.
  - Darhol bajariladiganlar (✅ dan keyin; ⏰ rejaga va chatga yozilmaydi): `settings` (`set`: `limit`, `speed`,
    `drip`, `idle_minutes`, `repeat_minutes`, `period_days`, `range`, `chain`, `cold_after`, `statuses` — faqat shu
    sherikniki, karta «eski → yangi»), `push_new` (`text` — 🎲 variantlar bilan; nomini bot beradi, CRM'ga fonda
    qo'shiladi), `push_current`, `push_archive`, `push_restore` (`push_no`), `dojim` (`rule_id`, `on`).

**CRM'da pauza — xato emas** (egasi, 2026-12-22: «CRM'da pauza qilsam, bot "CRM ishlamayapti" deyapti; ekranda pauza
turgan bo'lsa — men tanaffusdaman, "Davom etish" bosilsa bo'ldi»). Bot CRM smenasini (`/api/v1/shifts/me`) biladi:
- 🩺 nazorat pauzada (yoki smena yo'q bo'lsa) xabar bermaydi — «🩺 HH:MM — ⏸ CRM'da pauza (tanaffus) — bu xato emas».
- Push yuborayotganda CRM pauzaga o'tsa — to'xtamaydi: «⏸ CRM pauzada — kutyapman», pauza tugagach o'sha liddan
  davom etadi (4 soatdan oshsa yoki smena tugasa — sababi bilan to'xtaydi). ⏱ Avto-dojim qadami pauzada yopilmaydi.
- ☀️ / 🌙 kartasi va 🔄 Lidlar pauzada: «⏸ Siz CRM'da pauzadasiz — bu xato emas» va «▶️ Davom etish» (CRM'dagi
  «Продолжить» bilan bir xil); smena boshlanmagan bo'lsa — «▶️ Smenani boshlash».

## Buyruqlar

- Shaxsiy chat: `/menu` — panel, `/hisobot` — bugungi hisobot, `/id` — Telegram ID (faqat adminlarga; xodim /start
  bossa — faqat cheklar yo'riqnomasi, tugmasiz). Xodimning «/» menyusida faqat `/gaz` (menyu va ID yo'q); ega va
  adminlarda — `/menu`, `/hisobot`, `/id` (o'zi ham RD da ishlasa — `/gaz` ham).
- «Проёб» guruhi:
  - `/proyob` — shu guruhni «Проёб» qilish. **Mavzuli guruh bo'lsa** — kerakli mavzuning ichida `/proyob` yozing: bot
    zaderjka, eslatma, 📌 doska, Push paneli va haftalik xulosani faqat shu mavzuga yozadi (egasi, 2026-11-17).
  - `/achot` — **alohida achot guruhi**: botni o'sha guruhga qo'shing, admin qiling va `/achot` yozing. Achotlar shu
    guruhda hisoblanadi, bot achotga reply qilib kassani yozadi («✅ Cred · 17.11 · 2 чека · 4 550» — o'chmaydi).
    Belgilanmagan bo'lsa — achotlar «Проёб»ning o'zida. Ikkalasi ham ⚙️ Sozlamalar → 👥 «Проёб» da ko'rinadi.
  - `/statistika` — hafta xulosasi va eng yaxshilar
  - `/topweek` — shu hafta kassasi, `/toplast` — o'tgan hafta, `/topall` — shu kungacha (boshlang'ich kassa bilan)
  - `/frozen` — 💤 qotib qolgan lidlar, `/cooling` — 📉 soviyotgan lidlar (har RD alohida xabar)
  - `/clean` — 🧹 javob berilgan «задержка» xabarlarini o'chirish (javob kutayotganlari qoladi)
    (bularni faqat ega yoki admin yoza oladi)
  - `/id` — guruh ID si

Bot guruhda xabarlarni ko'rishi uchun uni guruhda admin qiling.

## 🔒 Panel qulfi

- Kod: ⚙️ Sozlamalar → 🤝 Sheriklar → 🔒 Qulf kodi (4–32 belgi, hamma ega akkauntlari uchun bitta). Bazada faqat
  shifrlangan izi saqlanadi.
- Bosh menyuda «🔒 Qulflash» — faqat shu akkauntdagi panel yopiladi; ikkinchi ega akkaunti ishlayveradi. Bot o'z ishini
  davom ettiradi (zaderjka, jarima, Push, «Проёб»).
- Qulf paytida shu chatda /start, tugma yoki matn — faqat «Бот сейчас не работает.». Xato kod — o'sha matn turaveradi.
- To'g'ri kodni yozsangiz — panel qaytadi va qulf paytida kelgan xabarlar (savollar, ogohlantirishlar, haftalik baza
  nusxasi) keladi. Yozgan kodingiz chatdan darhol o'chadi.
- Kodni unutsangiz: ikkinchi (ochiq) akkauntdan 🔒 Qulf kodini almashtiring. Ikkalasi ham qulflangan bo'lsa — bot
  kodida bir martalik ochish bor (`lock.FORCE_UNLOCK`, 2026-11-05 da ishlatildi): yangi versiya ishga tushganda
  hamma qulf ochiladi, eski kod o'chadi, sizga «🔓 Qulf ochildi», qulf paytidagi xabarlar va panel keladi. Yangi
  kodni o'zingiz qo'yasiz (⚙️ → 🤝 Sheriklar → 🔒 Qulf kodi yoki «🔒 Qulflash» bosilganda bot o'zi so'raydi).

## 🫀 Bot tirikligi

Ichki qism (zaderjka nazorati, doska, panel) 5 daqiqa qotib qolsa — sizga xabar keladi; qayta ishlasa — o'sha xabar
«✅ qayta ishlayapti» ga almashadi. Bot butunlay o'chib, keyin qayta yonsa (5 daqiqadan ko'p to'xtagan bo'lsa) —
«⚠️ Bot 14:05–14:12 orasida to'xtab turdi (7 daq)». Qisqa o'chishlar (yangi versiya yuklanganda) — xabarsiz.

## Zaxira

Har hafta sizga baza nusxasi keladi. Uni istalgan vaqtda olish mumkin: ⚙️ → 💾 Zaxira nusxa.
