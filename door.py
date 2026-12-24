"""📱 APK eshigi (egasi, 2026-12-21: «ha bo'lsin bitta ruxsat va ish bajarilsin»; «chalkash va tushunarsiz bo'lib
qolmasin — ideal va xatosiz ishlasin»).

AI yordamchi APK'da yashaydi: egasining so'zini tushunadi, karta ko'rsatadi, egasi bitta ✅ bosadi. CRM orqali
ketadigan hamma narsani (📣 Push, lidlarga oddiy matn, belgilangan vaqtda) shu bot bajaradi — botning barcha
qoidalari bilan (FD, bugungi yangi lid, yaqinda gaplashganlar, 🎲 variantlar, tezlik, har sherikning o'z sozlamasi).
Shunda lidga ikki marta xabar ketmaydi.

* Ulash: ⚙️ → 📱 APK → «🔑 Ulash kodi» — 8 belgili kod, 10 daqiqa, bir marta. Telefon kalit oladi; botda faqat
  kalitning xeshi saqlanadi. Har telefon — kodni olgan sherikniki (CRM akkaunti va sozlamalari — o'shaniki).
* /plan — hech narsa yuborilmaydi, faqat karta: kimga, nechta, nima o'tkazildi. /confirm — o'sha bitta ✅: ish
  bazaga yoziladi va vaqti kelganda o'zi bajariladi (qayta so'ralmaydi). Ro'yxat yuborish paytida qayta tuziladi
  (shu orada javob yozgan lidga ketmaydi). Lid doim FD'dan RD'ga o'tadi, RD'dan FD'ga hech qachon qaytmaydi (egasi).
* Lid yozishmalari o'qilmaydi va AI'ga hech narsa bormaydi: bot faqat chat ID, vaqt, status va lid kodini ko'radi.
  Egasining matni va lid kodlari bazada shifrlangan (crm.seal_text). Push nomlari — faqat CRM'da, telefonga
  ko'rsatish uchun so'ralganda olinadi.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
from collections import deque
from datetime import date, datetime

from aiohttp import web

from . import variants as V
from .context import ACTOR
from .crm import LIST_MAX, NO_PIN, SHIFT_ACTS, CrmError, seal_text, unseal_text
from .crm_push import COLD, MARKS, NOREPLY, REPEAT_MAX, SLOTS, WAITS
from .timeutil import day_start

log = logging.getLogger("door")

API = "/api/v1"
CODE_TTL = 600                     # ulash kodi shuncha soniya amal qiladi
CODE_ABC = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # adashtiradigan belgilarsiz (0/O, 1/I)
CODE_LEN = 8
PLAN_TTL = 600                     # karta ✅ ni shuncha kutadi
MAX_LIMIT = LIST_MAX               # bitta ishda eng ko'pi shuncha lid
MAX_DAYS = 30                      # eng uzog'i — shuncha kun keyinga
RATE_N, RATE_S = 60, 60            # bitta telefon: daqiqada shuncha so'rov
PAIR_FAILS, PAIR_WINDOW = 30, 600  # noto'g'ri kodlar: 10 daqiqada shuncha — ulash biroz to'xtaydi
TICK = 20                          # ⏰ rejalar shuncha soniyada bir tekshiriladi
BUSY_WAIT = 3600                   # vaqti kelganda shu akkauntda boshqa Push ketyapti — shuncha kutadi
MAX_BODY = 64 * 1024
TEXT_MAX = 4000
PERIODS = ("today", "yesterday", "week", "older", "all")
LISTS = ("all", "cold", "noreply_today", "waiting")  # + «status:N»
ACTIONS = ("push", "text", "shift")
# ⏸ smena (egasi, 2026-12-22: «AI'ga "10 daqiqadan keyin yarim soatga pauza ol" yoki "ertalab 9 da smenani boshla"
# deyishim mumkin»): CRM'dagi «Начать смену / Пауза / Продолжить / Закончить» tugmalari bilan bir xil
SHIFT_OPS = ("pause", "resume", "start", "end")
SHIFT_UZ = {"pause": "⏸ CRM'da pauza (tanaffus)", "resume": "▶️ Smenani davom ettirish", "start": "▶️ Smenani boshlash",
            "end": "⏹ Smenani tugatish"}
SHIFT_NOW_UZ = {"on": "▶️ ishda", "paused": "⏸ pauzada", "off": "⏹ smena yo'q"}
PAUSE_MAX_MIN = 12 * 60            # «N daqiqaga pauza» — eng ko'pi
# 📱 AI uchun to'liq imkoniyat (egasi, 2026-12-22: «AI'ga ish buyursam "botda yo'q ekan" demasin; lekin mening
# ekranimda katta menyu bo'lib tugmalar terilib turmasin»). Hammasi faqat shu eshikda; o'zgartiradigan har ish — bitta ✅.
ACTIONS += ("template", "settings", "push_new", "push_current", "push_archive", "push_restore", "dojim")
INSTANT = ("settings", "push_new", "push_current", "push_archive", "push_restore", "dojim")   # darhol, chatga xabarsiz
# Lidga hech narsa yubormaydigan ishlar — POST /do: kartasiz, darhol, «undo» bilan (egasi, 2026-12-22: «boshqa ishlar
# kartasiz bo'lsin»). Lidlarga xabar ketadiganlari — Push, matn, shablon va ⏱ Avto-dojim — doim karta bilan
# (/plan → /confirm; egasi: «lidlarga xabar ketadigan ishlar (Push, matn, shablon, avto-dojim) — karta qolsin»).
CARD = ("push", "text", "template", "dojim")
DIRECT = tuple(a for a in INSTANT + ("shift",) if a not in CARD)
SHIFT_UNDO = {"pause": "resume", "resume": "pause", "start": "end", "end": "start"}
SPEED_UZ = {"slow": "🐢 sekin", "normal": "🚶 o'rtacha", "fast": "🏃 tez"}
DRIP_UZ = {"": "hammasi birdan", "5/5": "5 daqiqada 5 ta", "7/10": "10 daqiqada 7 ta", "8/10": "10 daqiqada 8 ta"}
PERIOD_DAYS = (0, 7, 14, 30, 60)   # 0 — hamma davr
SET_UZ = {"limit": "🔢 Bir martada (soni)", "speed": "⚡ Tezlik", "drip": "⏱ Bo'lib yuborish",
          "idle_minutes": "⏳ Jim turgan (daqiqa)", "repeat_minutes": "🔁 Takror (daqiqa)", "period_days": "🗓 Davr (kun)",
          "range": "🗓 Sana oralig'i", "chain": "⛓ Zanjir", "cold_after": "🧊 Javobsiz (Push soni)",
          "statuses": "🏷 Kimlarga (statuslar)"}
FAR = 1 << 62

PERIOD_UZ = {"today": "bugun yozganlar", "yesterday": "kecha yozganlar", "week": "oxirgi 7 kunda yozganlar",
             "older": "bir haftadan eskilar", "all": "hamma davr"}
KIND_UZ = {"voice": "🎤 ovoz", "round": "⭕ кружок", "video": "🎥 video", "photo": "🖼 rasm", "file": "📄 fayl",
           "text": "✏️ matn"}
STATUS_UZ = {"scheduled": "⏳", "running": "▶️", "done": "✅", "failed": "⚠️", "cancelled": "✖️"}


class Fail(Exception):
    """API xatosi: {"error": {"code", "message"}} — message o'zbekcha, telefon uni o'zgartirmasdan ko'rsatadi."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def fmt_code(code: str) -> str:
    return f"{code[:4]}-{code[4:]}"


