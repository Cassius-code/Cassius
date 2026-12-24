"""🩺 CRM nazorati (egasi, 2026-12-21: «CRM'da nimadir o'zgarsa, bot skeletni olib ko'rib menga xabar bersin — bot ishlamay
qoladigan darajada bo'lsa»).

Har 30 daqiqada bot CRM'ni o'zi tekshiradi — hech narsa yubormaydi, hech narsa o'zgartirmaydi:
  • ishlash: chatlar ro'yxati o'qiladimi (vaqtlari bilan), statuslar, «javob kutyapti» va FD ro'yxatlari, smena holati,
    shablon papkalari va shablonlar katalogi — bot Push, ▶️ Start, ⏱ Avto-dojim va 📎 Shablonlar uchun foydalanadigan
    narsalar (egasi, 2026-12-25: CRM xaritasi bo'yicha Push, shablon va smena qismlari ham kuzatilsin);
  • skelet: CRM sahifasidagi dastur fayllari (chats*.js) ro'yxati va versiyalari. O'zgarsa (CRM yangilangan) — fayllar
    olinib, bot foydalanadigan CRM yo'llari (yuborish, shablonlar, fayl yuklash…) hali ham bormi — tekshiriladi.
Bot ishlamay qoladigan narsa topilsa — egalariga bitta ⚠️ xabar (👌 bilan), tuzalsa — ✅. Tarmoq uzilishi kabi
o'tkinchi xatolar ikki marta ketma-ket (≈1 soat) bo'lsagina aytiladi. Lid ismi, kodi va yozishmalari o'qilmaydi:
faqat ro'yxatlar o'qiladimi-yo'qmi va sonlari.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time

from .crm import NO_PIN, CrmError, NoChats, parse_rows

log = logging.getLogger("crm_watch")

EVERY = 30 * 60                 # har shuncha soniyada
FIRST = 3 * 60                  # bot ishga tushgandan keyin birinchi tekshiruv
JS_EVERY = 24 * 3600            # skelet o'zgarmasa ham — kuniga bir marta dastur fayllari qayta ko'riladi
TRANSIENT_N = 2                 # o'tkinchi xato shuncha marta ketma-ket bo'lsa — aytiladi
STRUCT = (400, 404, 405, 410, 422)   # CRM shu manzilni bilmaydi / so'rovni tanimaydi — o'zgargan

# Bot foydalanadigan CRM yo'llari — CRM'ning o'z dasturida (chats*.js) bo'lishi kerak. Yo'qolsa — shu ish to'xtaydi.
NEEDLES = (
    ("/chats/list", "chats", "chatlar ro'yxati — 📣 Push va ⏱ Avto-dojim", "список чатов — 📣 Пуш и ⏱ Авто-дожим"),
    ("/catalog/send", "tsend", "shablon yuborish — 📣 Push va ⏱ Avto-dojim", "отправка шаблона — 📣 Пуш и ⏱ Авто-дожим"),
    ("/send", "send", "matn yuborish — ⏱ 2-matn va 📱 APK", "отправка текста — ⏱ 2-й текст и 📱 APK"),
    ("/catalog", "catalog", "shablonlar katalogi — 📎 Shablonlar", "каталог шаблонов — 📎 Шаблоны"),
    ("tpl/feed", "feed", "shablon papkalari — 📚 Push'lar", "папки шаблонов — 📚 Пуши"),
    ("tpl/folders", "folders", "papka ochish — ➕ Yangi Push", "создание папки — ➕ Новый Пуш"),
    ("templates/files", "files", "fayl yuklash — ➕ Yangi Push (video, ovoz)", "загрузка файла — ➕ Новый Пуш (видео, голос)"),
    ("/chats/templates", "tpl", "shablon qo'shish — ➕ Yangi Push, 📎 Shablonlar", "добавление шаблона — ➕ Новый Пуш, 📎 Шаблоны"),
    ("/archive-blocked", "arch", "«В архив» — 🗄 Avto-arxiv (o'chirgan / bloklagan lidlar)",
     "«В архив» — 🗄 Авто-архив (удалившие / заблокировавшие)"),
    ("/api/v1/shifts/", "shift", "smena tugmalari — ▶️ Start va 📱 APK'dagi smena buyruqlari",
     "кнопки смены — ▶️ Старт и команды смены 📱 APK"),
)
WHAT = {                        # ishlash tekshiruvlari: kalit -> (uz, ru)
    "login": ("CRM'ga kirib bo'lmayapti", "не удаётся войти в CRM"),
    "chats_http": ("chatlar ro'yxatini CRM bermayapti — 📣 Push va ⏱ Avto-dojim ishlamaydi",
                   "CRM не отдаёт список чатов — 📣 Пуш и ⏱ Авто-дожим не работают"),
    "chats_parse": ("chatlar ro'yxati o'qilmayapti (CRM sahifasi o'zgargan) — 📣 Push va ⏱ Avto-dojim ishlamaydi",
                    "список чатов не читается (страница CRM изменилась) — 📣 Пуш и ⏱ Авто-дожим не работают"),
    "chats_time": ("chatlarning vaqti o'qilmayapti — Push tartibi va «yaqinda gaplashgan» qoidasi buziladi",
                   "не читается время чатов — ломается порядок Пуша и правило «недавно общались»"),
    "statuses": ("lid statuslari o'qilmayapti — 🏷 Statuslar ishlamaydi", "не читаются статусы лидов — 🏷 Статусы не работают"),
    "waiting": ("«javob kutyapti» ro'yxati ochilmayapti — Push javob kutayotganlarni ajrata olmaydi",
                "не открывается «ждут ответа» — Пуш не отличит ждущих ответа"),
    "fd": ("FD papkasi ochilmayapti — Push FD'dagi (stavkadagi) lidlarni ajrata olmaydi",
           "не открывается папка FD — Пуш не отличит лидов в FD (ставка)"),
    "shift": ("smena holati o'qilmayapti — ▶️ Start va 📱 APK'dagi smena buyruqlari ishlamaydi",
              "не читается состояние смены — ▶️ Старт и команды смены 📱 APK не работают"),
    "folders": ("shablon papkalari o'qilmayapti — ➕ Yangi Push va 📎 Shablonlar ishlamaydi",
                "не читаются папки шаблонов — ➕ Новый Пуш и 📎 Шаблоны не работают"),
    "catalog": ("shablonlar katalogi o'qilmayapti — 📎 Shablonlar va ⏱ shablon tanlash ishlamaydi",
                "не читается каталог шаблонов — 📎 Шаблоны и выбор шаблона ⏱ не работают"),
}


def _assets(html: str) -> list[str]:
    """CRM sahifasidagi dastur va uslub fayllari (manzil + versiya) — skeletning «barmoq izi»."""
    out = re.findall(r'<script[^>]+src="([^"]+)"', html, re.I) + re.findall(r'<link[^>]+href="([^"]+\.css[^"]*)"', html, re.I)
    return sorted(set(out))


class CrmWatch:
    def __init__(self, ctx, clock=time.time, sleep=asyncio.sleep):
        self.ctx, self.db, self.clock, self._sleep = ctx, ctx.db, clock, sleep
        self.fails: dict[str, int] = {}          # o'tkinchi xatolar: kalit -> necha marta ketma-ket
        self.last: dict | None = None            # oxirgi tekshiruv: {"ts", "ok", "problems": [(kalit, uz, ru)], "note"}
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------ holat (bazada — faqat kalitlar va sonlar)
    def _state(self) -> dict:
        try:
            v = json.loads(self.db.get("crm_watch") or "{}")
            return v if isinstance(v, dict) else {}
        except ValueError:
            return {}

    def _save(self, st: dict) -> None:
        self.db.set("crm_watch", json.dumps(st, ensure_ascii=False, separators=(",", ":")))

    # ------------------------------------------------------------ tekshiruv
    async def check(self, force_js: bool = False) -> dict:
        """-> {"ts", "ok", "problems", "note"}. ok=None — tekshirib bo'lmadi (CRM ulanmagan / PIN kerak)."""
        async with self._lock:
            res = await self._check(force_js)
            self.last = res
            return res

    async def _check(self, force_js: bool) -> dict:
        ctx, now = self.ctx, int(self.clock())
        cp, hub = ctx.crm_pusher, ctx.crm
        if hub is None or cp is None or not self.db.get("crm_bot"):
            return {"ts": now, "ok": None, "problems": [], "note": "no_crm"}
        acc = cp.shared()
        if hub.client_of(acc) is None:
            return {"ts": now, "ok": None, "problems": [], "note": "no_acc"}
        st = self._state()
        base = st.get("base") or {}
        note = ""
        hard: list[str] = []                     # aniq buzilgan (darhol aytiladi)
        soft: list[str] = []                     # o'tkinchi bo'lishi mumkin (ketma-ket bo'lsa aytiladi)
        tok = NO_PIN.set(True)                   # tekshiruv PIN so'ramaydi — eslab qolingani bo'lmasa, o'tkaziladi
        try:
            sess = hub.session(acc)
            # 1) chatlar ro'yxati (kirish ham shu yerda)
            try:
                html = await sess.call("GET", "/chats/list?folder=all&q=&status=&tag=&pick=&view=&who=&open=", text=True)
            except CrmError as exc:
                if exc.status == 0 and "PIN" in str(exc):
                    return {"ts": now, "ok": None, "problems": [], "note": "pin"}
                (hard if exc.status in STRUCT else soft).append("login" if exc.status == 0 else "chats_http")
                html = None
            except (asyncio.TimeoutError, OSError):
                soft.append("login")
                html = None
            if html is not None:
                rows = parse_rows(html)
                if rows:
                    base["rows"] = 1
                    if sum(1 for r in rows if r["at"] > 0) * 2 < len(rows):
                        hard.append("chats_time")
                elif base.get("rows") and len(html.strip()) > 300:
                    hard.append("chats_parse")       # sahifa bor, lekin birorta chat tanilmadi
                # 2) statuslar (kirganda chatlar sahifasidan olinadi)
                if sess.status_opts:
                    base["statuses"] = 1
                elif base.get("statuses"):
                    hard.append("statuses")
                # 3) «javob kutyapti»
                try:
                    await sess.chats("waiting")
                except CrmError as exc:
                    (hard if exc.status in STRUCT else soft).append("waiting")
                # 3b) FD — ochilmasa, Push FD'dagi lidlarni bilmaydi (bot uni bo'sh deb oladi)
                try:
                    await sess.chats("fd")
                except CrmError as exc:
                    (hard if exc.status in STRUCT or exc.status == 403 else soft).append("fd")
                # 3c) smena holati — ▶️ Start va 📱 APK smena buyruqlari shunga qaraydi
                try:
                    j = await sess.call("GET", "/api/v1/shifts/me")
                    if not isinstance(j, dict) or "shift" not in j:
                        hard.append("shift")
                except CrmError as exc:
                    (hard if exc.status in STRUCT else soft).append("shift")
                # 4) shablon papkalari
                try:
                    j = await sess.call("GET", "/chats/tpl/chats")
                    if not isinstance(j, dict) or not isinstance(j.get("items"), list):
                        hard.append("folders")
                except CrmError as exc:
                    (hard if exc.status in STRUCT else soft).append("folders")
                # 5) katalog
                try:
                    await sess.catalog()
                except NoChats:
                    pass
                except CrmError as exc:
                    (hard if exc.status in STRUCT or exc.status == 0 else soft).append("catalog")
                # 6) skelet — dastur fayllari o'zgargan bo'lsa (yoki kuniga bir marta), yo'llar tekshiriladi
                try:
                    await self._skeleton(sess, st, now, force_js, hard)
                except (CrmError, asyncio.TimeoutError, OSError) as exc:
                    log.info("CRM skeleti olinmadi: %s", type(exc).__name__)
            # CRM'da pauza (tanaffus) yoki smena yo'q — ro'yxat berilmasligi xato emas (egasi, 2026-12-22: «CRM'da pauza
            # qilsam, bot "CRM ishlamayapti" deyapti»). Faqat CRM dasturi o'zgargani (js:…) aytiladi.
            if [k for k in hard + soft if not k.startswith("js:")]:
                shift = await sess.shift()
                if shift in ("paused", "off"):
                    hard = [k for k in hard if k.startswith("js:")]
                    soft = []
                    self.fails.clear()
                    note = shift
        except (asyncio.TimeoutError, OSError):
            soft.append("login")
        finally:
            NO_PIN.reset(tok)
        # o'tkinchilar: ketma-ket TRANSIENT_N marta bo'lsa — aytiladi
        for k in list(self.fails):
            if k not in soft:
                self.fails.pop(k)
        for k in soft:
            self.fails[k] = self.fails.get(k, 0) + 1
        keys = list(dict.fromkeys(hard + [k for k in soft if self.fails[k] >= TRANSIENT_N]))
        problems = [(k,) + self._text(k, st) for k in keys]
        st["base"] = base
        self._save(st)
        res = {"ts": now, "ok": not problems, "problems": problems,
               "note": note or ("soft" if soft and not problems else "")}
        await self._notify(res, st)
        return res

    async def _skeleton(self, sess, st: dict, now: int, force: bool, hard: list[str]) -> None:
        page = await sess.call("GET", "/chats", text=True)
        assets = _assets(page if isinstance(page, str) else "")
        if not assets:
            return                                 # sahifa boshqacha keldi — bu safar o'tkaziladi
        fp = hashlib.sha256("\n".join(assets).encode()).hexdigest()[:16]
        changed = fp != st.get("fp")
        if not (force or changed or now - int(st.get("js_ts") or 0) >= JS_EVERY):
            hard.extend(f"js:{k}" for k in st.get("js_bad") or [])
            return
        code = []
        for src in assets:
            name = src.split("?")[0].rsplit("/", 1)[-1]
            if not (name.startswith("chats") and name.endswith(".js")):
                continue
            path = src if src.startswith("/") else "/" + src.split("://", 1)[-1].split("/", 1)[-1]
            body = await sess.call("GET", path, text=True)
            code.append(body if isinstance(body, str) else "")
        if not code:
            return                                 # dastur fayllari topilmadi — o'tkaziladi (yolg'on xabar bermaslik)
        js = "\n".join(code)
        bad = [k for needle, k, _u, _r in NEEDLES if needle not in js]
        if changed and st.get("fp"):
            log.info("CRM yangilangan (skelet o'zgardi): %s → %s, yo'qolgan yo'llar: %s", st.get("fp"), fp, bad or "yo'q")
        st.update(fp=fp, js_ts=now, js_bad=bad, assets=len(assets))
        hard.extend(f"js:{k}" for k in bad)

    @staticmethod
    def _text(k: str, st: dict) -> tuple[str, str]:
        if k.startswith("js:"):
            n = next((x for x in NEEDLES if x[1] == k[3:]), None)
            if n is not None:
                return (f"CRM dasturida «{n[0]}» yo'li yo'q — {n[2]} ishlamasligi mumkin",
                        f"в программе CRM нет пути «{n[0]}» — может не работать: {n[3]}")
        return WHAT.get(k, (k, k))

    # ------------------------------------------------------------ xabar (faqat o'zgarganda)
    async def _notify(self, res: dict, st: dict) -> None:
        bad = sorted(k for k, _u, _r in res["problems"])
        told = sorted(st.get("told") or [])
        if bad == told:
            return
        st["told"] = bad
        self._save(st)
        n = self.ctx.notifier
        ids = self.ctx.crm_pusher.people()
        if not ids or n is None:
            return
        from .context import tr
        from .ui import kb
        key = f"cw:{res['ts']}"
        if bad:
            new = [p for p in res["problems"] if p[0] not in told]
            body = "\n".join(f"• {tr(u, r)}" for _k, u, r in res["problems"])

            def build():
                return (tr("⚠️ <b>CRM o'zgardi — bot ishlamay qolishi mumkin</b>\n", "⚠️ <b>CRM изменилась — бот может "
                                                                                 "перестать работать</b>\n") + body
                        + tr("\n\nBot tekshirishda davom etadi va tuzalsa ✅ deb yozadi. Tuzatish kerak bo'lsa — shu "
                             "xabarni Claude'ga yuboring (unda lidlar haqida hech narsa yo'q).",
                             "\n\nБот продолжает проверять и напишет ✅, когда починится. Если нужна правка — "
                             "перешлите это сообщение Claude (в нём ничего о лидах).")
                        + f"\n<code>crm-watch {res['ts']} {' '.join(k for k, *_x in new) or '-'} fp={st.get('fp', '-')}</code>",
                        kb([("👌 OK", f"qn:{key}")]))
        else:
            def build():
                return (tr("✅ <b>CRM yana joyida</b> — bot tekshirgan hamma narsa ishlayapti.",
                           "✅ <b>CRM снова в порядке</b> — всё, что бот проверяет, работает."), kb([("👌 OK", f"qn:{key}")]))
        try:
            await n.send_keyed(ids, build, key=key)
        except Exception:
            log.exception("CRM nazorati xabari")

    # ------------------------------------------------------------ fon
    async def loop(self) -> None:
        await self._sleep(FIRST)
        while True:
            try:
                await self.check()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("CRM nazorati")
            await self._sleep(EVERY)
