"""⏱ Avto-dojim (egasi, 2026-12-09): «man CRM'da lidga o'z matnimni yuborganimdan keyin bot unga 10–20 yoki men
belgilagan vaqt ichida men aytgan shablonni yuborishi kerak. Shablon ketgach lid javob bermasa — men xohlagan matnni
yuborsin». Matnni egasi botga bir marta yozadi; bot uni CRM'da taniydi («faqat shu matnni ko'rishi kerak bo'ladi»).

* Bot har 20 soniyada CRM chatlar ro'yxatini oladi: chat ID, oxirgi xabar vaqti, kimniki (✓ — bizniki) va o'sha xabarning
  qisqa ko'rinishi. Qisqa ko'rinish faqat egasining matnlari bilan solishtiriladi va darhol tashlab yuboriladi —
  bazaga, logga yozilmaydi. Chat ochilmaydi, «прочитано» bosilmaydi.
* Qoida: matn → N daqiqadan keyin (10–20 — tasodifiy) shablon (📎 Shablonlar'dan) → javob bo'lmasa M daqiqadan keyin
  matn — oddiy xabar, shablonsiz (egasi, 2026-12-09: «shablon qilmasdan»), tarjimasiz, aynan egasi yozgani. Matn bot
  bazasida shifrlangan (crm.seal_text). Oldingi versiya uni CRM'dagi «DOJIM» papkasiga shablon qilib qo'ygan — bot
  matnni olib, shablon va papkani CRM'dan o'chiradi (_move_t2).
* 1-qadam — egasi aytgandek, shartsiz. 2-qadam — faqat shablondan keyin hech kim yozmagan bo'lsa (lid ham, xodim ham).
* FD'dagi lidga hech narsa ketmaydi (stavka). Har qadam o'z kaliti bilan — CRM ikki marta yubormaydi.
* Bazada faqat chat ID va vaqtlar (qaysi qoida, qachon, nima bo'ldi).
* Har sherik — o'z akkaunti (egasi, 2026-12-10): qoida qaysi akkauntda tuzilgan bo'lsa, o'sha CRM kuzatiladi; bot hamma
  sheriklarning akkauntlarini navbat bilan tekshiradi.
"""
from __future__ import annotations

import asyncio
import logging
import random
import re
import time
import unicodedata
import uuid

from .crm import NO_PIN, CrmError, seal_text, unseal_text
from .timeutil import day_start

log = logging.getLogger("crm_dojim")

FOLDER = "DOJIM"               # eski: 2-qadam matnlari shu CRM papkasida edi — bot ko'chiradi va papkani o'chiradi
MOVE_EVERY = 600               # eski DOJIM shablonlarini ko'chirish — ulgurmasa shuncha soniyada bir qayta
MIN_TRIG = 8                   # egasining matni kamida shuncha harf (qisqasi boshqa xabarlarga ham mos kelib qoladi)
FRESH = 30 * 60                # bot shundan eski xabarni «hozir yozildi» deb olmaydi (qayta ishga tushganda)
LATE = 6 * 3600                # qadam vaqtidan shuncha o'tib ketgan bo'lsa (bot/CRM ishlamagan) — yuborilmaydi
FAST, SLOW = 20, 600           # qoida bor — har 20 soniyada (lid tez javob yozsa ham matningiz ko'rinsin, egasi
                               # 2026-12-09: «ketmadi, mening xabarimdan keyin lid yozgandi»); yo'q — 10 daqiqada
FD_EVERY = 300                 # FD ro'yxati shuncha soniyada bir
OWN_GAP = 90                   # botning o'zi yuborgani (Push yoki dojim) CRM'da shuncha soniya ichida ko'rinadi: undan
                               # keyingi xabar — odamniki (kattaroq bo'lsa, Push'dan keyin tez yozilgan matn tanilmaydi)
KEEP_DAYS = 7
WAITING = ("wait1", "wait2")


def norm(s: str) -> str:
    """Solishtirish uchun: kichik harf, tinish belgilari va emoji yo'q, bo'shliqlar bitta."""
    s = unicodedata.normalize("NFKC", s or "").casefold().replace("ё", "е")
    return " ".join(re.sub(r"[^\w]+", " ", s).split())