class Door:
    def __init__(self, ctx, clock=time.time, sleep=asyncio.sleep):
        self.ctx = ctx
        self.clock, self._sleep = clock, sleep
        self.codes: dict[str, tuple[int, float]] = {}          # kod -> (kim, qachongacha) — faqat xotirada
        self.plans: dict[str, dict] = {}                       # karta -> ish (✅ kutyapti) — faqat xotirada
        self.hits: dict[str, deque] = {}
        self.fails: deque = deque()
        self.active: dict[int, int] = {}                       # akkaunt -> hozir bajarilayotgan ish
        self.locks: dict[int, asyncio.Lock] = {}
        self.tasks: dict[int, asyncio.Task] = {}               # ish -> vazifa
        self.quiet: set[int] = set()                           # /do bilan hozir bajarilgan ishlar — chatga xabarsiz
        self.wake = asyncio.Event()

    @property
    def db(self):
        return self.ctx.db

    @property
    def cp(self):
        return self.ctx.crm_pusher

    # ------------------------------------------------------------ 📱 ulash (bot tomoni)
    def people(self) -> list[int]:
        return self.cp.people()

    def new_code(self, uid: int) -> str:
        now = self.clock()
        self.codes = {c: v for c, v in self.codes.items() if v[1] > now and v[0] != uid}   # bitta odamga — bitta
        code = "".join(secrets.choice(CODE_ABC) for _ in range(CODE_LEN))
        self.codes[code] = (uid, now + CODE_TTL)
        return code

    def code_of(self, uid: int) -> tuple[str, int] | None:
        now = self.clock()
        for c, (u, exp) in self.codes.items():
            if u == uid and exp > now:
                return c, int(exp - now)
        return None

    def devices(self, uid: int | None = None) -> list:
        if uid is None:
            return self.db.all("SELECT * FROM door_devices WHERE revoked=0 ORDER BY created_ts")
        return self.db.all("SELECT * FROM door_devices WHERE revoked=0 AND uid=? ORDER BY created_ts", (uid,))

    def revoke(self, dev_id: str) -> bool:
        return self.db.run("UPDATE door_devices SET revoked=1, token_hash='' WHERE id=? AND revoked=0",
                           (dev_id,)).rowcount > 0

    # ------------------------------------------------------------ ⏰ ishlar (bot tomoni)
    def jobs(self, uid: int, limit: int = 30) -> list:
        return self.db.all("SELECT * FROM door_jobs WHERE uid=? ORDER BY CASE WHEN status IN ('scheduled','running') "
                           "THEN 0 ELSE 1 END, CASE WHEN status IN ('scheduled','running') THEN at_ts ELSE -id END "
                           "LIMIT ?", (uid, limit))

    def pending(self, uid: int) -> int:
        return self.db.scalar("SELECT COUNT(*) FROM door_jobs WHERE uid=? AND status IN ('scheduled','running')",
                              (uid,))

    def spec(self, job) -> dict:
        try:
            return json.loads(unseal_text(job["spec"]) or "{}")
        except Exception:
            return {}

    def cancel(self, uid: int, job_id: int) -> str | None:
        """-> eski holati (None — topilmadi). Boshlanmagan — bekor; ketayotgan — shu lidda to'xtaydi."""
        job = self.db.one("SELECT * FROM door_jobs WHERE id=? AND uid=?", (job_id, uid))
        if job is None:
            return None
        if job["status"] == "scheduled":
            self.db.run("UPDATE door_jobs SET status='cancelled', finished_ts=? WHERE id=? AND status='scheduled'",
                        (int(self.clock()), job_id))
            self.forget(job_id)
        elif job["status"] == "running":
            self.db.run("UPDATE door_jobs SET note='cancel' WHERE id=?", (job_id,))
            for acc, jid in self.active.items():
                if jid == job_id:
                    self.cp.stop(acc)
        return job["status"]

    # ------------------------------------------------------------ vaqt
    def _iso(self, ts: int) -> str:
        return datetime.fromtimestamp(ts, self.ctx.tz).isoformat(timespec="seconds")

    def _at(self, raw) -> int:
        now = int(self.clock())
        if raw in (None, "", "now"):
            return now
        try:
            dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            raise Fail("bad_time", "Vaqt noto'g'ri yozilgan") from None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=self.ctx.tz)
        ts = int(dt.timestamp())
        if ts < now - 120:
            raise Fail("bad_time", "Bu vaqt o'tib ketgan")
        if ts > now + MAX_DAYS * 86400:
            raise Fail("bad_time", f"Eng uzog'i — {MAX_DAYS} kun keyinga")
        return max(ts, now)

    def when_text(self, ts: int, now: int | None = None) -> str:
        now = int(self.clock() if now is None else now)
        if ts <= now + 60:
            return "Hozir"
        dt = datetime.fromtimestamp(ts, self.ctx.tz)
        d0 = day_start(now, self.ctx.tz)
        d = day_start(ts, self.ctx.tz)
        day = "Bugun" if d == d0 else "Ertaga" if d == d0 + 86400 else dt.strftime("%d.%m")
        return f"{day} {dt:%H:%M}"

    def window(self, period: str | None, at_ts: int) -> tuple[int, int] | None:
        """🗓 davr — yuborish kuniga nisbatan («kecha» — yuboriladigan kunning oldingi kuni). None — sozlamadagi davr."""
        if not period:
            return None
        d = day_start(at_ts, self.ctx.tz)
        return {"today": (d, FAR), "yesterday": (d - 86400, d - 1), "week": (d - 6 * 86400, FAR),
                "older": (0, d - 6 * 86400 - 1), "all": (0, FAR)}[period]

    # ------------------------------------------------------------ so'rovdan ishga
    def _rate(self, key: str) -> None:
        now = self.clock()
        q = self.hits.setdefault(key, deque())
        while q and q[0] <= now - RATE_S:
            q.popleft()
        if len(q) >= RATE_N:
            raise Fail("rate", "Juda tez-tez so'rayapsiz — bir daqiqadan keyin qayta urinib ko'ring", 429)
        q.append(now)

    def _clean(self) -> None:
        now = self.clock()
        self.plans = {k: v for k, v in self.plans.items() if v["exp"] > now}
        self.codes = {k: v for k, v in self.codes.items() if v[1] > now}

    def parse(self, b: dict, uid: int) -> dict:
        """/plan so'rovi -> ish (tekshirilgan). Matn — aynan egasi yozgani (AI yozmaydi), o'zgartirilmaydi."""
        if not isinstance(b, dict):
            raise Fail("bad_request", "So'rov noto'g'ri")
        action = b.get("action")
        if action not in ACTIONS:
            raise Fail("bad_request", "Nima qilish kerakligi noma'lum (push, text yoki shift)")
        spec: dict = {"action": action}
        if action == "shift":
            op = b.get("op")
            if op not in SHIFT_OPS:
                raise Fail("bad_request", "Smena bilan nima qilish noma'lum (pause, resume, start yoki end)")
            spec["op"] = op
            minutes = b.get("minutes")
            if minutes is not None:
                if op != "pause":
                    raise Fail("bad_request", "Daqiqalar faqat pauza uchun")
                try:
                    minutes = int(minutes)
                except (TypeError, ValueError):
                    raise Fail("bad_request", "Pauza daqiqasi noto'g'ri") from None
                if not 1 <= minutes <= PAUSE_MAX_MIN:
                    raise Fail("bad_request", f"Pauza 1 daqiqadan {PAUSE_MAX_MIN // 60} soatgacha")
                spec["minutes"] = minutes
            spec["at"] = self._at(b.get("at"))
            spec["limit"] = 0
            return spec
        if action in INSTANT:
            return self._parse_instant(action, b, uid, spec)
        if action == "push":
            try:
                pid = int(b.get("push_no"))
            except (TypeError, ValueError):
                raise Fail("bad_push", "Qaysi Push ekani aytilmagan") from None
            p = self.cp.get(pid)
            if p is None or p["archived"]:
                raise Fail("bad_push", f"{pid}-Push yo'q — 📣 Push → 📚 Push'lar ro'yxatiga qarang")
            if not self.cp.tpl(pid, self.cp.account(uid)):
                raise Fail("bad_push", f"{pid}-Push sizning CRM'ingizda hali yo'q — botda 📣 Push'ni bir marta oching")
            spec["push_id"] = pid
        elif action == "template":
            tid = b.get("template_id")
            if not isinstance(tid, (str, int)) or not str(tid).strip() or len(str(tid)) > 64:
                raise Fail("bad_template", "Qaysi shablon ekani aytilmagan — /templates ro'yxatidan template_id")
            spec["tpl_id"] = str(tid).strip()
        else:
            text = b.get("text")
            if not isinstance(text, str) or not text.strip():
                raise Fail("bad_request", "Yuboriladigan matn yo'q")
            if len(text) > TEXT_MAX:
                raise Fail("bad_request", f"Matn juda uzun — {TEXT_MAX} belgigacha")
            if not V.build(text):
                raise Fail("bad_request", "Matndan birorta ham variant chiqmadi")
            spec["text"] = text
        who = b.get("who") or {}
        if not isinstance(who, dict):
            raise Fail("bad_request", "«Kimga» noto'g'ri")
        codes = who.get("codes")
        if codes:
            if not isinstance(codes, list) or len(codes) > MAX_LIMIT:
                raise Fail("too_many", f"Bir martada {MAX_LIMIT} tagacha lid")
            norm = list(dict.fromkeys(str(c).strip().lstrip("#")[:40] for c in codes if str(c).strip().lstrip("#")))
            if not norm:
                raise Fail("bad_list", "Lid kodlari bo'sh")
            spec["codes"] = norm
        else:
            lists = who.get("lists") or ["all"]
            if not isinstance(lists, list) or not all(isinstance(x, str) for x in lists) or len(lists) > 30:
                raise Fail("bad_list", "Ro'yxat noto'g'ri")
            for key in lists:
                if key not in LISTS and not (key.startswith("status:") and len(key) > 7):
                    raise Fail("bad_list", f"Bunday ro'yxat yo'q: {key[:40]}")
            spec["lists"] = list(dict.fromkeys(lists))
            period = who.get("period")
            if period is not None and period not in PERIODS:
                raise Fail("bad_list", "Davr noto'g'ri")
            spec["period"] = period
        limit = b.get("limit")
        if limit is not None:
            try:
                limit = int(limit)
            except (TypeError, ValueError):
                raise Fail("bad_request", "Soni noto'g'ri") from None
            if limit > MAX_LIMIT:
                raise Fail("too_many", f"Bir martada {MAX_LIMIT} tagacha lid — ko'pi bo'lmaydi")
            if limit < 1:
                raise Fail("bad_request", "Soni kamida 1")
        else:
            limit = min(self.cp.limit() or MAX_LIMIT, MAX_LIMIT)    # 🔢 sherikning o'z «Soni»
        spec["limit"] = len(spec["codes"]) if "codes" in spec else limit
        spec["at"] = self._at(b.get("at"))
        slot = b.get("slot")                                 # Push turi: 🌅 / ☀️ / 🌙 / 💤 (botdagi tugmalar bilan bir xil)
        if slot is not None:
            if slot not in SLOTS:
                raise Fail("bad_request", "Push turi noto'g'ri: " + " | ".join(SLOTS))
            spec["slot"] = slot
        speed = b.get("speed")                               # ▶️ Start: 🐢 ehtiyot (egasi, 2026-12-25)
        if speed is not None:
            if speed not in SPEED_UZ:
                raise Fail("bad_request", "Tezlik noto'g'ri: " + " | ".join(SPEED_UZ))
            spec["speed"] = speed
        if b.get("forget"):                                  # ▶️ Start: yuborilgach matn unutiladi (egasi, 2026-12-25)
            spec["forget"] = True
        return spec

    def ovr(self, spec: dict, sts: dict | None, job_id: int = 0) -> dict:
        """crm_push uchun: ro'yxatlar, davr, soni, aniq lidlar, Push yoki matn."""
        o: dict = {"limit": spec["limit"], "job": job_id}
        if spec.get("slot"):
            o["slot"] = spec["slot"]
        if spec.get("speed"):
            o["speed"] = spec["speed"]
        if spec.get("codes"):
            o["codes"] = set(spec["codes"])
            o["sts"] = {}
        else:
            o["sts"] = sts if sts is not None else {}
            win = self.window(spec.get("period"), spec["at"])
            if win is not None:
                o["lo"], o["hi"] = win
        if spec["action"] == "push":
            o["push_id"] = spec["push_id"]
        elif spec["action"] == "template":
            o["tpl"] = spec["tpl"]
        else:
            o["text"] = V.build(spec["text"])
        return o

    async def _statuses(self, sess, lists: list[str]) -> dict:
        """«status:N» -> {N: nomi}; CRM'da yo'q status — xato. «cold» — 🧊 javob bermaganlar, «noreply_today» — bugun
        Push olib javob bermaganlar (egasi, 2026-12-21: «AI'ga "bugun Push olib javob bermaganlarga shu xabarni yubor"
        desam, bajarsin»)."""
        want = [k[7:] for k in lists if k.startswith("status:")]
        out: dict = {}
        if want:
            names = dict(await sess.statuses())
            for v in want:
                if v not in names:
                    raise Fail("bad_list", f"CRM'da bunday status yo'q: {v[:40]}")
                out[v] = names[v]
        if "cold" in lists:
            out[COLD] = "🧊"
        if "noreply_today" in lists:
            out[NOREPLY] = "📭"
        if "waiting" in lists:
            out[WAITS] = "💬"
        return out

    def _session(self, uid: int):
        cp = self.cp
        if not self.db.get("crm_bot") or self.ctx.crm is None:
            raise Fail("no_crm", "CRM ulanmagan: botda ⚙️ → 🔗 CRM", 409)
        if cp.unset(uid):
            raise Fail("no_crm", "Sizning CRM akkauntingiz tanlanmagan: botda ⚙️ → 🔗 CRM → 📲 Akkaunt", 409)
        acc = cp.account(uid)
        if self.ctx.crm.client_of(acc) is None:
            raise Fail("no_crm", "CRM akkaunti botga ulanmagan: botda ⚙️ → 📲 Akkauntlar", 409)
        return acc, self.ctx.crm.session(acc)

    async def plan(self, uid: int, device: str, b: dict) -> dict:
        self._clean()
        spec = self.parse(b, uid)
        acc, sess = self._session(uid)
        if spec["action"] == "shift":
            return await self._plan_shift(uid, device, spec, sess)
        if spec["action"] in INSTANT:
            return await self._plan_instant(uid, device, spec, sess)
        tok = NO_PIN.set(True)                               # karta PIN kutib qolmasin
        try:
            if spec["action"] == "template":                 # 📎 CRM katalogidan (nomi faqat kartada, saqlanmaydi)
                spec["tpl"], spec["_title"] = await self._find_tpl(sess, spec["tpl_id"])
            sts = None if spec.get("codes") else await self._statuses(sess, spec["lists"])
            o = self.ovr(spec, sts)
            aud = await self.cp._audience(sess, acc, "apk", spec.get("push_id", 0), o)
        except CrmError as exc:
            if await sess.shift() == "paused":
                raise Fail("shift_paused", "Siz CRM'da pauzadasiz (tanaffus) — avval smenani davom ettiring, keyin "
                                           "Push ketadi", 409) from None
            raise Fail("no_crm", f"CRM javob bermadi: {str(exc)[:120]}", 502) from None
        finally:
            NO_PIN.reset(tok)
        spec["sts"] = sts or {}
        now = int(self.clock())
        later = spec["at"] > now + 60
        st = aud["stat"]
        skipped = {"fd": st["fd"], "new_today": st["new"],
                   "recent": st["busy"] + st["repeated"],
                   "waiting": st["waiting"], "gone": st["gone"] + st["refused"],
                   "got_before": st["got_before"] + st["done"], "cold": st["cold"] + st["warm"],
                   "period": st["window"], "missing": st["missing"], "replied": st.get("replied", 0),
                   "not_pushed_today": st.get("unpushed", 0), "not_waiting": st.get("not_waiting", 0),
                   "banned_status": st.get("banned", 0)}
        plan_id = secrets.token_urlsafe(12)
        self.plans[plan_id] = {"uid": uid, "device": device, "spec": spec, "exp": self.clock() + PLAN_TTL}
        lines = self.card_lines(spec, len(aud["items"]), aud["pool"], skipped, later)
        return {"plan_id": plan_id, "expires_in": PLAN_TTL,
                "card": {"count": len(aud["items"]), "codes": [c for c in aud.get("codes", []) if c],
                         "skipped": skipped, "when": self._iso(spec["at"]), "rebuilt_at_send": later,
                         "lines": lines}}

    async def _plan_shift(self, uid: int, device: str, spec: dict, sess) -> dict:
        """⏸ smena kartasi: nima, qachon, CRM'da hozir qanday. Lidlar va yozishmalar o'qilmaydi."""
        tok = NO_PIN.set(True)
        try:
            now_state = await sess.shift()
        finally:
            NO_PIN.reset(tok)
        later = spec["at"] > int(self.clock()) + 60
        lines = [f"🕘 {self.when_text(spec['at'])}", self.what_text(spec)]
        if now_state:
            lines.append("CRM'da hozir: " + SHIFT_NOW_UZ[now_state])
        plan_id = secrets.token_urlsafe(12)
        self.plans[plan_id] = {"uid": uid, "device": device, "spec": spec, "exp": self.clock() + PLAN_TTL}
        return {"plan_id": plan_id, "expires_in": PLAN_TTL,
                "card": {"count": 0, "codes": [], "skipped": {}, "when": self._iso(spec["at"]),
                         "rebuilt_at_send": later, "shift_now": now_state or None, "lines": lines}}

    def what_text(self, spec: dict) -> str:
        if spec["action"] == "shift":
            out = SHIFT_UZ[spec["op"]]
            if spec.get("minutes"):
                m = spec["minutes"]
                back = datetime.fromtimestamp(spec["at"] + m * 60, self.ctx.tz).strftime("%H:%M")
                dur = f"{m // 60} soat" + (f" {m % 60} daqiqa" if m % 60 else "") if m >= 60 else f"{m} daqiqa"
                out += f" — {dur}ga, {back} da o'zi davom etadi"
            return out
        if spec["action"] == "template":
            t = spec.get("tpl") or {}
            return "📎 Shablon · " + KIND_UZ.get(t.get("kind", ""), t.get("kind", "")) + \
                (f" «{spec['_title']}»" if spec.get("_title") else "")
        if spec["action"] == "push":
            p = self.cp.get(spec["push_id"])
            kind = KIND_UZ.get(p["kind"], p["kind"]) if p is not None else ""
            n = self.cp.nvars(p) if p is not None else 1
            return f"📣 {spec['push_id']}-Push · {kind}" + (f" · 🎲 {n} variant" if n > 1 else "")
        n = len(V.build(spec["text"]))
        return "✏️ Matn" + (f" · 🎲 {n} variant (har lidga tasodifiy biri)" if n > 1 else "")

    def who_text(self, spec: dict) -> str:
        if spec.get("codes"):
            return "👤 Lidlar: " + ", ".join(spec["codes"][:10]) + (f" va yana {len(spec['codes']) - 10} ta"
                                                                     if len(spec["codes"]) > 10 else "")
        sts = spec.get("sts") or {}
        names = [n for k, n in sts.items() if k not in MARKS]
        parts = ["🏷 " + ", ".join(names) if names else "👥 Hamma lidlar"]
        if COLD in sts:
            parts.append("🧊 faqat javob bermaganlar")
        if NOREPLY in sts:
            parts.append("📭 faqat bugun Push olib javob bermaganlar")
        if WAITS in sts:
            parts.append("💬 faqat javob kutayotganlar (CRM «Ждут ответа»)")
        per = spec.get("period")
        if per:
            win = self.window(per, spec["at"])
            label = PERIOD_UZ[per]
            if per == "yesterday":
                label += f" ({datetime.fromtimestamp(win[0], self.ctx.tz):%d.%m})"
            parts.append(label)
        elif NOREPLY not in sts and WAITS not in sts:
            parts.append("🗓 davr — Push sozlamangizdagidek")
        return " · ".join(parts)

    def card_lines(self, spec: dict, count: int, pool: int, skipped: dict, later: bool) -> list[str]:
        lines = [f"🕘 {self.when_text(spec['at'])}", self.what_text(spec), self.who_text(spec)]
        lines.append(f"Hozir mos: {count} ta lid" + (f" (yana {pool - count} tasi keyingi safar)" if pool > count else ""))
        sk = [f"{label} {skipped[k]}" for k, label in (("fd", "FD'da"), ("new_today", "bugungi yangi"),
                                                        ("recent", "yaqinda gaplashgan"), ("waiting", "javob kutyapti"),
                                                        ("gone", "chatni o'chirgan"), ("got_before", "oldin olgan"),
                                                        ("cold", "🧊"), ("period", "davrdan tashqari"),
                                                        ("replied", "Push'dan keyin yozishgan"),
                                                        ("not_pushed_today", "bugun Push olmagan"),
                                                        ("not_waiting", "javob kutmayapti"),
                                                        ("banned_status", "Хайрол/Клоун/Мариновка"))
              if skipped.get(k)]
        if sk:
            lines.append("O'tkaziladi: " + " · ".join(sk))
        if skipped.get("missing"):
            lines.append(f"⚠️ CRM'da topilmadi: {skipped['missing']} ta kod")
        if later:
            lines.append(f"Ro'yxat {datetime.fromtimestamp(spec['at'], self.ctx.tz):%H:%M} da qayta tuziladi")
        return lines

    def confirm(self, uid: int, device: str, plan_id: str) -> dict:
        """O'sha bitta ✅: ish bazaga yoziladi va vaqti kelganda o'zi bajariladi."""
        self._clean()
        p = self.plans.get(str(plan_id or ""))
        if p is None or p["uid"] != uid or p["device"] != device:
            raise Fail("expired_plan", "Karta eskirdi — buyruqni qaytadan bering", 410)
        self.plans.pop(plan_id, None)
        spec = p["spec"]
        if spec["action"] in INSTANT:                        # darhol — ish ro'yxatiga ham, chatga ham yozilmaydi
            return self._apply_now(uid, spec)
        now = int(self.clock())
        body = {k: spec[k] for k in ("action", "push_id", "text", "codes", "lists", "sts", "period", "limit", "at",
                                     "op", "minutes", "tpl", "slot", "speed", "forget") if k in spec}
        job_id = int(self.db.run(
            "INSERT INTO door_jobs(uid, device, action, push_id, spec, at_ts, created_ts) VALUES(?,?,?,?,?,?,?)",
            (uid, device, spec["action"], spec.get("push_id", 0), seal_text(json.dumps(body, ensure_ascii=False)),
             spec["at"], now)).lastrowid)
        self.wake.set()
        return {"job_id": str(job_id), "status": "running" if spec["at"] <= now + 1 else "scheduled"}

    def job_json(self, job) -> dict:
        res = {"job_id": str(job["id"]), "action": job["action"], "push_no": job["push_id"] or None,
               **({"op": self.spec(job).get("op"), "minutes": self.spec(job).get("minutes")}
                  if job["action"] == "shift" else {}),
               "when": self._iso(job["at_ts"]), "status": job["status"],
               "result": {"sent": job["sent"], "skipped": job["skipped"], "errors": job["errors"]},
               "note": "" if job["note"] == "cancel" else job["note"]}
        return res

    def stats(self, uid: int, day: str | None) -> dict:
        if day:
            try:
                d = date.fromisoformat(day)
            except ValueError:
                raise Fail("bad_request", "Kun noto'g'ri (YYYY-MM-DD)") from None
            d0 = int(datetime(d.year, d.month, d.day, tzinfo=self.ctx.tz).timestamp())
        else:
            d0 = day_start(self.clock(), self.ctx.tz)
        d1 = d0 + 86400
        acc = self.cp.account(uid)
        runs = self.db.one("SELECT COUNT(*) n, COALESCE(SUM(sent), 0) s FROM crm_runs WHERE acc_id=? AND "
                           "started_ts>=? AND started_ts<?", (acc, d0, d1))
        text = self.db.scalar("SELECT COALESCE(SUM(sent), 0) FROM door_jobs WHERE uid=? AND action='text' AND "
                              "started_ts>=? AND started_ts<?", (uid, d0, d1))
        seen = self.db.scalar("SELECT COUNT(*) FROM dojim_chats WHERE acc_id=? AND t0>=? AND t0<?", (acc, d0, d1))
        sent = self.db.scalar("SELECT COUNT(*) FROM dojim_chats WHERE acc_id=? AND sent1>=? AND sent1<?",
                              (acc, d0, d1)) + self.db.scalar(
            "SELECT COUNT(*) FROM dojim_chats WHERE acc_id=? AND sent2>=? AND sent2<?", (acc, d0, d1))
        return {"push": {"runs": runs["n"], "sent": runs["s"]}, "text": {"sent": text},
                "dojim": {"seen": seen, "sent": sent}}

    async def catalog(self, uid: int) -> dict:
        from .panel_crm import push_name, push_names
        cp = self.cp
        acc, sess = self._session(uid)
        tok = NO_PIN.set(True)
        try:
            try:
                await push_names(self.ctx)                   # nomlar — CRM'dan, xotirada (bazaga yozilmaydi)
            except Exception:
                pass
            try:
                sts = await sess.statuses()
            except CrmError as exc:
                raise Fail("no_crm", f"CRM javob bermadi: {str(exc)[:120]}", 502) from None
        finally:
            NO_PIN.reset(tok)
        pushes = []
        for p in cp.pushes()[::-1]:
            if not cp.tpl(p["id"], acc):
                continue
            name = re.sub(r" · \d+/\d+$", "", push_name(self.ctx, p) or "")   # 🎲 «… · 1/3» — raqamisiz
            pushes.append({"no": p["id"], "kind": p["kind"], "variants": cp.nvars(p), "title": name})
        lists = [{"key": "all", "title": "Hamma lidlar"}, {"key": "cold", "title": "🧊 Javob bermaganlar"},
                 {"key": "noreply_today", "title": "📭 Bugun Push olib javob bermaganlar"},
                 {"key": "waiting", "title": "💬 Javob kutayotganlar (CRM «Ждут ответа»)"}]
        lists += [{"key": f"status:{v}", "title": n} for v, n in sts if v]
        return {"pushes": pushes, "lists": lists, "periods": list(PERIODS),
                "soni": min(cp.limit() or MAX_LIMIT, MAX_LIMIT)}

    def me(self, uid: int) -> dict:
        from .panel_crm import _accounts, _ready
        from .ui import Req
        r = Req(uid=uid, chat_id=uid, level="full", lang="uz")
        need = _ready(self.ctx, r)
        acc = self.cp.account(uid)
        name = next((n.removeprefix("📲 ") for a, n, _o in _accounts(self.ctx, r) if a == acc), "")
        out = {"name": name, "crm": {"ok": need is None, "account": name},
               "soni": min(self.cp.limit() or MAX_LIMIT, MAX_LIMIT)}
        if need:
            out["crm"]["message"] = need.removeprefix("⚠️ ")
        return out

    # ------------------------------------------------------------ 📱 AI uchun qo'shimcha (egasi, 2026-12-22)
    async def _find_tpl(self, sess, tid: str) -> tuple[dict, str]:
        """📎 CRM katalogidan shablon -> ({id, kind, texts}, nomi). Nomi faqat kartaga — bazaga yozilmaydi."""
        items, _f = await sess.catalog()
        t = next((x for x in items if x["id"] == tid), None)
        if t is None:
            raise Fail("bad_template", "CRM'da bunday shablon yo'q — /templates ro'yxatiga qarang")
        texts = (t["kind"] != "voice" and bool((t["ru"] or t["uz"]).strip())) or bool(t.get("ptexts"))
        return {"id": t["id"], "kind": t["kind"], "texts": bool(texts)}, t["title"]

    def _push_of(self, b: dict):
        try:
            pid = int(b.get("push_no"))
        except (TypeError, ValueError):
            raise Fail("bad_push", "Qaysi Push ekani aytilmagan") from None
        p = self.cp.get(pid)
        if p is None or p["archived"]:
            raise Fail("bad_push", f"{pid}-Push yo'q — /catalog ro'yxatiga qarang")
        return p

    def _parse_instant(self, action: str, b: dict, uid: int, spec: dict) -> dict:
        """✅ bosilganda darhol bajariladigan ishlar: sozlamalar, ➕ Push, hozirgi Push, 🗄, ⏱ qoidani yoqish/o'chirish."""
        spec["at"] = int(self.clock())
        spec["limit"] = 0
        if action == "settings":
            raw = b.get("set")
            if not isinstance(raw, dict) or not raw:
                raise Fail("bad_request", "Qaysi sozlama o'zgarishi aytilmagan («set»)")
            out: dict = {}
            for k, v in raw.items():
                if k not in SET_UZ:
                    raise Fail("bad_request", f"Bunday sozlama yo'q: {str(k)[:40]}")
                out[k] = self._set_value(k, v)
            spec["set"] = out
        elif action == "push_new":
            text = b.get("text")
            if not isinstance(text, str) or not text.strip():
                raise Fail("bad_request", "Push matni yo'q")
            if len(text) > TEXT_MAX:
                raise Fail("bad_request", f"Matn juda uzun — {TEXT_MAX} belgigacha")
            if not V.build(text):
                raise Fail("bad_request", "Matndan birorta ham variant chiqmadi")
            spec["text"] = text
        elif action in ("push_current", "push_archive"):
            spec["push_id"] = self._push_of(b)["id"]
        elif action == "push_restore":
            try:
                p = self.cp.get(int(b.get("push_no")))
            except (TypeError, ValueError):
                p = None
            if p is None or not p["archived"]:
                raise Fail("bad_push", "Bu Push ro'yxatdan olinmagan yoki yo'q")
            spec["push_id"] = p["id"]
        elif action == "dojim":
            try:
                rid = int(b.get("rule_id"))
            except (TypeError, ValueError):
                raise Fail("bad_request", "Qaysi ⏱ qoida ekani aytilmagan («rule_id»)") from None
            if not isinstance(b.get("on"), bool):
                raise Fail("bad_request", "«on» — true (yoqish) yoki false (o'chirish)")
            row = self.db.one("SELECT id FROM dojim_rules WHERE id=? AND acc_id=?", (rid, self.cp.account(uid)))
            if row is None:
                raise Fail("not_found", "Bunday ⏱ Avto-dojim qoidasi yo'q — /state ro'yxatiga qarang", 404)
            spec["rule_id"], spec["on"] = rid, b["on"]
        return spec

    @staticmethod
    def _int(v, lo: int, hi: int, what: str) -> int:
        if isinstance(v, bool):
            raise Fail("bad_request", f"{what}: son kerak")
        try:
            n = int(v)
        except (TypeError, ValueError):
            raise Fail("bad_request", f"{what}: son kerak") from None
        if not lo <= n <= hi:
            raise Fail("bad_request", f"{what}: {lo} dan {hi} gacha")
        return n

    def _set_value(self, k: str, v):
        if k == "limit":
            return self._int(v, 0, 5000, "Soni")
        if k == "speed":
            if v not in SPEED_UZ:
                raise Fail("bad_request", "Tezlik: slow, normal yoki fast")
            return v
        if k == "drip":
            v = "" if v in (None, 0, "0") else v
            if v not in DRIP_UZ:
                raise Fail("bad_request", "Bo'lib yuborish: \"\" (birdan), \"5/5\", \"7/10\" yoki \"8/10\"")
            return v
        if k == "idle_minutes":
            return self._int(v, 0, 7 * 24 * 60, "Jim turgan")
        if k == "repeat_minutes":
            return self._int(v, 0, REPEAT_MAX, "Takror")
        if k == "period_days":
            n = self._int(v, 0, 60, "Davr")
            if n not in PERIOD_DAYS:
                raise Fail("bad_request", "Davr: 0 (hammasi), 7, 14, 30 yoki 60 kun")
            return n
        if k == "range":
            if not isinstance(v, dict):
                raise Fail("bad_request", "Sana oralig'i: {\"from\": \"2026-12-01\", \"to\": \"2026-12-20\"}")
            try:
                a = date.fromisoformat(str(v.get("from")))
                b = date.fromisoformat(str(v["to"])) if v.get("to") else None
            except (ValueError, TypeError):
                raise Fail("bad_request", "Sana noto'g'ri — YYYY-MM-DD") from None
            if b is not None and b < a:
                raise Fail("bad_request", "Sana oralig'i teskari")
            return {"from": a.isoformat(), "to": b.isoformat() if b else ""}
        if k == "chain":
            if not isinstance(v, bool):
                raise Fail("bad_request", "Zanjir: true yoki false")
            return v
        if k == "cold_after":
            return self._int(v, 1, 20, "Javobsiz")
        # statuses
        if not isinstance(v, list) or len(v) > 30 or not all(isinstance(x, str) for x in v):
            raise Fail("bad_request", "Statuslar — ro'yxat: [\"all\"], [\"cold\"], [\"status:N\", ...]")
        for x in v:
            if x not in LISTS and not (x.startswith("status:") and len(x) > 7):
                raise Fail("bad_list", f"Bunday ro'yxat yo'q: {x[:40]}")
        return list(dict.fromkeys(v))

    def settings_now(self) -> dict:
        """Hozirgi Push sozlamalari (shu sherikniki) — botdagi ⚙️ Push sozlamalari bilan bir xil."""
        cp, pf = self.cp, self.cp.prefs
        sts = cp.statuses()
        keys = {COLD: "cold", NOREPLY: "noreply_today", WAITS: "waiting"}
        return {"limit": cp.limit(), "speed": pf.get("push_speed") if pf.get("push_speed") in SPEED_UZ else "normal",
                "drip": pf.get("push_drip") or "", "idle_minutes": max(0, pf.get_int("push_idle_minutes")),
                "repeat_minutes": cp.repeat_minutes(), "period_days": pf.get_int("push_days"),
                "range": ({"from": pf.get("push_range_from"), "to": pf.get("push_range_to") or ""}
                          if pf.get("push_range_from") else None),
                "chain": cp.chain_on(), "cold_after": cp.cold_after(),
                "statuses": [{"key": keys.get(v, f"status:{v}"), "title": n} for v, n in sts.items()]}

    def _set_text(self, k: str, v) -> str:
        if k == "limit":
            return "hammasiga" if not v else f"{v} ta"
        if k == "speed":
            return SPEED_UZ.get(v, v)
        if k == "drip":
            return DRIP_UZ.get(v, v)
        if k in ("idle_minutes", "repeat_minutes"):
            return "cheklovsiz" if not v and k == "repeat_minutes" else f"{v} daqiqa"
        if k == "period_days":
            return "hamma davr" if not v else f"{v} kun"
        if k == "range":
            return "—" if not v else f"{v['from']} — {v['to'] or 'bugungacha'}"
        if k == "chain":
            return "✅ yoqilgan" if v else "o'chiq"
        if k == "cold_after":
            return f"{v} ta Push"
        names = [x["title"] if isinstance(x, dict) else str(x) for x in (v or [])]
        return ", ".join(names) if names else "hamma lidlar"

    async def _plan_instant(self, uid: int, device: str, spec: dict, sess) -> dict:
        a = spec["action"]
        cp = self.cp
        lines: list[str] = []
        if a == "settings":
            now = self.settings_now()
            if "statuses" in spec["set"]:
                keys = spec["set"]["statuses"]
                tok = NO_PIN.set(True)
                try:
                    d = {} if keys in ([], ["all"]) else await self._statuses(sess, [k for k in keys if k != "all"])
                except CrmError as exc:
                    raise Fail("no_crm", f"CRM javob bermadi: {str(exc)[:120]}", 502) from None
                finally:
                    NO_PIN.reset(tok)
                spec["set"]["statuses"] = d
            lines.append("⚙️ Push sozlamasi o'zgaradi (faqat sizniki):")
            for k, v in spec["set"].items():
                new = [{"title": n} for n in v.values()] if k == "statuses" else v
                lines.append(f"{SET_UZ[k]}: {self._set_text(k, now.get(k))} → <b>{self._set_text(k, new)}</b>")
        elif a == "push_new":
            texts = V.build(spec["text"])
            nid = (self.db.scalar("SELECT COALESCE(MAX(id), 0) FROM crm_pushes") or 0) + 1
            lines.append(f"➕ Yangi Push №{nid} (✏️ matn) — CRM'ga qo'shiladi, nomini bot o'zi beradi")
            lines.append(f"🎲 {len(texts)} xil matn — har lidga tasodifiy biri" if len(texts) > 1 else
                         "✏️ Bitta matn — hamma lidga bir xil")
            lines += [f"{k}) {t[:140]}{'…' if len(t) > 140 else ''}" for k, t in enumerate(texts[:3], 1)]
            lines.append("⛓ Zanjirning oxiriga qo'shiladi" if cp.chain_on() else "📚 Hozirgi Push bo'ladi")
        elif a == "push_current":
            cur = cp.current()
            lines.append(f"📚 Hozirgi Push: {('№' + str(cur['id'])) if cur is not None else '—'} → "
                         f"<b>№{spec['push_id']}</b>")
            if cp.chain_on():
                lines.append("⚠️ ⛓ Zanjir yoqilgan — har lid navbatdagisini oladi; hozirgi Push zanjir o'chsa ishlaydi")
        elif a == "push_archive":
            lines.append(f"🗄 №{spec['push_id']} ro'yxatdan olinadi (CRM'dagi shabloni qoladi, olganlar soni saqlanadi)")
        elif a == "push_restore":
            lines.append(f"📚 №{spec['push_id']} ro'yxatga qaytadi")
        elif a == "dojim":
            row = self.db.one("SELECT trig, off FROM dojim_rules WHERE id=?", (spec["rule_id"],))
            trig = (row["trig"] or "").split("\n")[0][:60] if row is not None else ""
            lines.append(f"⏱ Avto-dojim qoidasi №{spec['rule_id']} «{trig}»: "
                         + ("<b>yoqiladi</b>" if spec["on"] else "<b>o'chiriladi</b>")
                         + (" (hozir ham shunday)" if row is not None and bool(row["off"]) != spec["on"] else ""))
        lines = [re.sub(r"</?b>", "", x) for x in lines]   # karta — oddiy matn (boshqa kartalar kabi)
        plan_id = secrets.token_urlsafe(12)
        self.plans[plan_id] = {"uid": uid, "device": device, "spec": spec, "exp": self.clock() + PLAN_TTL}
        return {"plan_id": plan_id, "expires_in": PLAN_TTL,
                "card": {"count": 0, "codes": [], "skipped": {}, "when": self._iso(spec["at"]), "rebuilt_at_send": False,
                         "instant": True, "lines": lines}}

    def _apply_now(self, uid: int, spec: dict) -> dict:
        a, cp, pf = spec["action"], self.cp, self.cp.prefs
        res: dict = {}
        if a == "settings":
            st = spec["set"]
            m = {"limit": "push_limit", "idle_minutes": "push_idle_minutes", "repeat_minutes": "push_repeat_minutes",
                 "cold_after": "crm_cold_after", "speed": "push_speed", "drip": "push_drip"}
            for k, v in st.items():
                if k in m:
                    pf.set(m[k], str(v))
                elif k == "period_days":
                    pf.set("push_range_from", "")
                    pf.set("push_range_to", "")
                    pf.set("push_days", str(v))
                elif k == "range":
                    pf.set("push_range_from", v["from"])
                    pf.set("push_range_to", v["to"])
                    pf.set("push_days", "0")
                elif k == "chain":
                    pf.set("crm_chain", "1" if v else "0")
                elif k == "statuses":
                    cp.set_statuses(v)
            res["settings"] = self.settings_now()
        elif a == "push_new":
            from .panel_crm import start_push
            from .context import user_lang
            pid = start_push(self.ctx, uid, uid, user_lang(self.db, uid),
                             {"kind": "text", "text": spec["text"], "data": b"", "mime": "", "name": ""})
            res["push_no"] = pid
            res["message"] = "CRM'ga qo'shilmoqda — bir necha soniyada tayyor (/catalog'da ko'rinadi)"
        elif a == "push_current":
            cp.set_current(spec["push_id"])
            res["push_no"] = spec["push_id"]
        elif a == "push_archive":
            cp.archive(spec["push_id"])
            res["push_no"] = spec["push_id"]
        elif a == "push_restore":
            self.db.run("UPDATE crm_pushes SET archived=0 WHERE id=?", (spec["push_id"],))
            res["push_no"] = spec["push_id"]
        elif a == "dojim":
            self.db.run("UPDATE dojim_rules SET off=? WHERE id=? AND acc_id=?",
                        (0 if spec["on"] else 1, spec["rule_id"], cp.account(uid)))
            res["rule_id"], res["on"] = spec["rule_id"], spec["on"]
        log.info("📱 AI: %s bajarildi", a)
        return {"job_id": None, "status": "done", "result": res}

    async def do(self, uid: int, device: str, b: dict) -> dict:
        """Lidga hech narsa yubormaydigan ish — so'ramasdan darhol. -> natija, nima qilingani («lines») va «undo» —
        orqaga qaytarish uchun xuddi shu /do ga yuboriladigan so'rov (yoki {"cancel_job": id})."""
        if not isinstance(b, dict) or b.get("action") not in DIRECT:
            raise Fail("need_confirm", "Bu ish lidlarga xabar yuboradi — avval egasiga karta ko'rsating, ✅ bossa "
                       "bajariladi (/plan → /confirm)", 409)
        a, cp = b["action"], self.cp
        before = self.settings_now() if a == "settings" else None
        cur = cp.current()
        plan = await self.plan(uid, device, b)
        spec = self.plans[plan["plan_id"]]["spec"]
        res = self.confirm(uid, device, plan["plan_id"])
        if a == "shift" and res.get("status") == "running":   # hozir — natija shu javobda (chatga xabar yo'q)
            jid = int(res["job_id"])
            self.quiet.add(jid)
            await self.execute(jid)
            job = self.db.one("SELECT status, note FROM door_jobs WHERE id=?", (jid,))
            res = {**res, "status": job["status"], "note": job["note"]}
            if job["status"] != "done":
                return {**res, "lines": plan["card"]["lines"], "undo": None}
        undo = None
        if a == "settings":
            back = {}
            for k in spec["set"]:
                if k == "statuses":
                    back[k] = [x["key"] for x in before["statuses"]] or ["all"]
                elif k == "range":
                    back["period_days"] = before["period_days"] if before["period_days"] in PERIOD_DAYS else 0
                    if before["range"]:
                        back.pop("period_days")
                        back["range"] = before["range"]
                else:
                    back[k] = before[k]
            undo = {"action": "settings", "set": back}
        elif a == "shift":
            undo = ({"cancel_job": res["job_id"]} if res.get("status") == "scheduled" else
                    {"action": "shift", "op": SHIFT_UNDO[spec["op"]]})
        elif a == "push_current" and cur is not None and cur["id"] != spec["push_id"]:
            undo = {"action": "push_current", "push_no": cur["id"]}
        elif a in ("push_archive", "push_new"):
            undo = {"action": "push_restore" if a == "push_archive" else "push_archive",
                    "push_no": res["result"]["push_no"]}
        elif a == "push_restore":
            undo = {"action": "push_archive", "push_no": spec["push_id"]}
        return {**res, "lines": plan["card"]["lines"], "undo": undo}

    async def state(self, uid: int) -> dict:
        """Hozir nima bo'lyapti: smena, ketayotgan Push, hozirgi Push, sozlamalar, 🩺, ⏱ qoidalar, ⏰ rejalar.
        Lid yozishmalari o'qilmaydi."""
        cp = self.cp
        acc = cp.account(uid)
        cur = cp.current()
        out: dict = {"shift": None, "running": None, "current_push": cur["id"] if cur is not None else None,
                     "settings": self.settings_now(), "jobs_pending": self.pending(uid), "watch": None, "dojim": []}
        run = cp._runs.get(acc)
        if run is not None:
            out["running"] = {"progress": run.get("progress", ""), "job_id": str(self.active[acc])
                              if acc in self.active else None}
        if self.db.get("crm_bot") and self.ctx.crm is not None and not cp.unset(uid) \
                and self.ctx.crm.client_of(acc) is not None:
            tok = NO_PIN.set(True)
            try:
                out["shift"] = await asyncio.wait_for(self.ctx.crm.session(acc).shift(), 20) or None
            except Exception:
                pass
            finally:
                NO_PIN.reset(tok)
        w = getattr(getattr(self.ctx, "crm_watch", None), "last", None)
        if w is not None:
            out["watch"] = {"when": self._iso(w["ts"]), "ok": w["ok"], "note": w.get("note") or "",
                            "problems": [u for _k, u, _r in w.get("problems") or []]}
        for r in self.db.all("SELECT id, trig, d1_lo, d1_hi, tpl_kind, text2, d2, off FROM dojim_rules "
                             "WHERE acc_id=? ORDER BY id", (acc,)):
            out["dojim"].append({"rule_id": r["id"], "on": not r["off"], "trigger": r["trig"] or "",
                                 "wait_minutes": [r["d1_lo"], r["d1_hi"]], "template_kind": r["tpl_kind"] or "",
                                 "second_text": bool(r["text2"]), "second_after_minutes": r["d2"]})
        return out

    async def leads(self, uid: int) -> dict:
        """🔄 Lidlar — botdagi «🔄 Lidlar» bilan bir xil hisob. Faqat sonlar va lid kodlari, ism va yozishma yo'q."""
        acc, _sess = self._session(uid)
        tok = NO_PIN.set(True)
        try:
            v = await asyncio.wait_for(self.cp.rescan(acc), 120)
        except (CrmError, asyncio.TimeoutError) as exc:
            raise Fail("no_crm", f"CRM javob bermadi: {str(exc)[:120] if isinstance(exc, CrmError) else 'vaqt tugadi'}",
                       502) from None
        finally:
            NO_PIN.reset(tok)
        st = v["stat"]
        return {"active": v["active"], "archived": v["archived"], "fd_out": v["fd_out"],
                "by_status": [{"title": n, "count": c} for n, c in v["by_status"]],
                "new_today_codes": [c for c in v["new_codes"] if c], "cover_codes": [c for c in v["cover_codes"] if c],
                "pushed_today": v["pushed_today"], "ready_for_push": v["ready"], "current_push": v["push"] or None,
                "skipped": {"fd": st["fd"], "new_today": st["new"], "waiting": st["waiting"],
                            "recent": st["busy"] + st["repeated"], "gone": st["gone"] + st["refused"],
                            "got_before": st["got_before"] + st["done"], "cold": st["cold"] + st["warm"],
                            "period": st["window"]}}

    async def templates(self, uid: int) -> dict:
        """📎 CRM'dagi hamma shablon (xodim chatdan «📎 → Шаблоны» ochganda ko'radigani). Nomlar CRM'dan — bazaga
        yozilmaydi; fayl va matnlar berilmaydi."""
        _acc, sess = self._session(uid)
        tok = NO_PIN.set(True)
        try:
            items, folders = await asyncio.wait_for(sess.catalog(), 60)
        except (CrmError, asyncio.TimeoutError) as exc:
            raise Fail("no_crm", f"CRM javob bermadi: {str(exc)[:120] if isinstance(exc, CrmError) else 'vaqt tugadi'}",
                       502) from None
        finally:
            NO_PIN.reset(tok)
        return {"folders": folders,
                "templates": [{"template_id": t["id"], "title": t["title"], "kind": t["kind"], "folder": t["folder"],
                               "scope": t["scope"]} for t in items]}

    def stop_now(self, uid: int) -> dict:
        acc = self.cp.account(uid)
        if acc not in self.cp._runs:
            return {"stopped": False, "message": "Hozir Push ketmayapti"}
        jid = self.active.get(acc)
        if jid is not None:
            self.db.run("UPDATE door_jobs SET note='cancel' WHERE id=?", (jid,))
        self.cp.stop(acc)
        return {"stopped": True, "message": "Push shu lidda to'xtaydi"}

    async def check_now(self, uid: int) -> dict:
        self._session(uid)
        w = getattr(self.ctx, "crm_watch", None)
        if w is None:
            raise Fail("server", "🩺 CRM nazorati ishlamayapti", 503)
        res = await asyncio.wait_for(w.check(), 120)
        return {"when": self._iso(res["ts"]), "ok": res["ok"], "note": res.get("note") or "",
                "problems": [u for _k, u, _r in res.get("problems") or []]}

    def caps(self) -> dict:
        """AI uchun to'liq ro'yxat: bot nima qila oladi va qanday so'raladi (egasi: «"botda yo'q ekan" demasin»)."""
        slot = ("morning (🌅 bugun gaplashmaganlarga) | day (☀️) | evening (🌙) | night (💤 xayrli tun: bugun "
                "gaplashganlardan boshlab; oxirgi 5 soatda kelgan yangi lidga yo'q) — bo'lmasa ☀️")
        who = {"codes": "[\"4821\", ...] — aniq lidlar", "lists": "[\"all\" | \"cold\" | \"noreply_today\" | "
               "\"waiting\" | \"status:N\"]", "period": "today | yesterday | week | older | all"}
        return {
            "rules": ["Bot lid yozishmalarini hech qachon o'qimaydi — faqat kodlar, statuslar, vaqtlar va sonlar",
                      "Matnni egasi yozadi — bot uni o'zgartirmasdan yuboradi ({a|b}, «---», «1) 2)» — variantlar)",
                      "Egasi oddiy so'z bilan aytadi — hech narsa to'ldirmaydi",
                      "Lidga xabar yubormaydigan ish (" + ", ".join(DIRECT) + ") — POST /do: kartasiz, darhol, "
                      "javobda «undo» («↩️ Qaytarish» — o'sha so'rovni /do ga; {\"cancel_job\": id} — "
                      "DELETE /jobs/{id})",
                      "Lidlarga xabar ketadigan ish (" + ", ".join(CARD) + ") — POST /plan → egasiga karta → "
                      "✅ bossa — POST /confirm",
                      "FD'dagi lidga va bugun RD'ga o'tgan yangi lidga hech narsa ketmaydi (stavka)",
                      "CRM'da pauza bo'lsa Push kutadi; smena buyrug'i bilan davom ettirsa bo'ladi"],
            "read": {"GET /me": "kim, CRM ulanganmi, soni", "GET /state": "smena, ketayotgan Push, sozlamalar, 🩺, ⏱ "
                     "qoidalar", "GET /catalog": "📚 Push'lar va ro'yxatlar (statuslar)", "GET /templates":
                     "📎 CRM'dagi hamma shablon (template_id)", "GET /leads": "🔄 lidlar hisobi (sonlar va kodlar)",
                     "GET /jobs": "⏰ rejalar va natijalar", "GET /stats?day=YYYY-MM-DD": "kunlik natija"},
            "now": {"POST /stop": "ketayotgan Push'ni to'xtatish", "POST /check": "🩺 CRM'ni hozir tekshirish",
                    "POST /do": "lidga yubormaydigan ish — /plan bilan bir xil so'rov, darhol bajariladi",
                    "DELETE /jobs/{id}": "rejani bekor qilish / ketayotganini to'xtatish"},
            "plan": {
                "push": {"push_no": "№", "who": who, "limit": "soni", "at": "ISO vaqt (bo'lmasa — hozir)", "slot": slot},
                "text": {"text": "egasining matni", "who": who, "limit": "soni", "at": "ISO vaqt", "slot": slot},
                "template": {"template_id": "/templates'dan", "who": who, "limit": "soni", "at": "ISO vaqt",
                             "slot": slot},
                "shift": {"op": "pause | resume | start | end", "minutes": "faqat pause: N daqiqadan keyin o'zi davom",
                          "at": "ISO vaqt"},
                "settings": {"set": {k: SET_UZ[k] for k in SET_UZ}, "values": {
                    "limit": "0–5000 (0 — hammasiga)", "speed": "slow | normal | fast",
                    "drip": "\"\" | \"5/5\" | \"7/10\" | \"8/10\"", "idle_minutes": "0–10080",
                    "repeat_minutes": f"0–{REPEAT_MAX}", "period_days": "0 | 7 | 14 | 30 | 60",
                    "range": "{\"from\": \"YYYY-MM-DD\", \"to\": \"YYYY-MM-DD\"}", "chain": "true | false",
                    "cold_after": "1–20", "statuses": "[\"all\"] | [\"cold\", \"status:N\", ...]"}},
                "push_new": {"text": "egasining matni (variantlar bo'lishi mumkin) — nomini bot beradi"},
                "push_current": {"push_no": "№"}, "push_archive": {"push_no": "№"},
                "push_restore": {"push_no": "№ (ro'yxatdan olingan)"},
                "dojim": {"rule_id": "/state'dan", "on": "true | false"}},
        }

    # ------------------------------------------------------------ HTTP
    def auth(self, request) -> dict:
        dev_id = request.headers.get("X-Device", "")[:64]
        bearer = request.headers.get("Authorization", "")
        token = bearer[7:].strip() if bearer[:7].lower() == "bearer " else ""
        row = self.db.one("SELECT * FROM door_devices WHERE id=? AND revoked=0", (dev_id,)) if dev_id else None
        if row is None or not token or not hmac.compare_digest(row["token_hash"], _hash(token)):
            raise Fail("unauthorized", "Bot bilan aloqa uzildi — qayta ulang (botda ⚙️ → 📱 APK)", 401)
        if row["uid"] not in self.people():                 # sherik olib tashlangan — telefoni ham ishlamaydi
            raise Fail("unauthorized", "Bu telefon endi botga ulanmagan — qayta ulang", 401)
        self._rate(f"dev:{dev_id}")
        now = int(self.clock())
        if now - row["last_ts"] >= 60:
            self.db.run("UPDATE door_devices SET last_ts=? WHERE id=?", (now, dev_id))
        ACTOR.set(row["uid"])                               # CRM akkaunti va sozlamalar — shu sherikniki
        return dict(row)

    async def pair(self, request, b: dict) -> dict:
        now = self.clock()
        while self.fails and self.fails[0] <= now - PAIR_WINDOW:
            self.fails.popleft()
        if len(self.fails) >= PAIR_FAILS:
            raise Fail("rate", "Juda ko'p noto'g'ri kod — 10 daqiqadan keyin urinib ko'ring", 429)
        ip = (request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or request.remote or "?")[:64]
        self._rate(f"ip:{ip}")
        code = "".join(ch for ch in str(b.get("code", "")).upper() if ch.isalnum())
        ent = self.codes.get(code)
        if ent is None or ent[1] <= now or ent[0] not in self.people():
            self.fails.append(now)
            raise Fail("unauthorized", "Kod noto'g'ri yoki eskirgan — botda yangisini oling (⚙️ → 📱 APK)", 401)
        self.codes.pop(code, None)                          # bir marta
        uid = ent[0]
        name = " ".join(str(b.get("device") or "Telefon").split())[:40] or "Telefon"
        tg = b.get("tg_user_id")
        dev_id, token = secrets.token_hex(8), secrets.token_urlsafe(32)
        self.db.run("INSERT INTO door_devices(id, uid, name, token_hash, created_ts, last_ts) VALUES(?,?,?,?,?,?)",
                    (dev_id, uid, name, _hash(token), int(now), int(now)))
        log.info("📱 Telefon ulandi: %s (egasi %s, tg %s)", dev_id, uid, "bor" if tg else "yo'q")
        task = asyncio.create_task(self._paired_note(uid, dev_id, name))
        task.add_done_callback(lambda t: t.cancelled() or t.exception())
        return {"device_id": dev_id, "token": token}

    async def _paired_note(self, uid: int, dev_id: str, name: str) -> None:
        from .ui import kb
        from .context import tr

        def build():
            return (tr(f"📱 <b>Yangi telefon ulandi:</b> {_esc(name)}\nAI yordamchi endi shu bot orqali CRM ishlarini "
                       "qo'ya oladi. Bu siz bo'lmasangiz — «🗑 Uzish» bosing.",
                       f"📱 <b>Подключён новый телефон:</b> {_esc(name)}\nAI-помощник теперь может ставить задачи CRM "
                       "через этого бота. Если это не вы — нажмите «🗑 Отключить»."),
                    kb([(tr("🗑 Uzish", "🗑 Отключить"), f"xa:rm:{dev_id}"), ("👌 OK", f"qn:da:{dev_id}")]))
        await self.ctx.notifier.send_keyed([uid], build, key=f"da:{dev_id}")

    def app(self) -> web.Application:
        @web.middleware
        async def errors(request, handler):
            try:
                return await handler(request)
            except Fail as exc:
                return web.json_response({"error": {"code": exc.code, "message": exc.message}}, status=exc.status)
            except web.HTTPException as exc:
                if exc.status == 413:
                    return web.json_response({"error": {"code": "bad_request", "message": "So'rov juda katta"}},
                                             status=413)
                return web.json_response({"error": {"code": "not_found" if exc.status == 404 else "bad_request",
                                                    "message": "Bunday manzil yo'q"}}, status=exc.status)
            except Exception:
                log.exception("APK eshigi")
                return web.json_response({"error": {"code": "server", "message": "Botda xato — keyinroq urinib "
                                                    "ko'ring"}}, status=500)

        async def body(request) -> dict:
            try:
                b = json.loads(await request.read() or b"{}")
            except ValueError:
                raise Fail("bad_request", "So'rov JSON emas") from None
            if not isinstance(b, dict):
                raise Fail("bad_request", "So'rov noto'g'ri")
            return b

        async def h_pair(request):
            return web.json_response(await self.pair(request, await body(request)))

        async def h_me(request):
            dev = self.auth(request)
            return web.json_response(self.me(dev["uid"]))

        async def h_catalog(request):
            dev = self.auth(request)
            return web.json_response(await self.catalog(dev["uid"]))

        async def h_plan(request):
            dev = self.auth(request)
            return web.json_response(await self.plan(dev["uid"], dev["id"], await body(request)))

        async def h_confirm(request):
            dev = self.auth(request)
            return web.json_response(self.confirm(dev["uid"], dev["id"], (await body(request)).get("plan_id")))

        async def h_jobs(request):
            dev = self.auth(request)
            return web.json_response([self.job_json(j) for j in self.jobs(dev["uid"])])

        async def h_cancel(request):
            dev = self.auth(request)
            raw = request.match_info.get("job_id", "")
            old = self.cancel(dev["uid"], int(raw)) if raw.isdigit() else None
            if old is None:
                raise Fail("not_found", "Bunday ish yo'q", 404)
            if old not in ("scheduled", "running"):
                raise Fail("bad_request", "Bu ish allaqachon tugagan", 409)
            return web.json_response({"job_id": raw, "status": "cancelled" if old == "scheduled" else "stopping"})

        async def h_stats(request):
            dev = self.auth(request)
            return web.json_response(self.stats(dev["uid"], request.query.get("day")))

        async def h_caps(request):
            self.auth(request)
            return web.json_response(self.caps())

        async def h_state(request):
            dev = self.auth(request)
            return web.json_response(await self.state(dev["uid"]))

        async def h_leads(request):
            dev = self.auth(request)
            return web.json_response(await self.leads(dev["uid"]))

        async def h_templates(request):
            dev = self.auth(request)
            return web.json_response(await self.templates(dev["uid"]))

        async def h_do(request):
            dev = self.auth(request)
            return web.json_response(await self.do(dev["uid"], dev["id"], await body(request)))

        async def h_stop(request):
            dev = self.auth(request)
            return web.json_response(self.stop_now(dev["uid"]))

        async def h_check(request):
            dev = self.auth(request)
            return web.json_response(await self.check_now(dev["uid"]))

        app = web.Application(middlewares=[errors], client_max_size=MAX_BODY)
        app.router.add_post(f"{API}/pair", h_pair)
        app.router.add_get(f"{API}/me", h_me)
        app.router.add_get(f"{API}/catalog", h_catalog)
        app.router.add_post(f"{API}/plan", h_plan)
        app.router.add_post(f"{API}/confirm", h_confirm)
        app.router.add_get(f"{API}/jobs", h_jobs)
        app.router.add_delete(f"{API}/jobs/{{job_id}}", h_cancel)
        app.router.add_get(f"{API}/stats", h_stats)
        app.router.add_get(f"{API}/caps", h_caps)
        app.router.add_get(f"{API}/state", h_state)
        app.router.add_get(f"{API}/leads", h_leads)
        app.router.add_get(f"{API}/templates", h_templates)
        app.router.add_post(f"{API}/stop", h_stop)
        app.router.add_post(f"{API}/do", h_do)
        app.router.add_post(f"{API}/check", h_check)
        return app

    # ------------------------------------------------------------ ⏰ vaqti kelganda bajarish
    def due(self) -> list:
        return self.db.all("SELECT * FROM door_jobs WHERE status='scheduled' AND at_ts<=? ORDER BY at_ts, id",
                           (int(self.clock()),))

    async def tick(self) -> None:
        for job in self.due():
            if job["id"] in self.tasks:
                continue
            task = asyncio.create_task(self.execute(job["id"]))
            self.tasks[job["id"]] = task
            task.add_done_callback(lambda t, j=job["id"]: self.tasks.pop(j, None))

    async def loop(self) -> None:
        # yangilanish ishni uzgan bo'lsa — qaytadan (yuborilganlarga qayta ketmaydi: CRM kaliti va «oldi» yozuvi)
        self.db.run("UPDATE door_jobs SET status='scheduled' WHERE status='running'")
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("⏰ Rejalar")
            self.wake.clear()
            try:
                await asyncio.wait_for(self.wake.wait(), TICK)
            except asyncio.TimeoutError:
                pass

    async def serve(self) -> None:
        """HTTP eshik (Railway bergan PORT'da) va ⏰ rejalar."""
        runner = web.AppRunner(self.app(), access_log=None)   # kirish logi yo'q (manzillar, kodlar yozilmaydi)
        await runner.setup()
        port = int(os.environ.get("PORT") or 8080)
        site = web.TCPSite(runner, "0.0.0.0", port)
        await site.start()
        log.info("📱 APK eshigi: port %s", port)
        try:
            await self.loop()
        finally:
            await runner.cleanup()

    def _state(self, job_id: int):
        return self.db.one("SELECT status, note FROM door_jobs WHERE id=?", (job_id,))

    async def execute(self, job_id: int) -> None:
        job = self.db.one("SELECT * FROM door_jobs WHERE id=?", (job_id,))
        if job is None or job["status"] != "scheduled":
            return
        uid = job["uid"]
        ACTOR.set(uid)                                       # shu sherikning akkaunti va sozlamalari
        cp = self.cp
        spec = self.spec(job)
        if not spec:
            return self._done(job, "failed", note="Ish ma'lumoti o'qilmadi (bot kaliti o'zgargan)")
        if uid not in self.people():
            return self._done(job, "failed", note="Bu sherik endi botda yo'q")
        acc = cp.account(uid)
        from .panel_crm import _acc_name, pin_asker
        from .ui import Req
        from .context import user_lang
        lang = user_lang(self.db, uid)
        r = Req(uid=uid, chat_id=uid, level="full", lang=lang)
        if job["action"] == "shift":
            return await self._run_shift(job, spec, acc, lambda a: pin_asker(self.ctx, uid, uid, lang,
                                                                             _acc_name(self.ctx, r, a)))
        res: dict = {"error": "busy"}
        waited = 0
        async with self.locks.setdefault(acc, asyncio.Lock()):   # bitta akkauntda — bittadan
            while True:
                st = self._state(job_id)
                if st is None or st["status"] != "scheduled":
                    return                                   # orada bekor qilindi
                if acc not in cp._runs:                      # shu akkauntda boshqa Push ketmayapti
                    self.db.run("UPDATE door_jobs SET status='running', started_ts=? WHERE id=?",
                                (int(self.clock()), job_id))
                    self.active[acc] = job_id
                    try:
                        res = await cp.run("apk", lambda a: pin_asker(self.ctx, uid, uid, lang,
                                                                      _acc_name(self.ctx, r, a)),
                                           self.ovr(spec, spec.get("sts") or {}, job_id))
                    except Exception:
                        log.exception("⏰ APK ishi %s", job_id)
                        res = {"error": "server"}
                    finally:
                        self.active.pop(acc, None)
                    if res.get("error") != "busy":       # qo'lda boshlangan Push bilan bir lahzada — yana kutadi
                        break
                    self.db.run("UPDATE door_jobs SET status='scheduled' WHERE id=?", (job_id,))
                if waited >= BUSY_WAIT:
                    return self._done(job, "failed", note="Shu paytda boshqa Push tugamadi — ish bajarilmadi")
                await self._sleep(15)
                waited += 15
        if res.get("error"):
            why = {"no_acc": "CRM akkauntingiz tanlanmagan (⚙️ → 🔗 CRM → 📲 Akkaunt)",
                   "no_push": "Push o'chirilgan yoki topilmadi", "busy": "Shu paytda boshqa Push ketayotgan edi"
                   }.get(res["error"], "Botda xato")
            return self._done(job, "failed", note=why)
        v = next(iter(res["stats"].values()))
        cancelled = (self._state(job_id) or {"note": ""})["note"] == "cancel"
        status = "cancelled" if cancelled else "failed" if v["why"] and not v["sent"] else "done"
        self._done(job, status, sent=v["sent"], skipped=v.get("skipped", 0) + v.get("gone", 0), errors=v["failed"],
                   note=v["why"] or "", res=v)

    async def _run_shift(self, job, spec: dict, acc: int, pin_for) -> None:
        """⏸/▶️/⏹ — CRM'dagi tugma bilan bir xil. «N daqiqaga pauza» — vaqti kelganda ▶️ davom ettirish ishi o'zi
        qo'yiladi (⏰ Rejalar'da ko'rinadi, bekor qilsa bo'ladi)."""
        job_id = job["id"]
        if self.db.run("UPDATE door_jobs SET status='running', started_ts=? WHERE id=? AND status='scheduled'",
                       (int(self.clock()), job_id)).rowcount == 0:
            return
        if self.cp.unset(job["uid"]) or self.ctx.crm is None or self.ctx.crm.client_of(acc) is None:
            return self._done(job, "failed", note="CRM akkauntingiz ulanmagan (⚙️ → 🔗 CRM)")
        sess = self.ctx.crm.session(acc, pin_for(acc))
        try:
            now_state = await sess.shift_act(spec["op"])
        except (CrmError, asyncio.TimeoutError, OSError) as exc:
            msg = str(exc)[:160] if isinstance(exc, CrmError) else "CRM javob bermadi"
            if spec["op"] == "resume" and await sess.shift() == "off":
                msg = "CRM'da smena yo'q (boshlanmagan yoki tugagan) — davom ettirib bo'lmaydi"
            return self._done(job, "failed", note=msg)
        want = SHIFT_ACTS[spec["op"]]
        if now_state != want:
            return self._done(job, "failed", note="CRM smenani o'zgartirmadi — CRM'ning o'zida bosing")
        if spec["op"] == "pause" and spec.get("minutes"):
            at = int(self.clock()) + spec["minutes"] * 60
            body = {"action": "shift", "op": "resume", "limit": 0, "at": at, "after": job_id}
            self.db.run("INSERT INTO door_jobs(uid, device, action, push_id, spec, at_ts, created_ts) "
                        "VALUES(?,?,?,?,?,?,?)", (job["uid"], job["device"], "shift", 0,
                                                  seal_text(json.dumps(body, ensure_ascii=False)), at,
                                                  int(self.clock())))
            self.wake.set()
        self._done(job, "done")

    def _done(self, job, status: str, sent: int = 0, skipped: int = 0, errors: int = 0, note: str = "",
              res: dict | None = None) -> None:
        self.db.run("UPDATE door_jobs SET status=?, finished_ts=?, sent=?, skipped=?, errors=?, note=? WHERE id=?",
                    (status, int(self.clock()), sent, skipped, errors, note[:200], job["id"]))
        self.forget(job["id"])
        if job["id"] in self.quiet:                          # /do — natijani AI o'zi aytdi, chat toza
            self.quiet.discard(job["id"])
            return
        task = asyncio.create_task(self._result_note(job["id"]))
        task.add_done_callback(lambda t: t.cancelled() or t.exception())

    def forget(self, job_id: int) -> None:
        """▶️ Start: ish tugagach (bekor bo'lsa ham) matn bazadan o'chadi — eslab qolinmaydi (egasi, 2026-12-25)."""
        job = self.db.one("SELECT spec FROM door_jobs WHERE id=?", (job_id,))
        spec = self.spec(job) if job is not None else {}
        if spec.get("forget") and "text" in spec:
            spec.pop("text")
            self.db.run("UPDATE door_jobs SET spec=? WHERE id=?",
                        (seal_text(json.dumps(spec, ensure_ascii=False)), job_id))

    async def _result_note(self, job_id: int) -> None:
        """Natija — qisqa xabar, «👌 OK» bossangiz o'chadi (chat toza turadi)."""
        from .context import tr
        from .ui import kb
        job = self.db.one("SELECT * FROM door_jobs WHERE id=?", (job_id,))
        if job is None:
            return
        spec = self.spec(job)

        def build():
            if job["action"] == "shift":
                return self._shift_note(job, spec)
            what = (f"📣 {job['push_id']}-Push" if job["action"] == "push" else
                    tr("📎 Shablon", "📎 Шаблон") if job["action"] == "template" else tr("✏️ Matn", "✏️ Текст"))
            when = datetime.fromtimestamp(job["at_ts"], self.ctx.tz).strftime("%H:%M")
            head = {"done": tr("✅ <b>APK ishi bajarildi</b>", "✅ <b>Задача из APK выполнена</b>"),
                    "cancelled": tr("✖️ <b>APK ishi to'xtatildi</b>", "✖️ <b>Задача из APK остановлена</b>"),
                    "failed": tr("⚠️ <b>APK ishi bajarilmadi</b>", "⚠️ <b>Задача из APK не выполнена</b>")
                    }.get(job["status"], "📱")
            lines = [f"{head} · 📱 {when}", f"{what} → " + tr(f"ketdi: <b>{job['sent']}</b>",
                                                               f"отправлено: <b>{job['sent']}</b>")]
            if job["skipped"]:
                lines.append(tr(f"⏭ O'tkazildi (gaplashib qolgan / chatni o'chirgan): {job['skipped']}",
                                f"⏭ Пропущено (заговорили / удалили чат): {job['skipped']}"))
            if job["errors"]:
                lines.append(tr(f"✖️ Yuborilmadi: {job['errors']}", f"✖️ Не отправлено: {job['errors']}"))
            if job["note"] and job["note"] != "cancel":
                lines.append(f"⚠️ {_esc(job['note'])}")
            if spec.get("codes") and job["status"] == "done" and job["sent"] < len(spec["codes"]):
                lines.append(tr("ℹ️ Ba'zi lidlar o'tkazildi: FD'da, bugungi yangi yoki chatni o'chirgan",
                                "ℹ️ Часть лидов пропущена: в FD, новые за сегодня или удалили чат"))
            return "\n".join(lines), kb([("👌 OK", f"qn:dr:{job_id}")])
        await self.ctx.notifier.send_keyed([job["uid"]], build, key=f"dr:{job_id}")

    def _shift_note(self, job, spec: dict):
        from .context import tr
        from .ui import kb
        op = spec.get("op", "")
        when = datetime.fromtimestamp(job["finished_ts"] or job["at_ts"], self.ctx.tz).strftime("%H:%M")
        if job["status"] == "done":
            head = {"pause": tr("⏸ <b>CRM'da pauza olindi</b>", "⏸ <b>В CRM взята пауза</b>"),
                    "resume": tr("▶️ <b>Smena davom etyapti</b>", "▶️ <b>Смена продолжается</b>"),
                    "start": tr("▶️ <b>Smena boshlandi</b>", "▶️ <b>Смена начата</b>"),
                    "end": tr("⏹ <b>Smena tugadi</b>", "⏹ <b>Смена закончена</b>")}.get(op, "📱")
            lines = [f"{head} · 📱 {when}"]
            if op == "pause" and spec.get("minutes"):
                back = datetime.fromtimestamp((job["finished_ts"] or job["at_ts"]) + spec["minutes"] * 60,
                                              self.ctx.tz).strftime("%H:%M")
                lines.append(tr(f"▶️ {back} da o'zi davom etadi (⏰ Rejalar'da — bekor qilsa bo'ladi)",
                                f"▶️ В {back} продолжится само (в ⏰ Планах — можно отменить)"))
        elif job["status"] == "cancelled":
            lines = [tr("✖️ <b>Smena buyrug'i bekor qilindi</b>", "✖️ <b>Команда смены отменена</b>") + f" · 📱 {when}"]
        else:
            lines = [tr("⚠️ <b>Smena buyrug'i bajarilmadi</b>", "⚠️ <b>Команда смены не выполнена</b>") + f" · 📱 {when}",
                     f"{SHIFT_UZ.get(op, '')}"]
            if job["note"]:
                lines.append(f"⚠️ {_esc(job['note'])}")
        return "\n".join(lines), kb([("👌 OK", f"qn:dr:{job['id']}")])


def _esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
