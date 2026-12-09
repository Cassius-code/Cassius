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
* Akkaunt — bitta (⚙️ → 🔗 CRM → 📲 Akkaunt): CRM o'sha akkauntda ochiladi, Push o'sha akkauntning chatlariga ketadi.
* Kimga: CRM «Все» ro'yxati — CRM'dagi hamma lid (📅 baza sanasi yo'q: eski CRM yo'q, yangisiga hamma lid o'tmagan);
  🏷 statuslar belgilangan bo'lsa — faqat shu statusdagi lidlar. «Ждут ответа» va o'qilmagan xabarli chatlarga — yo'q
  (ularga javob kerak). Hozir gaplashayotganlarga (⏳ jim turish daqiqasi ichida) — yo'q, yuborish paytida ham.
* «Oxirgi yozishma» — CRM'dagi oxirgi xabar vaqti (lid yoki xodim yozgan); oxirgi xabar botning Push'i bo'lsa —
  Push'dan oldingisi. 🗓 Davr shu vaqt bo'yicha. 🌅 Ertalabki — bugun gaplashmaganlar; ☀️ / 🌙 — hammasi.
  Tartib — oxirgi yozishmasi eng yangisidan eskisiga.
* Xabar matni, ism, raqam o'qilmaydi — faqat chat ID, oxirgi xabar vaqti va o'qilmaganlar soni.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import time

from .crm import LIST_MAX, CrmError, send_key
from .push import MIN_REPEAT
from .timeutil import day_start

log = logging.getLogger("crm_push")

MAX_ERRORS = 3                 # ketma-ket shuncha chatga yuborilmasa — Push to'xtaydi (sababi ko'rsatiladi)
RECHECK = 60                   # yuborish paytida chatlar ro'yxati shuncha soniyada bir yangilanadi (gaplashib qoldimi)
OWN_PUSH_GAP = 300             # CRM'dagi oxirgi xabar bizning Push'dan keyin shuncha soniya ichida — o'sha Push
SLOTS = ("morning", "day", "evening")
COLD = "__cold__"              # 🏷 «🧊 Javob bermaganlar» — Push faqat ularga (egasi, 2026-12-09)
MISSING = (400, 403, 404)      # CRM bu papkani bermadi (masalan FD yo'q) — bo'sh deb olinadi


class CrmPusher:
    def __init__(self, db, tz, notifier, hub, base, sleep=asyncio.sleep, clock=time.time):
        self.db, self.tz, self.notifier, self.hub = db, tz, notifier, hub
        self.base = base                                  # push.Pusher — tezlik, bo'lib yuborish, davr sozlamalari
        self._sleep, self.clock = sleep, clock
        self.running = False
        self._stop = False
        self.progress_text = ""
        self.last: dict | None = None

    # ------------------------------------------------------------ 📚 Push'lar (har biri — raqam)
    def pushes(self) -> list:
        return self.db.all("SELECT * FROM crm_pushes WHERE archived=0 ORDER BY id DESC")

    def get(self, pid: int):
        return self.db.one("SELECT * FROM crm_pushes WHERE id=?", (pid,))

    def current(self):
        pid = self.db.get_int("crm_push_cur")
        row = self.get(pid) if pid else None
        return row if row is not None and not row["archived"] else None

    def set_current(self, pid: int) -> None:
        self.db.set("crm_push_cur", pid)

    def create(self, title: str, kind: str, has_text: bool) -> int:
        """title bazaga yozilmaydi (egasi, 2026-12-09: «server nomini ko'rmasin») — nomi CRM'da, Push shablonining nomi."""
        cur = self.db.run("INSERT INTO crm_pushes(title, kind, has_text, created_ts) VALUES('',?,?,?)",
                          (kind, 1 if has_text else 0, int(self.clock())))
        return int(cur.lastrowid)

    def archive(self, pid: int) -> None:
        self.db.run("UPDATE crm_pushes SET archived=1 WHERE id=?", (pid,))
        if self.db.get_int("crm_push_cur") == pid:
            self.db.set("crm_push_cur", 0)

    def set_tpl(self, pid: int, acc_id: int, tid: str) -> None:
        self.db.run("INSERT OR REPLACE INTO crm_push_tpl(push_id, acc_id, tid) VALUES(?,?,?)", (pid, acc_id, tid))

    def tpl(self, pid: int, acc_id: int) -> str | None:
        row = self.db.one("SELECT tid FROM crm_push_tpl WHERE push_id=? AND acc_id=?", (pid, acc_id))
        return row["tid"] if row is not None else None

    def got_count(self, pid: int) -> int:
        return self.db.scalar("SELECT COUNT(*) FROM crm_push_got WHERE push_id=?", (pid,))

    # ------------------------------------------------------------ akkaunt (bitta) va 🏷 statuslar
    def account(self) -> int:
        """CRM akkaunti (asosiy akkaunt — -1). Tanlanmagan bo'lsa — oldin CRM uchun yoqilgani, bo'lmasa — asosiy."""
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
        self.db.set("crm_acc", acc_id)

    def statuses(self) -> dict[str, str]:
        """🏷 Belgilangan lid statuslari {qiymat: nomi}; bo'sh — hamma lidlar."""
        try:
            d = json.loads(self.db.get("crm_statuses") or "{}")
        except ValueError:
            return {}
        return {str(k): str(v) for k, v in d.items()} if isinstance(d, dict) else {}

    def set_statuses(self, d: dict[str, str]) -> None:
        self.db.set("crm_statuses", json.dumps(d, ensure_ascii=False))

    def cold_mode(self) -> bool:
        """🏷 da «🧊 Javob bermaganlar» tanlangan — Push faqat ularga."""
        return COLD in self.statuses()

    def cold_after(self) -> int:
        return max(1, self.db.get_int("crm_cold_after", 3))

    def chain_on(self) -> bool:
        return self.db.get("crm_chain") != "0"

    def chain(self, acc_id: int) -> list:
        """⛓ zanjir: 📚 ro'yxatdagi Push'lar raqam tartibida (shu akkauntda CRM shabloni borlari)."""
        return [p for p in self.pushes()[::-1] if self.tpl(p["id"], acc_id)]

    def limit(self) -> int:
        return max(0, self.db.get_int("push_limit"))

    # ------------------------------------------------------------ kimga
    async def lists(self, sess) -> tuple[list[dict], bool, list[dict]]:
        """CRM ro'yxati: 🏷 statuslar belgilangan bo'lsa — har status alohida (birlashtiriladi), aks holda «Все».
        -> (chatlar, chegaraga yetdimi — CRM bir ro'yxatda 300 tagacha beradi, «Все» ro'yxati — yangi lidlar uchun)."""
        every = await sess.chats("all")
        sts = [st for st in self.statuses() if st != COLD]
        if not sts:
            return every, len(every) >= LIST_MAX, every
        rows, seen, capped = [], set(), False
        for st in sts:
            part = await sess.chats("all", st)
            capped = capped or len(part) >= LIST_MAX
            for r in part:
                if r["chat"] not in seen:
                    seen.add(r["chat"])
                    rows.append(r)
        return rows, capped, every

    async def fetch(self, sess) -> tuple[list[dict], bool]:
        rows, capped, _every = await self.lists(sess)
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

    def note_seen(self, acc_id: int, rows: list[dict], fd: set, now: int | None = None) -> None:
        """Chat CRM'da birinchi ko'ringan va FD'da ko'ringan vaqti (yangi lid — o'sha kuni Push yo'q). Birinchi marta
        (jadval bo'sh) — bugun yozishmagan chatlar eski; bugun yozishganlari yangi bo'lishi mumkin — bugun Push olmaydi."""
        now = int(self.clock() if now is None else now)
        known = {r["chat"] for r in self.db.all("SELECT chat FROM crm_seen WHERE acc_id=?", (acc_id,))}
        today = day_start(now, self.tz)
        first = not known
        new = [(acc_id, r["chat"], 0 if first and r["at"] < today else now, now if r["chat"] in fd else 0)
               for r in rows if r["chat"] not in known]
        new += [(acc_id, c, now, now) for c in fd if c not in known and all(c != x[1] for x in new)]
        if new:
            self.db.many("INSERT OR IGNORE INTO crm_seen(acc_id, chat, first_ts, fd_ts) VALUES(?,?,?,?)", new)
        old_fd = [(now, acc_id, c) for c in fd if c in known]
        if old_fd:
            self.db.many("UPDATE crm_seen SET fd_ts=? WHERE acc_id=? AND chat=?", old_fd)

    def _seen(self, acc_id: int) -> dict:
        return {r["chat"]: (r["first_ts"], r["fd_ts"])
                for r in self.db.all("SELECT chat, first_ts, fd_ts FROM crm_seen WHERE acc_id=?", (acc_id,))}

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
                 now: int | None = None, fd: set | None = None) -> dict:
        """-> items: [(chat, oxirgi yozishma, Push raqami)] — ⛓ zanjirda har lidga o'z navbatdagisi."""
        now = int(self.clock() if now is None else now)
        slot = slot if slot in SLOTS else "day"
        fd = fd or set()
        last, hist = self._history(acc_id)
        seen = self._seen(acc_id)
        chain = [p["id"] for p in self.chain(acc_id)] if self.chain_on() else None
        lo, hi = self.base.window(now)
        repeat = max(MIN_REPEAT, self.db.get_int("push_repeat_minutes"))
        idle = max(0, self.db.get_int("push_idle_minutes"))
        cold_n, cold_mode = self.cold_after(), self.cold_mode()
        today = day_start(now, self.tz)
        stat = {"rows": len(rows), "waiting": 0, "fd": 0, "new": 0, "window": 0, "got_before": 0, "done": 0,
                "cold": 0, "warm": 0, "repeated": 0, "busy": 0, "today": 0}
        keep = []
        for r in rows:
            c = r["chat"]
            if c in waiting or r["unread"] > 0:
                stat["waiting"] += 1                         # javob kutyapti — Push emas, javob kerak
                continue
            if c in fd:
                stat["fd"] += 1                              # hali FD'da (stavka) — hech narsa ketmaydi
                continue
            sn = seen.get(c)
            if sn is not None and (sn[0] >= today or sn[1] >= today):
                stat["new"] += 1                             # bugun kelgan yangi lid — o'sha kuni Push yo'q
                continue
            talk = self.talk_of(r, last)
            if not (lo <= talk <= hi):
                stat["window"] += 1                          # 🗓 davrdan tashqari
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
            if cold and not cold_mode:
                stat["cold"] += 1
                continue
            if cold_mode and not cold:
                stat["warm"] += 1                            # 🧊 Push — faqat javob bermaganlarga
                continue
            lp = last.get(c)
            if lp is not None and lp[0] > now - repeat * 60:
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
        n = self.limit()
        items = keep[:n] if n > 0 else keep
        groups = {"today": 0, "yesterday": 0, "week": 0, "older": 0}
        by_push: dict[int, int] = {}
        for _c, t, pid in items:
            groups["today" if t >= today else "yesterday" if t >= today - 86400 else
                   "week" if t >= today - 6 * 86400 else "older"] += 1
            by_push[pid] = by_push.get(pid, 0) + 1
        return {"items": items, "pool": len(keep), "stat": stat, "groups": groups, "limit": n,
                "by_push": dict(sorted(by_push.items())), "chain": chain}

    async def _audience(self, sess, acc: int, slot: str, push_id: int) -> dict:
        rows, capped, every = await self.lists(sess)
        waiting = {r["chat"] for r in await sess.chats("waiting")}
        fd = await self.fd_chats(sess)
        self.note_seen(acc, every, fd)
        aud = self.audience(acc, rows, waiting, slot, push_id, fd=fd)
        aud["capped"] = capped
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
        return self.base.estimate_minutes(n)

    # ------------------------------------------------------------ yuborish
    def stop(self) -> None:
        self._stop = True

    async def run(self, slot: str, pin_for=None) -> dict:
        """pin_for(akkaunt) -> ask_pin: CRM yangi qurilma uchun PIN so'rasa, egasidan so'raydigan funksiya."""
        if self.running:
            return {"error": "busy"}
        acc_id = self.account()
        chain = self.chain(acc_id) if self.chain_on() else None
        push = self.current() if chain is None else (chain[0] if chain else None)
        if push is None:
            return {"error": "no_push"}
        self.running, self._stop = True, False
        started = int(self.clock())
        st = {"sent": 0, "failed": 0, "total": 0, "why": "", "skipped": 0, "capped": False}
        if chain is not None:
            st["chain"] = {}                                 # ⛓ qaysi Push nechta lidga ketdi
        stats = {acc_id: st}
        run_id = int(self.db.run("INSERT INTO crm_runs(started_ts, slot, push_id, status) VALUES(?,?,?,'running')",
                                 (started, slot, push["id"])).lastrowid)
        # ovozli shablonning matni yo'q hisoblanadi (CRM o'zi shunday)
        texts_of = {p["id"]: bool(p["has_text"]) and p["kind"] != "voice" for p in (chain or [push])}

        def live() -> None:
            self.progress_text = f"{st['sent']}/{st['total']}" + (f" · ✖️ {st['failed']}" if st["failed"] else "")

        try:
            sess = self.hub.session(acc_id, pin_for(acc_id) if pin_for is not None else None)
            tids = {p["id"]: self.tpl(p["id"], acc_id) for p in (chain or [push])}
            if not tids[push["id"]]:
                st["why"] = "bu akkauntda shu Push shabloni yo'q — «➕ Yangi Push»"
                return self._finish(run_id, push, slot, stats)
            aud = await self._audience(sess, acc_id, slot, push["id"])
            items, st["capped"] = aud["items"], aud["capped"]
            st["total"] = len(items)
            live()
            drip_n, drip_m = self.base.drip()
            lo, hi = self.base.delays()
            idle = max(0, self.db.get_int("push_idle_minutes"))
            batch_start, batch_sent, errors, first = self.clock(), 0, 0, True
            checked, fresh = self.clock(), {}
            for chat, talk, pid in items:
                if self._stop:
                    break
                if not first:
                    if drip_n and batch_sent >= drip_n:
                        until = batch_start + drip_m * 60
                        if until > self.clock():
                            await self._sleep(until - self.clock())
                        batch_start, batch_sent = self.clock(), 0
                    else:
                        await self._sleep(random.uniform(lo, hi))
                    if self._stop:
                        break
                if idle and self.clock() - checked >= RECHECK:   # orada gaplashib qolganlar — o'tkaziladi
                    fresh = {r["chat"]: r for r in await sess.chats("all")}
                    checked = self.clock()
                now_row = fresh.get(chat)
                if now_row is not None and (now_row["unread"] > 0 or now_row["at"] > self.clock() - idle * 60):
                    st["skipped"] += 1
                    continue
                first = False
                try:
                    await sess.send_template(chat, tids[pid], send_key(acc_id, chat, pid), texts_of[pid])
                except CrmError as exc:
                    st["failed"] += 1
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
                errors = 0
                live()
        except CrmError as exc:
            st["why"] = str(exc)[:160]
        except asyncio.CancelledError:
            self._finish(run_id, push, slot, stats)
            raise
        except Exception as exc:
            log.exception("CRM Push")
            st["why"] = type(exc).__name__
        return self._finish(run_id, push, slot, stats)

    def _finish(self, run_id: int, push, slot: str, stats: dict) -> dict:
        self.running = False
        status = "stopped" if self._stop else "done"
        sent = sum(v["sent"] for v in stats.values())
        failed = sum(v["failed"] for v in stats.values())
        total = sum(v["total"] for v in stats.values())
        self.db.run("UPDATE crm_runs SET finished_ts=?, total=?, sent=?, failed=?, status=?, note=? WHERE id=?",
                    (int(self.clock()), total, sent, failed, status,
                     json.dumps({str(a): v for a, v in stats.items()}, ensure_ascii=False), run_id))
        self.last = {"run_id": run_id, "push_id": push["id"], "slot": slot, "status": status, "stats": stats}
        self.progress_text = ""
        return self.last