def hit(trig: str, pv: str, pvb: str = "") -> bool:
    """Oxirgi xabar — egasining matnimi. Ro'yxatda xabarning boshi ko'rinadi (uzun bo'lsa — «…» bilan), oldida
    «Вы:» kabi qalin yozuv bo'lishi mumkin. Matnning faqat boshi ko'rinsa — u kesilgan («…») yoki matnning ko'p qismi
    bo'lishi kerak: qisqa «Здравствуйте!» uzun «Здравствуйте! Сейчас …» matnini ishga tushirmasin."""
    t = norm(trig)
    if len(t) < MIN_TRIG:
        return False
    for raw in {pv, pv.replace(pvb, "", 1) if pvb else ""}:
        p = norm(raw)
        if not p:
            continue
        if t in p:
            return True
        cut = raw.rstrip().endswith(("…", "..."))
        if len(p) >= MIN_TRIG and t.startswith(p) and (cut or len(p) * 10 >= len(t) * 6):
            return True
    return False


def trigs(rule) -> list[str]:
    """Qoidaning matnlari: o'zingiz yozgani va CRM'dagi ruscha ko'rinishi (CRM o'zbekcha matnni ruschaga o'giradi —
    ro'yxatda ruschasi ko'rinadi; egasi, 2026-12-09)."""
    return [t for t in (rule["trig"], rule["trig_ru"]) if t and t.strip()]


def text2_of(rule) -> str:
    """2-matn (shifrlangan) — ochiq ko'rinishi; yo'q yoki ochilmasa — bo'sh."""
    return unseal_text(rule["text2"]) if rule["text2"] else ""


def has2(rule) -> bool:
    """2-qadam bormi (yangi — shifrlangan matn; eski — CRM'dagi DOJIM shabloni)."""
    return bool(rule["text2"] or rule["tid2"])


def hit_rule(rule, pv: str, pvb: str = "") -> bool:
    return any(hit(t, pv, pvb) for t in trigs(rule))


def parse_delay(text: str) -> tuple[int, int] | None:
    """«10-20» → (10, 20) tasodifiy; «15» → (15, 15); daqiqa, 1–1440."""
    nums = [int(x) for x in re.findall(r"\d+", text or "")][:2]
    if not nums:
        return None
    lo, hi = (nums[0], nums[1]) if len(nums) == 2 else (nums[0], nums[0])
    lo, hi = min(lo, hi), max(lo, hi)
    return (lo, hi) if 1 <= lo and hi <= 1440 else None


def step_key(acc_id: int, chat: str, t0: int, step: int) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"rdcontrol-dojim:{acc_id}:{chat}:{t0}:{step}"))


