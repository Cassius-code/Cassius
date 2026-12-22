"""🗄 Chatni o'chirgan / bloklagan lidlar — CRM'da «Архив»ga (egasi, 2026-12-22: «lidlar ba'zilari bloklaydi yoki chatni
o'chirib yuboradi — ularni arxivga tiqish kerak bo'ladi»).

Har soatda bot har sherikning CRM'idagi «Все» ro'yxatiga qaraydi. CRM o'zi «chatni o'chirgan / bloklagan» deb belgilagan
(data-gone) chatlarni CRM'ning o'z «В архив» tugmasi bilan (archive-blocked) arxivga o'tkazadi — CRM'da qo'lda bosilgandek.
Chat ochilmaydi, yozishmalar o'qilmaydi, «o'qildi» qilinmaydi, lidga hech narsa ketmaydi. Bir martada ko'pi bilan
MAX_RUN ta, oraliq bilan. CRM rad etsa — o'sha chat bir kun qayta urinilmaydi. Arxivdagilarga Push baribir ketmaydi.
⚙️ Push sozlamalarida o'chirib qo'yish mumkin (crm_tidy_off).
"""
from __future__ import annotations

import asyncio
import logging
import random
import time
from datetime import datetime

from .context import ACTOR
from .crm import NO_PIN, CrmError

log = logging.getLogger("crm_tidy")

EVERY = 60 * 60                  # har soatda
FIRST = 10 * 60                  # bot ishga tushgandan keyin birinchi marta
MAX_RUN = 20                     # bir martada ko'pi bilan shuncha chat
GAP = (2.0, 4.0)                 # chatlar orasida (soniya) — CRM'da qo'lda bosilgandek
RETRY_AFTER = 24 * 3600          # CRM rad etgan chat — shuncha vaqt qayta urinilmaydi
STOP = (401, 403, 423)           # kirish yo'q / pauza — bu safar to'xtaydi


class CrmTidy:
    def __init__(self, ctx, clock=time.time, sleep=asyncio.sleep):
        self.ctx, self.db, self.clock, self._sleep = ctx, ctx.db, clock, sleep
        self.refused: dict[tuple[int, str], float] = {}     # (akkaunt, chat) -> qachon rad etilgan (faqat xotirada)
        self._lock = asyncio.Lock()

    def off(self) -> bool:
        return self.db.flag("crm_tidy_off")

    def _day(self) -> str:
        return datetime.fromtimestamp(self.clock(), self.ctx.tz).strftime("%Y-%m-%d")

    def today(self, acc: int) -> int:
        """🔄 Lidlar uchun: bugun shu akkauntda nechta chat arxivga o'tkazildi."""
        raw = self.db.get(f"crm_tidy_day:{acc}") or ""
        day, _, n = raw.partition("=")
        return int(n) if day == self._day() and n.isdigit() else 0

    def _count(self, acc: int, n: int) -> None:
        if n:
            self.db.set(f"crm_tidy_day:{acc}", f"{self._day()}={self.today(acc) + n}")

    async def run_once(self) -> dict[int, int]:
        """-> {akkaunt: nechta arxivga o'tkazildi}."""
        ctx = self.ctx
        cp, hub = getattr(ctx, "crm_pusher", None), getattr(ctx, "crm", None)
        if cp is None or hub is None or self.off() or not self.db.get("crm_bot"):
            return {}
        out: dict[int, int] = {}
        async with self._lock:
            tok, act = NO_PIN.set(True), ACTOR.set(None)    # fondagi ish — PIN so'ramaydi
            try:
                for acc in cp.accounts():
                    if hub.client_of(acc) is None:
                        continue
                    try:
                        out[acc] = await self._account(hub.session(acc), acc)
                    except (CrmError, asyncio.TimeoutError, OSError) as exc:
                        log.info("🗄 akkaunt %s: %s", acc, type(exc).__name__)
            finally:
                NO_PIN.reset(tok)
                ACTOR.reset(act)
        return out

    async def _account(self, sess, acc: int) -> int:
        now = self.clock()
        self.refused = {k: t for k, t in self.refused.items() if now - t < RETRY_AFTER}
        rows = await sess.chats("all")
        gone = [r["chat"] for r in rows if r.get("gone") and (acc, r["chat"]) not in self.refused]
        done = 0
        for i, chat in enumerate(gone[:MAX_RUN]):
            if i:
                await self._sleep(random.uniform(*GAP))
            try:
                await sess.call("POST", f"/chats/{chat}/archive-blocked", js={})
            except CrmError as exc:
                if exc.status in STOP:
                    log.info("🗄 to'xtadi: %s", exc.status)
                    break
                self.refused[(acc, chat)] = self.clock()
                log.info("🗄 rad etildi: %s", exc.status)
                continue
            done += 1
        self._count(acc, done)
        if gone:
            log.info("🗄 akkaunt %s: o'chirgan/bloklagan %d, arxivga %d", acc, len(gone), done)
        return done

    async def loop(self) -> None:
        await self._sleep(FIRST)
        while True:
            try:
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("🗄 arxivga o'tkazish")
            await self._sleep(EVERY)
