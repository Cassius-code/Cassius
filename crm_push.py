"""📣 Push — CRM orqali (egasi, 2026-12-08: «avto push ishlamaydi — vaqtincha bot qilsin»; «eski pushdagidek — lid
qachon yozganiga qarab»; «lid statuslarini o'zim tanlayman»; «bitta akkaunt ulanadi va unda CRM bo'ladi»).

* Push xabari — CRM shabloni (video, ovoz, кружок, rasm yoki matn), CRM'dagi alohida «PUSH» papkasida. Har Push —
  raqam (№): bitta raqamli Push bitta chatga hech qachon ikki marta ketmaydi; bir chatga Push'lar orasida kamida
  3 soat (🔁 takror).
* ⛓ Dojim zanjiri (egasi, 2026-12-09): har lid navbatdagi Push'ni oladi — №1 ni olgan keyingi safar №2 ni, keyin №3
  ni. Javob yozgan lid zanjirdan chiqmaydi («birinchisiga javob bergan lid jim bo'lib qolib ketishi mumkin»): yana jim
  bo'lsa — navbatdagisini oladi. Zanjir o'chiq bo'lsa — hammaga 📚 hozirgi Push.
* 🧊 Javob bermaganlar: ketma-ket 3 ta (sozlanadi) Push'ga javob bermagan lidga oddiy Push ketmaydi; 🏷 Statuslar'da
  «🧊 Javob bermaganlar» tanlansa — Push faqat ularga (alohida Push).
* FD'dagi lidga hech narsa ketmaydi; bugun kelgan yangi lidga (FD'dan bugun o'tgan) — o'sha kuni ham (egasi: «stavka
  ketayotgan payti lidga nimadir ketib qolmasligi kerak»). Yangi lid — chat CRM'da bugun birinchi ko'ringan yoki bugun
  FD'da ko'ringan bo'lsa.
* Akkaunt — har sherikning o'zi (egasi, 2026-12-10: «u push qilsa — unikidan emas, manikidan ketib qoldi»): botni kim
  ishlatsa (ACTOR), CRM o'shaning akkauntida ochiladi va Push o'sha akkauntning chatlariga ketadi. Asosiy egasi —
  ⚙️ → 🔗 CRM → 📲 Akkaunt (umumiy sozlama); sherik — o'zi tanlagani, bo'lmasa botga ulangan o'z Telegram akkaunti yoki
  👥 Sherik CRM akkaunti. Sheriklarning Push'i bir vaqtda (parallel) ketadi; 📚 Push ro'yxati, ⛓, 🏷 va ⚙️ — umumiy.
* Kimga: CRM «Все» ro'yxati — CRM'dagi hamma lid (📅 baza sanasi yo'q: eski CRM yo'q, yangisiga hamma lid o'tmagan);
  🏷 statuslar belgilangan bo'lsa — faqat shu statusdagi lidlar. «Ждут ответа» va o'qilmagan xabarli chatlarga — yo'q
  (ularga javob kerak). Hozir gaplashayotganlarga (⏳ jim turish daqiqasi ichida) — yo'q, yuborish paytida ham.
* «Oxirgi yozishma» — CRM'dagi oxirgi xabar vaqti (lid yoki xodim yozgan); oxirgi xabar botning Push'i bo'lsa —
  Push'dan oldingisi. 🗓 Davr shu vaqt bo'yicha. 🌅 Ertalabki — bugun gaplashmaganlar; ☀️ / 🌙 — hammasi.
  Tartib — oxirgi yozishmasi eng yangisidan eskisiga.
* «Все» 300 tagacha beradi — to'lsa, qolganlari har status ro'yxatidan yig'iladi (egasi, 2026-12-21).
* Lid chatni o'chirgan yoki bloklagan (CRM'dagi belgi, yoki CRM shu chatga yubormadi) — Push ketmaydi, 7 kun.
* Ommaviy ko'chirish (chatlar boshqa operatorga o'tdi/qaytdi, o'rin bosish): ko'p chatning vaqti bir daqiqa ichida —
  bu suhbat emas; oxirgi haqiqiy yozishmasi olinadi, «yangi lid» ham emas (egasi, 2026-12-21).
* Xabar matni, ism, raqam o'qilmaydi — faqat chat ID, oxirgi xabar vaqti va o'qilmaganlar soni.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import random
import time

from .context import ACTOR
from .crm import LIST_MAX, CrmError, send_key
from .push import MIN_REPEAT, SPEEDS  # 🔁 ilgari kamida shuncha edi — bir martalik o'tish uchun; ▶️ 🐢 ehtiyot
from .timeutil import day_start

log = logging.getLogger("crm_push")

MAX_ERRORS = 3                 # ketma-ket shuncha chatga yuborilmasa — Push to'xtaydi (sababi ko'rsatiladi)
RECHECK = 60                   # yuborish paytida chatlar ro'yxati shuncha soniyada bir yangilanadi (gaplashib qoldimi)
PAUSE_POLL = 60                # CRM'da pauza — shuncha soniyada bir smena qayta so'raladi
PAUSE_MAX = 4 * 3600           # pauza shundan uzoq cho'zilsa — Push to'xtaydi (sababi aytiladi)
OWN_PUSH_GAP = 300             # CRM'dagi oxirgi xabar bizning Push'dan keyin shuncha soniya ichida — o'sha Push
SLOTS = ("morning", "day", "evening", "night")   # 💤 night — «Xayrli tun» (egasi, 2026-12-22)
NIGHT_NEW = 5 * 3600           # 💤 shuncha vaqt ichida RD'ga o'tgan yangi lidga yo'q; bugun ertaroq kelganiga — bo'ladi
# ▶️ Start bu statusdagi lidlarga hech qachon yozmaydi (egasi, 2026-12-22: «xayrol statusiga ham yubora olmasin; klaun va
# marinovkaga ham start yozmasin»). Status nomi CRM'da qanday yozilgan bo'lsa ham (kirill/lotin, katta-kichik harf) taniladi.
START_BAN = ("хайрол", "хайрал", "xayrol", "hayrol", "xairol", "клоун", "klaun", "kloun", "clown", "маринов", "marinov")
COLD = "__cold__"              # 🏷 «🧊 Javob bermaganlar» — Push faqat ularga (egasi, 2026-12-09)
NOREPLY = "__noreply_today__"  # 📱 «bugun Push olib javob bermaganlar» — AI shu lidlarga yana yuborsin (egasi, 2026-12-21)
WAITS = "__waiting__"          # 📱 «javob kutayotganlarga shu matnni yubor» (egasi, 2026-12-22: «matnni men yozaman, AI
#                                yuboradi; chatlarni hech qachon o'qimaydi») — CRM'ning «Ждут ответа» belgisi bo'yicha
MARKS = (COLD, NOREPLY, WAITS)  # ro'yxat emas — belgilar (CRM statusi emas)
REPEAT_MAX = 7 * 24 * 60       # 🔁 Takror — 0 (cheklovsiz) dan bir haftagacha; 180 endi qat'iy emas (egasi, 2026-12-21)
MISSING = (400, 403, 404)      # CRM bu papkani bermadi (masalan FD yo'q) — bo'sh deb olinadi
PAR = 6                        # CRM'ga bir vaqtda nechta ro'yxat so'rovi (ketma-ket — sekin edi; egasi 2026-12-21)


async def _status_lists(sess, values, soft: bool) -> list:
    """Har status ro'yxati — bir vaqtda (PAR tadan). soft — CRM bermagan status (MISSING) None bo'ladi."""
    sem = asyncio.Semaphore(PAR)

    async def one(st):
        async with sem:
            try:
                return await sess.chats("all", st)
            except CrmError as exc:
                if soft and exc.status in MISSING:
                    return None
                raise

    got = await asyncio.gather(*(one(st) for st in values), return_exceptions=True)
    for g in got:
        if isinstance(g, BaseException):
            raise g
    return got


def _union(base: list[dict], parts) -> list[dict]:
    rows, seen = list(base), {r["chat"] for r in base}
    for part in parts:
        for r in part or ():
            if r["chat"] not in seen:
                seen.add(r["chat"])
                rows.append(r)
    return rows
MOVED_N, MOVED_GAP = 8, 90     # shuncha chatning oxirgi vaqti shuncha soniya ichida — ommaviy ko'chirish (chatlar
                               # boshqa operatorga o'tdi/qaytdi, o'rin bosish), suhbat emas (egasi, 2026-12-21)
DEAD = (403, 404, 410)         # CRM shu bitta chatga yubormadi (o'chirgan/bloklagan, boshqa operatorda) — boshqalariga
DEAD_DAYS = 1                  # davom; o'sha chat shuncha kun o'tkaziladi (har Push'da qayta urinib xato yig'masin)
DEAD_STOP = 20                 # shuncha chat ketma-ket rad etilsa — baribir to'xtaydi (CRM'da umumiy muammo)


# Har sherikning o'z ⚙️ Push sozlamalari (egasi, 2026-12-21: «sherik o'zi 15 ta belgilasa menda ham 15 ta bo'lib qolyapti
# — bular aralashmasin, mening tanlovim bilan uniki farq qilsin»). Asosiy egasi — oddiy kalitlar, sherik — «kalit:uid»
# (birinchi marta — o'sha paytdagi umumiy qiymatdan nusxa). 📚 Push ro'yxatining o'zi — umumiy.
OWN_KEYS = frozenset(("push_limit", "push_speed", "push_drip", "push_idle_minutes", "push_repeat_minutes", "push_days",
                      "push_range_from", "push_range_to", "crm_chain", "crm_cold_after", "crm_statuses", "crm_push_cur",
                      "push_night_idle", "push_var_order"))
VAR_QUEUE = "queue"            # 🎲 variantlar navbat bilan: 100 lid / 10 variant — har biri 10 taga, ortgani tasodifiy


def start_banned(name: str) -> bool:
    """▶️ Start yozmaydigan status (Хайрол, Клоун, Мариновка)."""
    low = " ".join(str(name or "").lower().split())
    return any(b in low for b in START_BAN)


def var_plan(n: int, k: int, rng=random) -> list[int]:
    """🎲 navbat bilan: n ta lidga k ta variant — 1-variant birinchi n//k taga, 2-si keyingi n//k taga …; ortib qolgani
    (n % k) tasodifiy (egasi, 2026-12-22: «10 xil Push, 100 ta lid — har biri 10 taga; 105 desam qolgan 5 tasi random»).
    -> har lid uchun variant raqami (0 dan)."""
    if k <= 1:
        return [0] * n
    b = n // k
    return [i // b if b and i < b * k else rng.randrange(k) for i in range(n)]


class Prefs:
    """Baza — lekin OWN_KEYS sozlamalari botni ishlatayotgan sherikniki (who() -> uid; None — oddiy kalit)."""

    def __init__(self, db, who):
        self._db, self._who, self._made = db, who, set()

    def key(self, k: str) -> str:
        uid = self._who() if k in OWN_KEYS else None
        if uid is None:
            return k
        own = f"{k}:{uid}"
        if own not in self._made:
            if self._db.one("SELECT 1 FROM settings WHERE key=?", (own,)) is None:
                self._db.set(own, self._db.get(k))
            self._made.add(own)
        return own

    def get(self, k: str) -> str:
        return self._db.get(self.key(k))

    def get_int(self, k: str, default: int = 0) -> int:
        return self._db.get_int(self.key(k), default)

    def set(self, k: str, value) -> None:
        self._db.set(self.key(k), value)

    def flag(self, k: str) -> bool:
        return self._db.flag(self.key(k))

    def __getattr__(self, name):
        return getattr(self._db, name)


class _Own:
    """push.Pusher'ning davr / tezlik / bo'lib yuborish hisoblari — shu sherikning sozlamalari bilan."""

    def __init__(self, base, prefs):
        self._b, self.db = base, prefs

    def __getattr__(self, name):
        f = getattr(type(self._b), name, None)
        if inspect.isfunction(f):
            return f.__get__(self)
        return getattr(self._b, name)


class CrmPusher:
    def __init__(self, db, tz, notifier, hub, base, sleep=asyncio.sleep, clock=time.time):
        self.db, self.tz, self.notifier, self.hub = db, tz, notifier, hub
        self.base = base                                  # push.Pusher — tezlik, bo'lib yuborish, davr sozlamalari
        self.prefs = Prefs(db, self._pref_uid)            # ⚙️ sozlamalar — har sherikniki
        self.pb = _Own(base, self.prefs)
        self._repeat_free()
        self._sleep, self.clock = sleep, clock
        self._runs: dict[int, dict] = {}                  # akkaunt -> {"stop", "progress"} — ketayotgan Push'lar
        self.last: dict | None = None
        self.last_of: dict[int, dict] = {}

    # ------------------------------------------------------------ ketayotgan Push — har akkauntniki alohida
    @property
    def running(self) -> bool:
        """Botni ishlatayotgan sherikning akkauntida Push ketyaptimi."""
        return self.account() in self._runs

    @running.setter
    def running(self, on: bool) -> None:
        acc = self.account()
        if on:
            self._runs.setdefault(acc, {"stop": False, "progress": ""})
        else:
            self._runs.pop(acc, None)

    @property
    def progress_text(self) -> str:
        return (self._runs.get(self.account()) or {}).get("progress", "")

    @progress_text.setter
    def progress_text(self, text: str) -> None:
        run = self._runs.get(self.account())
        if run is not None:
            run["progress"] = text

    def busy(self) -> list[int]:
        """Push ketayotgan akkauntlar (hamma sheriklarniki)."""
        return list(self._runs)

    # ------------------------------------------------------------ 📚 Push'lar (har biri — raqam)
    def pushes(self) -> list:
        return self.db.all("SELECT * FROM crm_pushes WHERE archived=0 ORDER BY id DESC")

    def get(self, pid: int):
        return self.db.one("SELECT * FROM crm_pushes WHERE id=?", (pid,))

    def _pref_uid(self) -> int | None:
        uid = ACTOR.get()
        return uid if uid is not None and uid != self.primary() else None

    def current(self):
        pid = self.prefs.get_int("crm_push_cur")
        row = self.get(pid) if pid else None
        return row if row is not None and not row["archived"] else None

    def set_current(self, pid: int) -> None:
        self.prefs.set("crm_push_cur", pid)

    def set_current_all(self, pid: int) -> None:
        """Yangi Push — hamma sherikda ham hozirgi Push (egasi, 2026-12-22: «men kiritgan Push sherigimda ham hozirgi
        bo'lib belgilansin»)."""
        prim = self.primary()
        self.db.set("crm_push_cur", pid)
        for uid in self.people():
            if uid != prim:
                self.db.set(f"crm_push_cur:{uid}", pid)

    def idle_for(self, slot: str) -> int:
        """⏳ Jim turgan (daqiqa). 💤 Xayrli tun — o'z vaqti (⚙️ da alohida); tanlanmagan bo'lsa — umumiy ⏳."""
        if slot == "night":
            raw = (self.prefs.get("push_night_idle") or "").strip()
            if raw.isdigit():
                return int(raw)
        return max(0, self.prefs.get_int("push_idle_minutes"))

    def var_queue(self) -> bool:
        return self.prefs.get("push_var_order") == VAR_QUEUE

    async def ban_chats(self, sess) -> set:
        """▶️ Start yozmaydigan statuslardagi chatlar (faqat CRM ro'yxatidan — xabar o'qilmaydi)."""
        vals = [v for v, n in await sess.statuses() if v and start_banned(n)]
        if not vals:
            return set()
        return {r["chat"] for part in await _status_lists(sess, vals, soft=True) if part for r in part}

    def create(self, title: str, kind: str, has_text: bool) -> int:
        """title bazaga yozilmaydi (egasi, 2026-12-09: «server nomini ko'rmasin») — nomi CRM'da, Push shablonining nomi."""
        cur = self.db.run("INSERT INTO crm_pushes(title, kind, has_text, created_ts) VALUES('',?,?,?)",
                          (kind, 1 if has_text else 0, int(self.clock())))
        return int(cur.lastrowid)

    def archive(self, pid: int) -> None:
        self.db.run("UPDATE crm_pushes SET archived=1 WHERE id=?", (pid,))
        if self.prefs.get_int("crm_push_cur") == pid:
            self.prefs.set("crm_push_cur", 0)

    def set_tpl(self, pid: int, acc_id: int, tid: str) -> None:
        self.db.run("INSERT OR REPLACE INTO crm_push_tpl(push_id, acc_id, tid) VALUES(?,?,?)", (pid, acc_id, tid))

    def tpl(self, pid: int, acc_id: int) -> str | None:
        row = self.db.one("SELECT tid FROM crm_push_tpl WHERE push_id=? AND acc_id=?", (pid, acc_id))
        return row["tid"] if row is not None else None

    # 🎲 variantlar (egasi, 2026-12-21): 0 — asosiy (crm_push_tpl), 1.. — qo'shimchalari; har lidga tasodifiy biri
    def set_var(self, pid: int, acc_id: int, n: int, tid: str) -> None:
        if n == 0:
            self.set_tpl(pid, acc_id, tid)
        else:
            self.db.run("INSERT OR REPLACE INTO crm_push_var(push_id, acc_id, n, tid) VALUES(?,?,?,?)",
                        (pid, acc_id, n, tid))

    def var(self, pid: int, acc_id: int, n: int) -> str | None:
        if n == 0:
            return self.tpl(pid, acc_id)
        row = self.db.one("SELECT tid FROM crm_push_var WHERE push_id=? AND acc_id=? AND n=?", (pid, acc_id, n))
        return row["tid"] if row is not None else None

    def set_vars(self, pid: int, n: int) -> None:
        self.db.run("UPDATE crm_pushes SET vars=? WHERE id=?", (max(1, n), pid))

    def variants(self, pid: int, acc_id: int) -> list[str]:
        """Shu akkaunt CRM'idagi hamma variant shablonlari (birinchisi — asosiy)."""
        first = self.tpl(pid, acc_id)
        if not first:
            return []
        return [first] + [r["tid"] for r in self.db.all("SELECT tid FROM crm_push_var WHERE push_id=? AND acc_id=? "
                                                         "ORDER BY n", (pid, acc_id))]

    def nvars(self, p) -> int:
        try:
            return max(1, int(p["vars"]))
        except (KeyError, IndexError, TypeError, ValueError):
            return 1

    def got_count(self, pid: int, acc_id: int | None = None) -> int:
        acc_id = self.account() if acc_id is None else acc_id
        return self.db.scalar("SELECT COUNT(*) FROM crm_push_got WHERE push_id=? AND acc_id=?", (pid, acc_id))

    def missing(self, acc_id: int) -> list:
        """📚 Push'lar — shu akkaunt CRM'ida shabloni yo'qlari (boshqa sherik qo'shgan: ko'chirish kerak)."""
        return [p for p in self.pushes() if len(self.variants(p["id"], acc_id)) < self.nvars(p)]

    # ------------------------------------------------------------ akkaunt (har sherikniki) va 🏷 statuslar
    def primary(self) -> int | None:
        """Umumiy akkaunt (⚙️ → 🔗 CRM → 📲) kimniki: o'sha Telegram akkaunt bilan botga yozadigan odam; bo'lmasa —
        sozlamadagi birinchi egasi."""
        sh = self.shared()
        from .accounts import MAIN
        if sh == MAIN:
            ub = getattr(self.hub, "userbot", None) if self.hub is not None else None
            tg = getattr(ub, "me_id", None)
        else:
            row = self.db.one("SELECT user_id FROM accounts WHERE id=?", (sh,))
            tg = row["user_id"] if row is not None else None
        if tg is not None and tg in self.people():
            return tg
        owners = tuple(getattr(self.notifier, "owners", ()) or ())
        return owners[0] if owners else None

    def account(self, uid: int | None = None) -> int:
        """Botni ishlatayotgan sherikning CRM akkaunti (uid berilmasa — ACTOR; fondagi ish — umumiy akkaunt)."""
        uid = ACTOR.get() if uid is None else uid
        if uid is not None and uid != self.primary():
            own = self.own(uid)
            if own is not None:
                return own
        return self.shared()

    def own(self, uid: int) -> int | None:
        """Sherikning o'z akkaunti: o'zi tanlagani → botga ulangan o'z Telegram akkaunti → 👥 Sherik CRM akkaunti.
        Topilmasa — None (umumiy akkaunt ishlatiladi, ekranda ogohlantiriladi)."""
        raw = (self.db.get(f"crm_acc:{uid}") or "").strip()
        if raw.lstrip("-").isdigit():
            return int(raw)
        row = self.db.one("SELECT id FROM accounts WHERE user_id=? AND paused=0 AND session<>'' ORDER BY id", (uid,))
        if row is not None:
            return int(row["id"])
        ub = getattr(self.hub, "userbot", None) if self.hub is not None else None
        if ub is not None and getattr(ub, "me_id", None) == uid:
            from .accounts import MAIN
            return MAIN
        acc2 = (self.db.get("crm2_acc") or "").strip()
        if acc2.lstrip("-").isdigit() and not (self.db.get("crm2_bot") or "").strip() and int(acc2) != self.shared():
            return int(acc2)                              # 👥 sherik CRM'i — o'sha bot, boshqa akkaunt
        return None

    def unset(self, uid: int | None = None) -> bool:
        """Sherikning o'z akkaunti topilmadi — Push umumiy akkauntdan ketardi (ruxsat etilmaydi)."""
        uid = ACTOR.get() if uid is None else uid
        return uid is not None and uid != self.primary() and self.own(uid) is None

    def accounts(self) -> list[int]:
        """Hamma sheriklarning CRM akkauntlari (umumiysi birinchi) — ⏱ Avto-dojim, 📚 ko'chirish."""
        out = [self.shared()]
        for uid in self.people():
            acc = self.own(uid) if uid != self.primary() else None
            if acc is not None and acc not in out:
                out.append(acc)
        return out

    def people(self) -> list[int]:
        """Botdan foydalanadiganlar (egalar va to'liq huquqlilar)."""
        n = self.notifier
        return list(n.staff_ids()) if hasattr(n, "staff_ids") else list(n.owner_ids()) if hasattr(n, "owner_ids") else []

    def shared(self) -> int:
        """Umumiy CRM akkaunti (asosiy akkaunt — -1). Tanlanmagan bo'lsa — oldin CRM uchun yoqilgani, bo'lmasa — asosiy."""
        raw = (self.db.get("crm_acc") or "").strip()
        if raw.lstrip("-").isdigit():
            return int(raw)
        for row in self.db.all("SELECT key FROM settings WHERE key LIKE 'crm_on:%' AND value='1' ORDER BY key"):
            try:
                return int(row["key"].split(":", 1)[1])
            except ValueError:
                continue
        from .accounts import MAIN
        return MAIN

    def set_account(self, acc_id: int) -> None:
        """⚙️ → 🔗 CRM → 📲: asosiy egasi — umumiy akkaunt, sherik — o'ziniki."""
        uid = ACTOR.get()
        self.db.set(f"crm_acc:{uid}" if uid is not None and uid != self.primary() else "crm_acc", acc_id)

    def statuses(self) -> dict[str, str]:
        """🏷 Belgilangan lid statuslari {qiymat: nomi}; bo'sh — hamma lidlar."""
        try:
            d = json.loads(self.prefs.get("crm_statuses") or "{}")
        except ValueError:
            return {}
        return {str(k): str(v) for k, v in d.items()} if isinstance(d, dict) else {}

    def set_statuses(self, d: dict[str, str]) -> None:
        self.prefs.set("crm_statuses", json.dumps(d, ensure_ascii=False))

    def cold_mode(self) -> bool:
        """🏷 da «🧊 Javob bermaganlar» tanlangan — Push faqat ularga."""
        return COLD in self.statuses()

    def cold_after(self) -> int:
        return max(1, self.prefs.get_int("crm_cold_after", 3))

    def _repeat_free(self) -> None:
        """Bir martalik: 🔁 Takror ilgari kamida 180 daqiqa edi — hozirgi qiymati shunday saqlanadi (o'zgarmasin),
        bundan keyin egasi xohlagan qiymat (0 dan) qo'yiladi."""
        if self.db.flag("crm_repeat_free"):
            return
        for r in self.db.all("SELECT key, value FROM settings WHERE key='push_repeat_minutes' "
                             "OR key LIKE 'push_repeat_minutes:%'"):
            try:
                v = int(float(r["value"] or 0))
            except ValueError:
                v = 0
            if v < MIN_REPEAT:
                self.db.set(r["key"], str(MIN_REPEAT))
        if self.db.one("SELECT 1 FROM settings WHERE key='push_repeat_minutes'") is None:
            self.db.set("push_repeat_minutes", str(MIN_REPEAT))
        self.db.set("crm_repeat_free", "1")

    def repeat_minutes(self) -> int:
        """🔁 Bir lidga Push'lar orasida kamida necha daqiqa (0 — cheklovsiz). Endi 180 qat'iy emas: egasi xohlagancha."""
        return min(REPEAT_MAX, max(0, self.prefs.get_int("push_repeat_minutes")))

    def chain_on(self) -> bool:
        return self.prefs.get("crm_chain") != "0"

    def chain(self, acc_id: int) -> list:
        """⛓ zanjir: 📚 ro'yxatdagi Push'lar raqam tartibida (shu akkauntda CRM shabloni borlari)."""
        return [p for p in self.pushes()[::-1] if self.tpl(p["id"], acc_id)]

    def limit(self) -> int:
        return max(0, self.prefs.get_int("push_limit"))

    # ------------------------------------------------------------ kimga
    def _sts(self, ovr: dict | None) -> dict[str, str]:
        """🏷 statuslar: 📱 APK ishida — o'sha ishning ro'yxatlari, aks holda sherikning o'z tanlovi."""
        if ovr is not None and ovr.get("sts") is not None:
            return dict(ovr["sts"])
        return self.statuses()

    @staticmethod
    def _shape(every: list[dict], parts: dict, sts: list) -> tuple[list[dict], bool, list[dict], list[dict]]:
        """«Все» — faol lidlar. Status ro'yxatlarida «Все»da yo'q chatlar ham bor — bu 🗄 arxiv (o'chirgan/bloklagan,
        egasi arxivlagan; egasi, 2026-12-21: «bloklagan va o'chirganlar ko'p — arxiv bo'limida ko'rish mumkin», «arxivdagilarga
        Push yuborish shart emas»). Push faqat faollarga.
        -> (Push ro'yxati, chegaraga yetdimi, bot ko'rgan faollar, arxivdagilar)."""
        active = {r["chat"] for r in every}
        sel = [parts.get(v) for v in sts] if sts else list(parts.values())
        cap_parts = any(p is not None and len(p) >= LIST_MAX for p in sel)
        seen_all = _union(every, parts.values())
        if len(every) < LIST_MAX:                            # «Все» to'liq — hamma faol lid shu yerda
            rows = [r for r in _union([], sel) if r["chat"] in active] if sts else list(every)
            return rows, cap_parts, every, [r for r in seen_all if r["chat"] not in active]
        # «Все» 300 ga yetdi — qolgan faol lidlar faqat status ro'yxatlaridan; arxivni ajratib bo'lmaydi
        rows = _union([], sel) if sts else seen_all
        return rows, cap_parts or len(seen_all) == len(every), seen_all, []

    async def lists(self, sess, ovr: dict | None = None,
                    extra: bool = True) -> tuple[list[dict], bool, list[dict], list[dict]]:
        """CRM ro'yxati: «Все» (faol lidlar); 🏷 statuslar belgilangan bo'lsa — shu statuslardagi faollar. extra —
        arxivdagilarni sanash uchun har status ro'yxati ham olinadi (so'rovlar bir vaqtda). -> _shape."""
        sts = [st for st in self._sts(ovr) if st not in MARKS]
        values = sts or ([v for v, _n in await sess.statuses() if v] if extra else [])
        every, got = await asyncio.gather(sess.chats("all"), _status_lists(sess, values, soft=not sts))
        if not values and len(every) >= LIST_MAX:            # «Все» to'ldi — qolganlari statuslardan
            values = [v for v, _n in await sess.statuses() if v]
            got = await _status_lists(sess, values, soft=True)
        return self._shape(every, dict(zip(values, got)), sts)

    async def fetch(self, sess) -> tuple[list[dict], bool]:
        rows, capped, _seen, _arch = await self.lists(sess)
        return rows, capped

    @staticmethod
    async def fd_chats(sess) -> set:
        """FD'dagi chatlar — ularga hech narsa ketmaydi (lid hali FD'da: stavka ketyapti)."""
        try:
            return {r["chat"] for r in await sess.chats("fd")}
        except CrmError as exc:
            if exc.status not in MISSING:
                raise
            log.warning("CRM FD ro'yxati: %s", exc)
            return set()

    def moved(self, rows: list[dict], last: dict) -> set:
        """Ommaviy ko'chirilgan chatlar: ko'p chatning oxirgi vaqti bir-biriga juda yaqin (chatlar boshqa operatorga
        o'tdi yoki qaytdi, o'rin bosish) — bu suhbat emas. Botning o'z Push'i bilan tushuntiriladigan vaqtlar hisobga
        olinmaydi (Push ham ketma-ket ketadi). Xabar matni o'qilmaydi — faqat vaqtlar."""
        ts = sorted((r["at"], r["chat"]) for r in rows
                    if r["at"] > 0 and not (r["chat"] in last and r["at"] <= last[r["chat"]][0] + OWN_PUSH_GAP))
        out, j = set(), 0
        for i in range(len(ts)):
            while ts[i][0] - ts[j][0] > MOVED_GAP:
                j += 1
            if i - j + 1 >= MOVED_N:
                out.update(c for _t, c in ts[j:i + 1])
        return out

    @staticmethod
    def _log_rows(rows: list[dict]) -> None:
        """Jurnalga faqat sonlar: 🔁 o'rin bosish belgisi CRM'da topilyaptimi (ism, kod, yozishma yo'q)."""
        log.info("CRM ro'yxat: faol %d, o'rin bosish %d, data-own'siz %d", len(rows),
                 sum(1 for r in rows if r.get("cover")), sum(1 for r in rows if not r.get("own", True)))

    def note_seen(self, acc_id: int, rows: list[dict], fd: set, now: int | None = None) -> None:
        """Chat CRM'da birinchi ko'ringan va FD'da ko'ringan vaqti, oxirgi haqiqiy yozishmasi (ommaviy ko'chirish
        vaqti emas). Yangi lid — ro'yxatda bugun yakka o'zi paydo bo'lgan chat: lid bizga «Переведён в RD» paytida
        birinchi marta ko'rinadi, uning oxirgi yozishmasi FD'dagi, eskiroq bo'lishi mumkin (egasi, 2026-12-21: «shu
        yozuvni ko'rgan bo'lsang, bu RD'ga o'tdi degani; ungacha u lid menda umuman ko'rinmaydi»). Boshqa operatordan
        to'da bo'lib ko'chib kelganlar (o'rin bosish) — yangi lid emas (egasi, 2026-12-21)."""
        now = int(self.clock() if now is None else now)
        known = {r["chat"] for r in self.db.all("SELECT chat FROM crm_seen WHERE acc_id=?", (acc_id,))}
        today = day_start(now, self.tz)
        moved = self.moved(rows, self._last_push(acc_id))
        # Bot akkauntni birinchi marta ko'rayotgan bo'lsa (sherik akkaunti bugun ulandi) yoki ro'yxat 300 ga yetgan
        # (eskilari statuslar bo'yicha birinchi marta olindi) — bugun yozishmagan chat eski lid: bot uni endi ko'rdi
        # xolos (egasi, 2026-12-21: «sherigimda lidlar yo'qdek»). Qolgan hollarda yangi paydo bo'lgan chat — bugun
        # RD'ga o'tgan lid, oxirgi yozishmasi qachon bo'lishidan qat'i nazar (o'sha kuni Push yo'q).
        strict = not known or len(rows) >= LIST_MAX
        # «o'rin bosish» — hamkasbdan vaqtincha o'tgan lid: yangi lid emas, Push oddiy liddek (egasi, 2026-12-22)
        new = [(acc_id, r["chat"], 0 if r["chat"] in moved or r.get("cover") or (strict and r["at"] < today) else now,
                now if r["chat"] in fd else 0, 0 if r["chat"] in moved else r["at"])
               for r in rows if r["chat"] not in known]
        new += [(acc_id, c, now, now, 0) for c in fd if c not in known and all(c != x[1] for x in new)]
        if new:
            self.db.many("INSERT OR IGNORE INTO crm_seen(acc_id, chat, first_ts, fd_ts, talk_at) VALUES(?,?,?,?,?)", new)
        old_fd = [(now, acc_id, c) for c in fd if c in known]
        if old_fd:
            self.db.many("UPDATE crm_seen SET fd_ts=? WHERE acc_id=? AND chat=?", old_fd)
        talk = [(r["at"], acc_id, r["chat"], r["at"]) for r in rows
                if r["chat"] in known and r["chat"] not in moved and r["at"] > 0]
        if talk:
            self.db.many("UPDATE crm_seen SET talk_at=? WHERE acc_id=? AND chat=? AND talk_at<?", talk)

    async def rescan(self, acc_id: int, now: int | None = None) -> dict:
        """🔄 Lidlarni qayta ko'rish (egasi, 2026-12-21: «bot CRM'dagi aniq lidlar va nima bo'layotganini tushunib
        olsin»; keyin: «raqamlarni solishtirib chiq — hammasi aniq, tiniq hisoblansin»): hamma ro'yxat qaytadan olinadi,
        bot bilgan narsalar yangilanadi. «Tayyor» va «o'tkazildi» —
        ☀️ tasdiqlash kartasi bilan AYNAN bir xil hisob (bir xil ro'yxat, bir xil qoidalar), shuning uchun sonlar mos
        keladi: faol = tayyor + o'tkazilganlar. Ism va yozishma yo'q; faqat bugun RD'ga o'tgan lidlarning kodi
        (tekshirish uchun)."""
        now = int(self.clock() if now is None else now)
        today = day_start(now, self.tz)
        sess = self.hub.session(acc_id)
        opts = [(v, n) for v, n in await sess.statuses() if v]
        sts = [st for st in self._sts(None) if st not in MARKS]
        values = [v for v, _n in opts] + [st for st in sts if st not in {v for v, _n in opts}]
        every, got, fd, wait_rows = await asyncio.gather(
            sess.chats("all"), _status_lists(sess, values, soft=True), self.fd_chats(sess), sess.chats("waiting"))
        parts = dict(zip(values, got))
        rows, capped, seen, arch = self._shape(every, parts, sts)
        by_status = [(name, len(parts[v])) for v, name in opts if parts.get(v) is not None]
        waiting = {r["chat"] for r in wait_rows}
        self._log_rows(seen)
        self.note_seen(acc_id, seen, fd, now)
        got_today = self.db.all("SELECT push_id, COUNT(DISTINCT chat) AS n FROM crm_push_got WHERE acc_id=? AND ts>=? "
                                "GROUP BY push_id ORDER BY push_id", (acc_id, today))
        cur = self.current()
        aud = self.audience(acc_id, rows, waiting, "day", cur["id"] if cur is not None else 0, now=now, fd=fd,
                            moved=self.moved(seen, self._last_push(acc_id)))
        return {"total": len(seen) + len(arch), "active": len(seen), "rows": len(rows), "sts": bool(sts),
                "archived": sum(1 for r in arch if r["chat"] not in fd),
                "fd_out": sum(1 for r in arch if r["chat"] in fd), "by_status": by_status,
                "new_codes": aud["new_today"], "cover_codes": aud["covers"], "pushed_today": self.db.scalar(
                    "SELECT COUNT(DISTINCT chat) FROM crm_push_got WHERE acc_id=? AND ts>=?", (acc_id, today)),
                "by_push": [(g["push_id"], g["n"]) for g in got_today if g["push_id"] > 0],
                "apk_today": sum(g["n"] for g in got_today if g["push_id"] <= 0),
                "ready": aud["pool"], "push": cur["id"] if cur is not None else 0, "stat": aud["stat"],
                "capped": capped}

    def _seen(self, acc_id: int) -> dict:
        """chat -> (birinchi ko'ringan, FD'da ko'ringan, oxirgi haqiqiy yozishma, CRM yubormagan vaqti)."""
        return {r["chat"]: (r["first_ts"], r["fd_ts"], r["talk_at"], r["dead_ts"])
                for r in self.db.all("SELECT chat, first_ts, fd_ts, talk_at, dead_ts FROM crm_seen WHERE acc_id=?",
                                     (acc_id,))}

    def mark_dead(self, acc_id: int, chat: str, now: int | None = None) -> None:
        now = int(self.clock() if now is None else now)
        self.db.run("INSERT INTO crm_seen(acc_id, chat, dead_ts) VALUES(?,?,?) "
                    "ON CONFLICT(acc_id, chat) DO UPDATE SET dead_ts=excluded.dead_ts", (acc_id, chat, now))

    def _history(self, acc_id: int) -> tuple[dict, dict]:
        """(chat -> (oxirgi Push vaqti, Push'dan oldingi yozishma vaqti), chat -> [(Push raqami, vaqti)])."""
        last, hist = {}, {}
        for r in self.db.all("SELECT chat, push_id, ts, at_before FROM crm_push_got WHERE acc_id=? ORDER BY ts",
                             (acc_id,)):
            last[r["chat"]] = (r["ts"], r["at_before"])
            hist.setdefault(r["chat"], []).append((r["push_id"], r["ts"]))
        return last, hist

    def _last_push(self, acc_id: int) -> dict:
        return self._history(acc_id)[0]

    def talk_of(self, row: dict, last: dict) -> int:
        at = row["at"]
        lp = last.get(row["chat"])
        if lp is not None and at <= lp[0] + OWN_PUSH_GAP:   # CRM'dagi oxirgi xabar — bizning Push
            return lp[1]
        return at

    def audience(self, acc_id: int, rows: list[dict], waiting: set, slot: str, push_id: int,
                 now: int | None = None, fd: set | None = None, moved: set | None = None,
                 ovr: dict | None = None) -> dict:
        """-> items: [(chat, oxirgi yozishma, Push raqami)] — ⛓ zanjirda har lidga o'z navbatdagisi.
        ovr — 📱 APK'dan kelgan ish: o'z Push raqami (zanjirsiz), ro'yxatlar, davr, soni yoki aniq lid kodlari.
        Lid kodlari berilsa — faqat shu lidlar; qat'iy qoidalar qoladi (o'chirgan/bloklagan, FD, bugungi yangi lid,
        shu raqamni olgan), qolganlari (davr, javob kutyapti, 🔁, ⏳, 🧊) — egasi aynan shu lidni aytgan."""
        now = int(self.clock() if now is None else now)
        slot = (ovr or {}).get("slot") or slot               # 📱 AI aytgan Push turi
        slot = slot if slot in SLOTS else "day"
        fd = fd or set()
        last, hist = self._history(acc_id)
        seen = self._seen(acc_id)
        moved = self.moved(rows, last) if moved is None else moved
        chain = [p["id"] for p in self.chain(acc_id)] if self.chain_on() and ovr is None else None
        lo, hi = self.pb.window(now)
        if ovr is not None and ovr.get("lo") is not None:
            lo, hi = ovr["lo"], ovr["hi"]
        repeat = self.repeat_minutes()
        idle = self.idle_for(slot)
        cold_n, cold_mode = self.cold_after(), COLD in self._sts(ovr)
        noreply = NOREPLY in self._sts(ovr)              # 📱 bugun Push olib javob bermaganlar — faqat ular
        waits = ovr is not None and WAITS in self._sts(ovr)  # 📱 javob kutayotganlar — faqat ular
        today = day_start(now, self.tz)
        fresh_from = now - NIGHT_NEW if slot == "night" else today   # 💤 — faqat oxirgi 5 soatda o'tgan yangi lidga yo'q
        ban = (ovr or {}).get("ban") or set()                # ▶️ Start yozmaydigan statuslar (Хайрол, Клоун, Мариновка)
        stat = {"rows": len(rows), "waiting": 0, "fd": 0, "new": 0, "window": 0, "got_before": 0, "done": 0,
                "cold": 0, "warm": 0, "repeated": 0, "busy": 0, "today": 0, "gone": 0, "refused": 0, "moved": 0,
                "missing": 0, "replied": 0, "unpushed": 0, "not_waiting": 0, "banned": 0}
        new_today: list[str] = []                            # bugun RD'ga o'tgan yangi lidlar (kodlari — 🔄 da tekshirish uchun)
        covers: list[str] = []                               # 🔁 o'rin bosish lidlari (kodlari — 🔄 da tekshirish uchun)
        codes = ovr.get("codes") if ovr is not None else None
        if codes is not None:                                # 📱 aniq lidlar — faqat shular
            rows = [r for r in rows if r.get("code") and r["code"] in codes]
            stat["missing"] = len(set(codes) - {r["code"] for r in rows})
        keep = []
        for r in rows:
            c = r["chat"]
            sn = seen.get(c)
            if r.get("gone"):
                stat["gone"] += 1                            # chatni o'chirgan/bloklagan — xabar yetmaydi
                continue
            if sn is not None and sn[3] > now - DEAD_DAYS * 86400:
                stat["refused"] += 1                         # yaqinda CRM bu chatga yubormadi
                continue
            cover = bool(r.get("cover"))                     # 🔁 o'rin bosish — hamkasbdan vaqtincha o'tgan
            if cover:
                covers.append(r.get("code") or "")
            if c in moved:                                   # ommaviy ko'chirish vaqti — suhbat emas
                stat["moved"] += 1
                # o'rin bosishda oxirgi haqiqiy yozishma noma'lum bo'lsa — o'tgan vaqti (🗓 davrdan tushib qolmasin)
                r = dict(r, at=(sn[2] if sn is not None else 0) or (r["at"] if cover else 0))
            # Bugun RD'ga o'tgan yangi lid — bot uni ro'yxatda bugun birinchi marta ko'rgan (note_seen) yoki u bugun
            # FD'da edi. Lid FD'da necha kun turganidan qat'i nazar — bizga bugun o'tdi (egasi, 2026-12-21: «lid FD'da
            # eskiroq bo'lishi mumkin, ammo menga shu yozuvdan keyin o'tadi»). O'sha kuni Push yo'q.
            # Sanoq va ro'yxat bir joyda — 🔄 Lidlar'dagi kodlar va «o'tkazildi»dagi son doim teng.
            if c in fd:
                stat["fd"] += 1                              # hozir FD'da (stavka) — hech narsa ketmaydi
                continue
            # 🔁 o'rin bosish bugun kelgan bo'lsa ham yangi lid emas — Push boshqalarga qanday ketsa, unga ham shunday
            # (egasi, 2026-12-22). Bugun FD'da ko'ringan bo'lsa — baribir yangi (stavka).
            if sn is not None and (sn[1] >= fresh_from or (sn[0] >= fresh_from and not cover)):
                stat["new"] += 1
                new_today.append(r.get("code") or "")
                continue
            if waits:                                        # 📱 egasi javob kutayotganlarga o'z matnini aytdi
                if not (c in waiting or r["unread"] > 0):
                    stat["not_waiting"] += 1
                    continue
                if c in ban:
                    stat["banned"] += 1                      # ▶️ Start bu statusga yozmaydi
                    continue
                if any(p == push_id for p, _t in hist.get(c, [])):
                    stat["got_before"] += 1
                    continue
                keep.append((c, self.talk_of(r, last), push_id))
                continue
            if codes is None and (c in waiting or r["unread"] > 0):
                stat["waiting"] += 1                         # javob kutyapti — Push emas, javob kerak
                continue
            talk = self.talk_of(r, last)
            if noreply:                                      # 📱 bugun Push olgan va undan keyin chatda hech kim yozmagan
                lp = last.get(c)
                if lp is None or lp[0] < today:
                    stat["unpushed"] += 1                    # bugun Push olmagan
                    continue
                if r["at"] > lp[0] + OWN_PUSH_GAP:
                    stat["replied"] += 1                     # Push'dan keyin yozishgan — javob bergan
                    continue
            if codes is not None:                            # 📱 egasi aynan shu lidni aytdi
                if any(p == push_id for p, _t in hist.get(c, [])):
                    stat["got_before"] += 1                  # shu raqam bir chatga ikki marta ketmaydi
                    continue
                keep.append((c, talk, push_id))
                continue
            if not (lo <= talk <= hi) and not (noreply and (ovr is None or ovr.get("lo") is None)):
                stat["window"] += 1                          # 🗓 davrdan tashqari (📭 rejimida — davr aytilsagina)
                continue
            got = hist.get(c, [])
            if chain is not None:                            # ⛓ navbatdagisi: olganlarining eng kattasidan keyingi
                top = max((p for p, _t in got), default=0)
                pid = next((x for x in chain if x > top), None)
                if pid is None:
                    stat["done"] += 1                        # zanjirdagi hamma Push'ni olgan
                    continue
            else:
                if any(p == push_id for p, _t in got):
                    stat["got_before"] += 1                  # 📚 shu raqamni olgan — hech qachon
                    continue
                pid = push_id
            cold = sum(1 for _p, t in got if t > talk) >= cold_n   # ketma-ket shuncha Push'ga javob yo'q
            if noreply:                                      # egasi aynan javob bermaganlarni aytdi — 🧊/🔁 emas
                keep.append((c, talk, pid))
                continue
            if cold and not cold_mode:
                stat["cold"] += 1
                continue
            if cold_mode and not cold:
                stat["warm"] += 1                            # 🧊 Push — faqat javob bermaganlarga
                continue
            lp = last.get(c)
            if repeat and lp is not None and lp[0] > now - repeat * 60:
                stat["repeated"] += 1                        # 🔁 yaqinda boshqa Push olgan
                continue
            if idle and talk > now - idle * 60:
                stat["busy"] += 1                            # hozir gaplashyapti
                continue
            if slot == "morning" and talk >= today:
                stat["today"] += 1                           # 🌅 — faqat bugun gaplashmaganlar
                continue
            keep.append((c, talk, pid))
        keep.sort(key=lambda x: -x[1])                       # oxirgi yozishmasi eng yangisidan eskisiga
        n = ovr["limit"] if ovr is not None and ovr.get("limit") is not None else self.limit()
        items = keep[:n] if n > 0 else keep
        groups = {"today": 0, "yesterday": 0, "week": 0, "older": 0}
        by_push: dict[int, int] = {}
        for _c, t, pid in items:
            groups["today" if t >= today else "yesterday" if t >= today - 86400 else
                   "week" if t >= today - 6 * 86400 else "older"] += 1
            by_push[pid] = by_push.get(pid, 0) + 1
        return {"items": items, "pool": len(keep), "stat": stat, "groups": groups, "limit": n, "total": len(rows),
                "new_today": new_today, "covers": covers,
                "by_push": dict(sorted(by_push.items())), "chain": chain}

    async def _audience(self, sess, acc: int, slot: str, push_id: int, ovr: dict | None = None) -> dict:
        (rows, capped, every, arch), wait_rows, fd = await asyncio.gather(
            self.lists(sess, ovr), sess.chats("waiting"), self.fd_chats(sess))     # bir vaqtda — tezroq
        waiting = {r["chat"] for r in wait_rows}
        self._log_rows(every)
        self.note_seen(acc, every, fd)
        moved = self.moved(every, self._last_push(acc))
        if ovr is not None and WAITS in self._sts(ovr):     # ▶️ Start / 💬 javob kutayotganlar — Хайрол, Клоун,
            ovr = dict(ovr, ban=await self.ban_chats(sess))  # Мариновка statuslariga yo'q
        aud = self.audience(acc, rows, waiting, slot, push_id, fd=fd, moved=moved, ovr=ovr)
        aud["moved_at"] = {r["chat"]: r["at"] for r in every if r["chat"] in moved}
        aud["capped"] = capped
        aud["archived"] = sum(1 for r in arch if r["chat"] not in fd)    # 🗄 arxivda — Push ketmaydi
        if ovr is not None:                                  # 📱 karta uchun lid kodlari (faqat xotirada)
            code = {r["chat"]: r.get("code", "") for r in rows}
            aud["codes"] = [code.get(c, "") for c, _t, _p in aud["items"]]
        return aud

    async def preview(self, slot: str) -> dict:
        """✅ Boshlashdan oldin — kimga ketadi (CRM'dan ro'yxat olinadi, hech narsa yuborilmaydi)."""
        push = self.current()
        acc = self.account()
        return await self._audience(self.hub.session(acc), acc, slot, push["id"] if push is not None else 0)

    def ready(self, acc_id: int) -> bool:
        """Yuboradigan Push bormi: ⛓ zanjirda — shablonli Push; aks holda — 📚 hozirgi Push."""
        return bool(self.chain(acc_id)) if self.chain_on() else self.current() is not None

    def estimate_minutes(self, n: int) -> int:
        return self.pb.estimate_minutes(n)

    # ------------------------------------------------------------ yuborish
    def stop(self, acc_id: int | None = None) -> None:
        """⏹ — botni ishlatayotgan sherikning Push'i (boshqasiniki davom etadi)."""
        run = self._runs.get(self.account() if acc_id is None else acc_id)
        if run is not None:
            run["stop"] = True

    def stop_all(self) -> None:
        for run in self._runs.values():
            run["stop"] = True

    async def run(self, slot: str, pin_for=None, ovr: dict | None = None) -> dict:
        """pin_for(akkaunt) -> ask_pin: CRM yangi qurilma uchun PIN so'rasa, egasidan so'raydigan funksiya.
        ovr — 📱 APK'dan kelgan ish (audience() ga qarang): "push_id" — shu Push (zanjirsiz) yoki "text" — oddiy
        matn (🎲 variantlari, har lidga tasodifiy biri), "job" — ish raqami (matnning kaliti: -job)."""
        acc_id = self.account()
        if acc_id in self._runs:
            return {"error": "busy"}
        if self.unset():
            return {"error": "no_acc"}
        texts = list(ovr.get("text") or []) if ovr is not None else []
        tpl = (ovr or {}).get("tpl")            # 📎 CRM'dagi istalgan shablon (AI: «shu shablonni shu lidlarga yubor»)
        if ovr is not None:
            chain = None
            push = ({"id": -int(ovr["job"]), "kind": "text", "has_text": 1, "archived": 0} if texts else
                    {"id": -int(ovr["job"]), "kind": tpl["kind"], "has_text": int(bool(tpl["texts"])), "archived": 0}
                    if tpl else self.get(int(ovr.get("push_id") or 0)))
            if push is None or push["archived"]:
                return {"error": "no_push"}
        else:
            chain = self.chain(acc_id) if self.chain_on() else None
            push = self.current() if chain is None else (chain[0] if chain else None)
        if push is None:
            return {"error": "no_push"}
        me = self._runs[acc_id] = {"stop": False, "progress": ""}
        started = int(self.clock())
        st = {"sent": 0, "failed": 0, "total": 0, "why": "", "skipped": 0, "capped": False, "gone": 0}
        if chain is not None:
            st["chain"] = {}                                 # ⛓ qaysi Push nechta lidga ketdi
        stats = {acc_id: st}
        # oddiy matn — 🧾 Push natijalariga yozilmaydi (u Push emas); natijasi 📱 ishning o'zida
        run_id = None if texts or tpl else int(self.db.run(
            "INSERT INTO crm_runs(started_ts, slot, push_id, status, acc_id) VALUES(?,?,?,'running',?)",
            (started, slot, push["id"], acc_id)).lastrowid)
        soft = ovr is None or ovr.get("codes") is None       # aniq lidlar — «gaplashib qoldi» tekshiruvi yo'q
        # ovozli shablonning matni yo'q hisoblanadi (CRM o'zi shunday)
        texts_of = {p["id"]: bool(p["has_text"]) and p["kind"] != "voice" for p in (chain or [push])}
        if tpl:
            texts_of[push["id"]] = bool(tpl["texts"])

        def live() -> None:
            me["progress"] = f"{st['sent']}/{st['total']}" + (f" · ✖️ {st['failed']}" if st["failed"] else "") + \
                (" · ⏸ CRM pauzada — kutyapman" if st.get("paused") else "")

        try:
            sess = self.hub.session(acc_id, pin_for(acc_id) if pin_for is not None else None)
            tids = {p["id"]: ([] if texts else [tpl["id"]] if tpl else self.variants(p["id"], acc_id))
                    for p in (chain or [push])}
            if not texts and not tids[push["id"]]:
                st["why"] = "bu akkauntda shu Push shabloni yo'q — «➕ Yangi Push»"
                return self._finish(run_id, push, slot, stats, acc_id)
            try:
                aud = await self._audience(sess, acc_id, slot, push["id"], ovr)
            except CrmError:
                held = await self._hold(sess, me, st, live)    # CRM'da pauza — tugashini kutadi
                if held != "on":
                    if not held:
                        raise
                    st["why"] = held
                    return self._finish(run_id, push, slot, stats, acc_id)
                aud = await self._audience(sess, acc_id, slot, push["id"], ovr)
            st["codes"] = dict(zip((c for c, _t, _p in aud["items"]), aud.get("codes") or []))
            items, st["capped"] = aud["items"], aud["capped"]
            st["total"] = len(items)
            live()
            drip_n, drip_m = self.pb.drip()
            lo, hi = SPEEDS[ovr["speed"]] if (ovr or {}).get("speed") in SPEEDS else self.pb.delays()
            idle = self.idle_for((ovr or {}).get("slot") or slot)
            # 🎲 variantlar: tasodifiy (har lidga) yoki navbat bilan (⚙️ → 🎲; har Push o'z lidlari bo'yicha)
            pick: dict = {}
            if self.var_queue():
                for p_id in {pid for _c, _t, pid in items}:
                    mine = [c for c, _t, x in items if x == p_id]
                    k = len(texts) if texts else len(tids.get(p_id) or [])
                    pick.update(zip(((c, p_id) for c in mine), var_plan(len(mine), k)))
            # 💬 javob kutayotganlarga javob — ular yaqinda yozgan, o'qilmagani bor: shu sabab o'tkazilmaydi; faqat orada
            # kimdir javob bergan bo'lsa (oxirgi xabar bizniki) — o'tkaziladi. Bo'lib yuborish yo'q: javob kechikmasin
            # (egasi, 2026-12-22: «javob berish vaqti uzog'i bilan 20 daqiqa»)
            waits = ovr is not None and WAITS in (ovr.get("sts") or {})
            if waits:
                drip_n = 0
            batch_start, batch_sent, errors, dead, first = self.clock(), 0, 0, 0, True
            checked, fresh = self.clock(), {}
            for chat, talk, pid in items:
                if me["stop"]:
                    break
                if not first:
                    if drip_n and batch_sent >= drip_n:
                        until = batch_start + drip_m * 60
                        if until > self.clock():
                            await self._sleep(until - self.clock())
                        batch_start, batch_sent = self.clock(), 0
                    else:
                        await self._sleep(random.uniform(lo, hi))
                    if me["stop"]:
                        break
                if soft and (idle or waits) and self.clock() - checked >= RECHECK:   # orada gaplashib qolganlar — o'tkaziladi
                    fresh = {r["chat"]: r for r in (await self.lists(sess, ovr, extra=False))[0]}
                    checked = self.clock()
                now_row = fresh.get(chat)
                if now_row is not None and now_row.get("gone"):
                    st["gone"] += 1
                    continue
                if waits:
                    if now_row is not None and now_row.get("out") and now_row["unread"] == 0:
                        st["skipped"] += 1                   # orada javob berildi
                        continue
                elif now_row is not None and (now_row["unread"] > 0 or (now_row["at"] > self.clock() - idle * 60 and
                                            now_row["at"] != aud.get("moved_at", {}).get(chat))):
                    st["skipped"] += 1
                    continue
                first = False
                err, held = None, ""
                for again in (False, True):
                    try:
                        # 🎲 har lidga tasodifiy variant; kalit — Push+chat (bitta raqam bir chatga bir marta)
                        vi = pick.get((chat, pid))
                        if texts:
                            await sess.send_text(chat, texts[vi] if vi is not None else random.choice(texts),
                                                 send_key(acc_id, chat, pid))
                        else:
                            await sess.send_template(chat, tids[pid][vi] if vi is not None else random.choice(tids[pid]),
                                                     send_key(acc_id, chat, pid), texts_of[pid])
                        err = None
                    except CrmError as exc:
                        err = exc
                        if not again and exc.status not in DEAD:
                            held = await self._hold(sess, me, st, live)   # CRM'da pauza — tugagach shu lidga qayta
                            if held == "on":
                                continue
                    break
                if held and held != "on":                    # pauza juda uzoq / smena tugadi / to'xtatildi
                    st["why"] = held
                    break
                if err is not None:
                    exc = err
                    st["failed"] += 1
                    st["why"] = str(exc)[:160]
                    if exc.status in DEAD:                   # shu bitta chat — qolganlariga davom
                        dead += 1
                        self.mark_dead(acc_id, chat)
                        log.info("CRM Push %s → %s: rad etdi (%s)", acc_id, chat, exc.status)
                        live()
                        if dead >= DEAD_STOP:
                            st["why"] += f" — {DEAD_STOP} ta ketma-ket, to'xtatildi"
                            break
                        continue
                    errors += 1
                    st["why"] = str(exc)[:160]
                    log.warning("CRM Push %s → %s: %s", acc_id, chat, exc)
                    live()
                    if errors >= MAX_ERRORS:
                        st["why"] += f" — {MAX_ERRORS} ta ketma-ket, to'xtatildi"
                        break
                    continue
                self.db.run("INSERT OR REPLACE INTO crm_push_got(acc_id, chat, push_id, ts, at_before, run_id) "
                            "VALUES(?,?,?,?,?,?)", (acc_id, chat, pid, int(self.clock()), talk, run_id))
                if chain is not None:
                    st["chain"][str(pid)] = st["chain"].get(str(pid), 0) + 1
                st["sent"] += 1
                batch_sent += 1
                errors = dead = 0
                live()
        except CrmError as exc:
            st["why"] = str(exc)[:160]
        except asyncio.CancelledError:
            self._finish(run_id, push, slot, stats, acc_id)
            raise
        except Exception as exc:
            log.exception("CRM Push")
            st["why"] = type(exc).__name__
        return self._finish(run_id, push, slot, stats, acc_id)

    async def _hold(self, sess, me: dict, st: dict, live) -> str:
        """CRM smenasi pauzada (tanaffus) — bu xato emas: Push pauza tugashini kutadi (egasi, 2026-12-22: «ekranda pauza
        turgan bo'lsa — men tanaffusdaman; «Davom etish» bosilsa — tamom»). -> "on": smena yana ishda, qayta urinish;
        "": pauza emas (oddiy xato); boshqa matn — to'xtash sababi."""
        state = await sess.shift()
        if state == "off":
            return "CRM'da smena yo'q (boshlanmagan yoki tugagan) — Push to'xtadi"
        if state != "paused":
            return ""
        st["paused"] = True
        live()
        waited = 0
        try:
            while waited < PAUSE_MAX:
                if me.get("stop"):
                    return "to'xtatildi"
                await self._sleep(PAUSE_POLL)
                waited += PAUSE_POLL
                now = await sess.shift()
                if now == "on":
                    return "on"
                if now == "off":
                    return "CRM'da smena tugadi — Push to'xtadi"
            return f"CRM pauzasi {PAUSE_MAX // 3600} soatdan oshdi — Push to'xtadi"
        finally:
            st["paused"] = False
            live()

    def _finish(self, run_id: int | None, push, slot: str, stats: dict, acc_id: int) -> dict:
        me = self._runs.pop(acc_id, None) or {}
        status = "stopped" if me.get("stop") else "done"
        sent = sum(v["sent"] for v in stats.values())
        failed = sum(v["failed"] for v in stats.values())
        total = sum(v["total"] for v in stats.values())
        res = {"run_id": run_id, "push_id": push["id"], "slot": slot, "status": status, "stats": stats, "acc": acc_id}
        if run_id is None:                                   # 📱 oddiy matn — Push natijalariga yozilmaydi
            return res
        note = {str(a): {k: x for k, x in v.items() if k != "codes"} for a, v in stats.items()}   # lid kodi — yo'q
        self.db.run("UPDATE crm_runs SET finished_ts=?, total=?, sent=?, failed=?, status=?, note=? WHERE id=?",
                    (int(self.clock()), total, sent, failed, status, json.dumps(note, ensure_ascii=False), run_id))
        self.last = self.last_of[acc_id] = res
        return self.last

    def last_run(self, acc_id: int | None = None):
        """🧾 Shu akkauntning oxirgi Push'i (bazadan). Eski yozuvlar (akkauntsiz) — umumiy akkauntniki."""
        acc_id = self.account() if acc_id is None else acc_id
        if acc_id == self.shared():
            return self.db.one("SELECT * FROM crm_runs WHERE acc_id=? OR acc_id IS NULL ORDER BY id DESC LIMIT 1",
                               (acc_id,))
        return self.db.one("SELECT * FROM crm_runs WHERE acc_id=? ORDER BY id DESC LIMIT 1", (acc_id,))