class Dojim:
    def __init__(self, db, tz, hub, pusher, clock=time.time, sleep=asyncio.sleep):
        self.db, self.tz, self.hub, self.pusher = db, tz, hub, pusher
        self.clock, self._sleep = clock, sleep
        self.ok_of: dict[int, int] = {}               # akkaunt → oxirgi muvaffaqiyatli tekshiruv
        self.err_of: dict[int, str] = {}              # akkaunt → oxirgi xato
        self.codes: dict[str, str] = {}               # chat → lid kodi (faqat xotirada, ro'yxatdan)
        self.on_sent = None                           # yuborilganda: on_sent(hodisa) — «✅ Yuborildi» xabari
        self._fd: dict[int, set] = {}
        self._fd_ts: dict[int, int] = {}
        self._move_ts = -MOVE_EVERY

    # ------------------------------------------------------------ holat — botni ishlatayotgan sherikning akkaunti
    @property
    def last_ok(self) -> int:
        return self.ok_of.get(self.pusher.account(), 0)

    @last_ok.setter
    def last_ok(self, ts: int) -> None:
        self.ok_of[self.pusher.account()] = ts

    @property
    def last_error(self) -> str:
        return self.err_of.get(self.pusher.account(), "")

    @last_error.setter
    def last_error(self, why: str) -> None:
        self.err_of[self.pusher.account()] = why

    # ------------------------------------------------------------ qoidalar
    def rules(self) -> list:
        return self.db.all("SELECT * FROM dojim_rules ORDER BY id")

    def rule(self, rid: int):
        return self.db.one("SELECT * FROM dojim_rules WHERE id=?", (rid,))

    def ready(self, rule, acc_id: int) -> bool:
        """Ishlaydigan qoida: yoqilgan, matni va shabloni bor, shu akkaunt uchun."""
        return (rule is not None and not rule["off"] and len(norm(rule["trig"])) >= MIN_TRIG and bool(rule["tid"])
                and rule["acc_id"] == acc_id)

    def stats(self, acc_id: int) -> dict:
        today = day_start(self.clock(), self.tz)
        def q(sql: str, *a) -> int:
            return self.db.scalar(sql, (acc_id,) + a)
        return {"wait": q("SELECT COUNT(*) FROM dojim_chats WHERE acc_id=? AND state IN ('wait1','wait2')"),
                "sent1": q("SELECT COUNT(*) FROM dojim_chats WHERE acc_id=? AND sent1>=?", today),
                "sent2": q("SELECT COUNT(*) FROM dojim_chats WHERE acc_id=? AND sent2>=?", today),
                "answered": q("SELECT COUNT(*) FROM dojim_chats WHERE acc_id=? AND state='answered' AND due2>=?", today),
                "failed": q("SELECT COUNT(*) FROM dojim_chats WHERE acc_id=? AND state='failed' AND due1>=?", today - 86400)}

    def last_fail(self, acc_id: int) -> str:
        row = self.db.one("SELECT why FROM dojim_chats WHERE acc_id=? AND state='failed' ORDER BY due1 DESC LIMIT 1",
                          (acc_id,))
        return row["why"] if row is not None else ""

    def stop_rule(self, rid: int, why: str) -> None:
        self.db.run("UPDATE dojim_chats SET state='stopped', why=? WHERE rule_id=? AND state IN ('wait1','wait2')",
                    (why, rid))

    # ------------------------------------------------------------ fon
    def interval(self) -> int:
        busy = any(self.ready(r, r["acc_id"]) for r in self.rules()) or self.db.scalar(
            "SELECT COUNT(*) FROM dojim_chats WHERE state IN ('wait1','wait2')")
        return FAST if busy else SLOW

    def watched(self) -> list[int]:
        """Kuzatiladigan akkauntlar: hamma sheriklarniki + qoidasi yoki kutayotgan lidi bor akkauntlar."""
        out = list(self.pusher.accounts())
        for r in self.db.all("SELECT DISTINCT acc_id FROM dojim_rules WHERE off=0 UNION "
                             "SELECT DISTINCT acc_id FROM dojim_chats WHERE state IN ('wait1','wait2')"):
            if r["acc_id"] not in out:
                out.append(r["acc_id"])
        return out

    async def loop(self) -> None:
        NO_PIN.set(True)                                  # fonda PIN so'ralmaydi (eslab qolingani bo'lsa — o'zi)
        while True:
            if (self.db.get("crm_bot") or "").strip():
                for acc in self.watched():
                    if self.hub.client_of(acc) is None:
                        continue
                    try:
                        await self.tick(acc)
                    except asyncio.CancelledError:
                        raise
                    except CrmError as exc:
                        # CRM'da pauza (tanaffus) — xato emas (egasi, 2026-12-22); qadamlar pauza tugagach ketadi
                        state = await self.hub.session(acc).shift()
                        self.err_of[acc] = ("⏸ CRM'da pauza — tanaffus tugashini kutyapman" if state == "paused" else
                                            "⏹ CRM'da smena boshlanmagan" if state == "off" else str(exc)[:160])
                    except Exception as exc:
                        log.exception("Avto-dojim")
                        self.err_of[acc] = type(exc).__name__
            await self._sleep(self.interval())

    async def tick(self, acc: int | None = None) -> dict:
        """Bir aylanish (bitta akkaunt): ro'yxat → yangi lidlar (📣 Push uchun) → egasining matni → vaqti kelgan qadamlar."""
        acc = self.pusher.account() if acc is None else acc
        now = int(self.clock())
        sess = self.hub.session(acc)
        if acc == self.pusher.shared() and not self.db.flag("dojim_t2_moved") and now - self._move_ts >= MOVE_EVERY:
            self._move_ts = now
            await self._move_t2(sess)
        rules = {r["id"]: r for r in self.rules()}
        live = [r for r in rules.values() if self.ready(r, acc)]
        rows = await sess.chats("all", pv=bool(live))
        last_fd = self._fd_ts.get(acc, -FD_EVERY)
        if now - last_fd >= FD_EVERY or last_fd > now:
            self._fd[acc], self._fd_ts[acc] = await self.pusher.fd_chats(sess), now
        fd = self._fd.get(acc, set())
        self.pusher.note_seen(acc, rows, fd, now)
        by = {r["chat"]: r for r in rows}
        if len(self.codes) > 5000:
            self.codes = {}
        self.codes.update({r["chat"]: r["code"] for r in rows if r.get("code")})
        sent_ev: list[dict] = []
        out = {"new": 0, "sent1": 0, "sent2": 0, "answered": 0, "failed": 0}
        shift = None                                      # CRM smenasi — yuborish xato bersagina so'raladi
        busy = {r["chat"] for r in self.db.all("SELECT chat FROM dojim_chats WHERE acc_id=? AND state IN "
                                                "('wait1','wait2')", (acc,))}
        ours: dict[str, int] = {}                         # botning o'zi yuborgani (dojim yoki Push) — matn emas
        # ⛓ zanjir: oxirgi qismi birinchisidan tpl_wait soniya keyin ketadi — u ham bizniki
        for r in self.db.all("SELECT d.chat, MAX(d.sent1 + CASE WHEN d.sent1 > 0 THEN COALESCE(q.tpl_wait, 0) ELSE 0 END, "
                             "d.sent2) t FROM dojim_chats d LEFT JOIN dojim_rules q ON q.id = d.rule_id "
                             "WHERE d.acc_id=? AND d.t0>=? UNION ALL "
                             "SELECT chat, ts FROM crm_push_got WHERE acc_id=? AND ts>=?",
                             (acc, now - 86400, acc, now - 86400)):
            ours[r["chat"]] = max(ours.get(r["chat"], 0), r["t"] or 0)
        for r in rows:                                    # egasining matni — oxirgi xabar, bizniki, yangi
            if not live or not r.get("out") or r["chat"] in busy or r["chat"] in fd or r["at"] < now - FRESH \
                    or r["at"] <= ours.get(r["chat"], -OWN_GAP) + OWN_GAP:
                continue
            rule = next((x for x in live if hit_rule(x, r.get("pv", ""), r.get("pvb", ""))), None)
            if rule is None:
                continue
            due = r["at"] + random.randint(rule["d1_lo"] * 60, rule["d1_hi"] * 60)
            cur = self.db.run("INSERT OR IGNORE INTO dojim_chats(acc_id, chat, t0, rule_id, due1) VALUES(?,?,?,?,?)",
                              (acc, r["chat"], r["at"], rule["id"], due))
            out["new"] += cur.rowcount > 0
        for r in rows:                                    # qisqa ko'rinish shu yerda tashlanadi
            r.pop("pv", None)
            r.pop("pvb", None)
        for p in self.db.all("SELECT rowid AS rid, * FROM dojim_chats WHERE acc_id=? AND state IN ('wait1','wait2') "
                             "ORDER BY due1", (acc,)):
            rule = rules.get(p["rule_id"])
            state, due = p["state"], p["due1"] if p["state"] == "wait1" else p["due2"]
            if now < due:
                continue
            key = (p["acc_id"], p["chat"], p["t0"])
            if rule is None or rule["off"] or rule["acc_id"] != acc:
                self._set(key, "stopped", "qoida o'chirilgan")
                continue
            if p["chat"] in fd:
                self._set(key, "stopped", "lid FD'da")
                continue
            if now > due + LATE:
                self._set(key, "stopped", "kechikdi (bot yoki CRM ishlamagan)")
                continue
            row = by.get(p["chat"])
            # egasi (2026-12-09): matningizdan keyin siz (yoki xodim) yana yozgan bo'lsangiz — suhbatni o'zingiz davom
            # ettiryapsiz, bot shu lidga hech narsa yubormaydi. Lid yozgan bo'lsa — shablon baribir ketadi («hozirgidek»).
            if state == "wait1" and row is not None and row.get("out") and row["unread"] == 0 and row["at"] > p["t0"] \
                    and row["at"] > ours.get(p["chat"], -OWN_GAP) + OWN_GAP:
                self._set(key, "stopped", "matningizdan keyin yana yozildi")
                continue
            if state == "wait2":                          # shablondan (⛓ zanjirning oxirgi qismidan) keyin hech kim yozmagan bo'lsa
                if row is None or row["unread"] > 0 or not row.get("out") \
                        or row["at"] > p["sent1"] + (rule["tpl_wait"] or 0) + OWN_GAP:
                    self._set(key, "answered", "javob yozildi" if row is not None else "ro'yxatda ko'rinmadi")
                    out["answered"] += 1
                    continue
            try:
                if state == "wait1":
                    await sess.send_template(p["chat"], rule["tid"], step_key(*key, 1), bool(rule["tpl_texts"]))
                elif rule["text2"]:                       # oddiy xabar, shablonsiz
                    text = text2_of(rule)
                    if not text:
                        raise CrmError("2-matn ochilmadi (bot tokeni o'zgargan) — qoidada 💬 2-matnni qayta yozing")
                    await sess.send_text(p["chat"], text, step_key(*key, 2))
                else:                                     # eski: DOJIM shabloni (hali ko'chirilmagan)
                    await sess.send_template(p["chat"], rule["tid2"], step_key(*key, 2), True)
            except CrmError as exc:
                if exc.status not in (403, 404, 410):
                    if shift is None:
                        shift = await sess.shift()
                    if shift == "paused":                 # CRM'da pauza — qadam yopilmaydi, pauza tugagach ketadi
                        out["paused"] = out.get("paused", 0) + 1
                        continue
                self._set(key, "failed", str(exc)[:160])
                out["failed"] += 1
                log.warning("Avto-dojim %s → %s: %s", acc, p["chat"], exc)
                continue
            sent = int(self.clock())
            sent_ev.append({"key": f"{p['rid']}x{1 if state == 'wait1' else 2}", "chat": p["chat"],
                            "code": self.codes.get(p["chat"], ""), "rule": rule, "step": 1 if state == "wait1" else 2,
                            "acc": acc})
            if state == "wait1":
                nxt = "wait2" if has2(rule) else "done"
                self.db.run("UPDATE dojim_chats SET sent1=?, due2=?, state=? WHERE acc_id=? AND chat=? AND t0=?",
                            (sent, sent + (rule["tpl_wait"] or 0) + rule["d2"] * 60, nxt, *key))   # ⛓ — zanjir tugagach
                out["sent1"] += 1
            else:
                self.db.run("UPDATE dojim_chats SET sent2=?, state='done' WHERE acc_id=? AND chat=? AND t0=?",
                            (sent, *key))
                out["sent2"] += 1
        self.db.run("DELETE FROM dojim_chats WHERE state NOT IN ('wait1','wait2') AND t0<?", (now - KEEP_DAYS * 86400,))
        self.ok_of[acc], self.err_of[acc] = now, ""
        for ev in sent_ev:                                # «✅ Yuborildi» — lid kodi bilan (egasi, 2026-12-09)
            if self.on_sent is not None:
                try:
                    self.on_sent(ev)
                except Exception as exc:
                    log.info("Avto-dojim: «yuborildi» xabari (%s)", type(exc).__name__)
        return out

    async def _move_t2(self, sess) -> None:
        """Eski versiya 2-matnni CRM'dagi «DOJIM» papkasiga shablon qilib qo'ygan — matni olinib bazaga (shifrlangan),
        shablonlar va papka CRM'dan o'chiriladi (egasi, 2026-12-09: «avto dojim deb shablon qo'shilib qolibdi»).
        Bir marta; ulgurmasa — keyinroq qayta."""
        tok = NO_PIN.set(True)
        try:
            if not any(f.get("name") == FOLDER and not f.get("team") for f in await sess.folders()):
                self.db.run("UPDATE dojim_rules SET tid2='' WHERE tid2!='' AND text2!=''")
                self.db.set("dojim_t2_moved", "1")
                return
            tpls = {t["id"]: t["ru"] or t["uz"] for t in await sess.templates(FOLDER)}
            for r in self.rules():
                if r["tid2"] and not r["text2"]:
                    text = tpls.get(r["tid2"], "")
                    self.db.run("UPDATE dojim_rules SET text2=?, tid2='' WHERE id=?",
                                (seal_text(text) if text.strip() else "", r["id"]))   # topilmasa — 2-qadam yo'q
            for tid in tpls:
                try:
                    await sess.tpl_off(tid)
                except CrmError as exc:
                    if exc.status != 404:
                        raise
            await sess.folder_remove(FOLDER)
            self.db.set("dojim_t2_moved", "1")
            log.info("Avto-dojim: 2-matnlar CRM shablonidan ko'chirildi, DOJIM papkasi o'chirildi")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.info("Avto-dojim: DOJIM papkasi hali ko'chirilmadi (%s)", type(exc).__name__)
        finally:
            NO_PIN.reset(tok)

    def _set(self, key: tuple, state: str, why: str) -> None:
        self.db.run("UPDATE dojim_chats SET state=?, why=? WHERE acc_id=? AND chat=? AND t0=?", (state, why, *key))
