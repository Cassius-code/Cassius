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
from .crm import LIST_MAX, NO_PIN, CrmError, seal_text, unseal_text
from .crm_push import COLD, MARKS, NOREPLY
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
LISTS = ("all", "cold", "noreply_today")             # + «status:N»
ACTIONS = ("push", "text")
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
            raise Fail("bad_request", "Nima qilish kerakligi noma'lum (push yoki text)")
        spec: dict = {"action": action}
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
        return spec

    def ovr(self, spec: dict, sts: dict | None, job_id: int = 0) -> dict:
        """crm_push uchun: ro'yxatlar, davr, soni, aniq lidlar, Push yoki matn."""
        o: dict = {"limit": spec["limit"], "job": job_id}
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
        tok = NO_PIN.set(True)                               # karta PIN kutib qolmasin
        try:
            sts = None if spec.get("codes") else await self._statuses(sess, spec["lists"])
            o = self.ovr(spec, sts)
            aud = await self.cp._audience(sess, acc, "apk", spec.get("push_id", 0), o)
        except CrmError as exc:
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
                   "not_pushed_today": st.get("unpushed", 0)}
        plan_id = secrets.token_urlsafe(12)
        self.plans[plan_id] = {"uid": uid, "device": device, "spec": spec, "exp": self.clock() + PLAN_TTL}
        lines = self.card_lines(spec, len(aud["items"]), aud["pool"], skipped, later)
        return {"plan_id": plan_id, "expires_in": PLAN_TTL,
                "card": {"count": len(aud["items"]), "codes": [c for c in aud.get("codes", []) if c],
                         "skipped": skipped, "when": self._iso(spec["at"]), "rebuilt_at_send": later,
                         "lines": lines}}

    def what_text(self, spec: dict) -> str:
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
        per = spec.get("period")
        if per:
            win = self.window(per, spec["at"])
            label = PERIOD_UZ[per]
            if per == "yesterday":
                label += f" ({datetime.fromtimestamp(win[0], self.ctx.tz):%d.%m})"
            parts.append(label)
        elif NOREPLY not in sts:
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
                                                        ("not_pushed_today", "bugun Push olmagan"))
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
        now = int(self.clock())
        body = {k: spec[k] for k in ("action", "push_id", "text", "codes", "lists", "sts", "period", "limit", "at")
                if k in spec}
        job_id = int(self.db.run(
            "INSERT INTO door_jobs(uid, device, action, push_id, spec, at_ts, created_ts) VALUES(?,?,?,?,?,?,?)",
            (uid, device, spec["action"], spec.get("push_id", 0), seal_text(json.dumps(body, ensure_ascii=False)),
             spec["at"], now)).lastrowid)
        self.wake.set()
        return {"job_id": str(job_id), "status": "running" if spec["at"] <= now + 1 else "scheduled"}

    def job_json(self, job) -> dict:
        res = {"job_id": str(job["id"]), "action": job["action"], "push_no": job["push_id"] or None,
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
                 {"key": "noreply_today", "title": "📭 Bugun Push olib javob bermaganlar"}]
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

        app = web.Application(middlewares=[errors], client_max_size=MAX_BODY)
        app.router.add_post(f"{API}/pair", h_pair)
        app.router.add_get(f"{API}/me", h_me)
        app.router.add_get(f"{API}/catalog", h_catalog)
        app.router.add_post(f"{API}/plan", h_plan)
        app.router.add_post(f"{API}/confirm", h_confirm)
        app.router.add_get(f"{API}/jobs", h_jobs)
        app.router.add_delete(f"{API}/jobs/{{job_id}}", h_cancel)
        app.router.add_get(f"{API}/stats", h_stats)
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

    def _done(self, job, status: str, sent: int = 0, skipped: int = 0, errors: int = 0, note: str = "",
              res: dict | None = None) -> None:
        self.db.run("UPDATE door_jobs SET status=?, finished_ts=?, sent=?, skipped=?, errors=?, note=? WHERE id=?",
                    (status, int(self.clock()), sent, skipped, errors, note[:200], job["id"]))
        task = asyncio.create_task(self._result_note(job["id"]))
        task.add_done_callback(lambda t: t.cancelled() or t.exception())

    async def _result_note(self, job_id: int) -> None:
        """Natija — qisqa xabar, «👌 OK» bossangiz o'chadi (chat toza turadi)."""
        from .context import tr
        from .ui import kb
        job = self.db.one("SELECT * FROM door_jobs WHERE id=?", (job_id,))
        if job is None:
            return
        spec = self.spec(job)

        def build():
            what = (f"📣 {job['push_id']}-Push" if job["action"] == "push" else tr("✏️ Matn", "✏️ Текст"))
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


def _esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
