"""🎬 Bot orqali tayyorlash (egasi, 2026-12-22: «video yasaydigan bot, ElevenLabs boti… qaysi botga kirib qilinishini
o'zim o'rgataman. U botda nimadir tugma chiqsa — uni menga yuboradi "qaysi biri?" deb, men unga o'rgataman»).

Siz qo'shgan xizmat botiga (video, ovoz yasaydigan) akkauntingiz — CRM'ga kiradigan o'sha akkaunt — siz bergan matn va
fayllarni yuboradi (pereslat belgisisiz). Keyin FAQAT o'sha botning yangi javoblariga qaraydi (boshqa hech qaysi chat
ochilmaydi, oldingi yozishmalar o'qilmaydi):
• tugmali xabar — sizga «qaysi birini bosay?» deb ko'rsatadi; tanlovingiz 🧠 eslab qolinadi — keyingi safar o'zi bosadi;
• oddiy xabar — holat qatorida ko'rinadi; javob kerak bo'lsa — ✍️ bilan yozasiz (🧠 eslab qolish mumkin);
• fayl (video, ovoz, кружок, rasm) — sizga yuboriladi: ✅ Shablon qilish yoki 🚀 Push qilish.
Bot 20 daqiqa jim tursa yoki 1 soat o'tsa — ish o'zi tugaydi. Botning xabarlari bazaga yozilmaydi: o'rganilgani —
faqat xabar «izi» (xesh), bosilgan tugma nomi va (siz xohlasangiz) javobingiz — shifrlangan."""
from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import re
import time

from . import ui
from .crm import NO_PIN, seal_text, unseal_text
from .panel_crm import (CRM_FIX, KEEP_NOTE, KIND_WORD, PENDING, PREVIEW_WAIT, SEND_AS, TFOLD, _LangR, _ask_slot,
                        _crm_err, _ready, _take, _tpl_folders, _tpl_head)
from .ui import Req, card, h, kb, nav, on_input, screen, title

log = logging.getLogger(__name__)

POLL = 3.0                                 # botning javobi shuncha soniyada bir tekshiriladi
GAP = 1.5                                  # botga yuborilgan narsalar orasida
SETTLE_QUIET, SETTLE_MAX = 5.0, 60.0       # /start dan keyin: bot shuncha jim bo'lsa — narsalaringiz yuboriladi
IDLE_MAX = 20 * 60                         # bot shuncha jim tursa — ish tugaydi
RUN_MAX = 60 * 60                          # bitta ish — ko'pi bilan 1 soat
ASK_MAX = 30 * 60                          # «qaysi birini bosay?» — egasi shuncha kutiladi
CLICK_WAIT = 20
MEDIA_MAX = 50 * 1024 * 1024
IN_MAX = 10                                # bir ishda botga ko'pi bilan shuncha narsa
LINES = 6                                  # holat xabarida oxirgi shuncha qator
USER_RE = re.compile(r"@?([A-Za-z][A-Za-z0-9_]{3,31})")

RUNS: dict[int, "Run"] = {}                # egasi -> ketayotgan ish (faqat xotirada)
INPUTS: dict[int, list] = {}               # egasi -> botga yuboriladiganlar (faqat xotirada)
RESULTS: dict[int, dict] = {}              # egasi -> {№: natija (fayl xotirada)}
RES_TTL = 2 * 3600


# ───────────────────────── saqlanadigan: botlar ro'yxati va o'rganilgani
def bots(ctx) -> list[str]:
    try:
        out = json.loads(ctx.db.get("svc_bots") or "[]")
    except ValueError:
        out = []
    return [b for b in out if isinstance(b, str) and b]


def _set_bots(ctx, names: list[str]) -> None:
    ctx.db.set("svc_bots", json.dumps(names))


def _lkey(bot: str) -> str:
    return f"svc_learn:{bot.lower()}"


def learned(ctx, bot: str) -> dict:
    try:
        d = json.loads(ctx.db.get(_lkey(bot)) or "{}")
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


def _learn(ctx, bot: str, sig: str, val: dict) -> None:
    d = learned(ctx, bot)
    d[sig] = val
    ctx.db.set(_lkey(bot), json.dumps(d, ensure_ascii=False))


def _sig(text: str, labels: list[str]) -> str:
    """Botning xabari «izi»: matn (raqamlarsiz — foizlar, vaqtlar o'zgaradi) + tugmalar. Bazaga — faqat xesh."""
    t = re.sub(r"\d+", "#", " ".join((text or "").split()).lower())[:120]
    return hashlib.sha256((t + "\x1f" + "\x1f".join(labels)).encode()).hexdigest()[:20]


def _short(t: str, n: int = 90) -> str:
    t = " ".join((t or "").split())
    return t if len(t) <= n else t[:n - 1] + "…"


def _kind_of(m) -> str | None:
    """Telethon xabari → CRM turi (voice, round, video, photo, file) yoki None (fayl yo'q)."""
    if getattr(m, "voice", None):
        return "voice"
    if getattr(m, "video_note", None):
        return "round"
    if getattr(m, "video", None) or getattr(m, "gif", None):
        return "video"
    if getattr(m, "photo", None):
        return "photo"
    if getattr(m, "audio", None):
        return "voice"
    if getattr(m, "document", None):
        return "file"
    return None


async def _buttons(m) -> list[tuple[int, int, str, str | None]]:
    """(qator, ustun, nomi, havola) — tugmalar (xabar matni o'qilmaydi)."""
    rows = getattr(m, "buttons", None)
    if rows is None and getattr(m, "reply_markup", None) is not None and hasattr(m, "get_buttons"):
        try:
            rows = await m.get_buttons()
        except Exception:                                  # noqa: BLE001
            rows = None
    out = []
    for i, row in enumerate(rows or []):
        for j, b in enumerate(row):
            out.append((i, j, (getattr(b, "text", "") or "").strip()[:60], getattr(b, "url", None)))
    return out


# ───────────────────────── ish
class Run:
    def __init__(self, ctx, uid: int, chat: int, lang: str, bot: str, inputs: list, client, clock=None, sleep=None):
        self.ctx, self.uid, self.chat, self.bot = ctx, uid, chat, bot
        self.R = _LangR(lang)
        self.inputs, self.client = list(inputs), client
        self.clock = clock or (lambda: time.time())
        self.sleep = sleep or (lambda s: asyncio.sleep(s))
        self.lines: list[str] = []
        self.ask: dict | None = None                        # «qaysi birini bosay?» kutilmoqda
        self.text_sig = ""                                  # oxirgi oddiy xabar izi (✍️ javob — 🧠 uchun)
        self.remember_text = False
        self.stopping = False
        self.done = False
        self.why = ""
        self.ent = None
        self.base = 0
        self.seen: dict[int, tuple] = {}
        self.got_media: set[int] = set()
        self.results = 0
        self.status_mid: int | None = None
        self.started = self.clock()
        self.idle_since = self.started
        self.task: asyncio.Task | None = None

    # ── holat xabari (bitta, joyida yangilanadi; ish tugasa — o'chadi)
    def note(self, line: str) -> None:
        self.lines = (self.lines + [line])[-LINES:]

    def _status_text(self) -> str:
        L = self.R.L
        head = (f"🎬 <b>@{h(self.bot)}</b> · " + (L("⏳ ishlayapti", "⏳ работает") if not self.done else
                                                  L("✅ tugadi", "✅ готово")))
        tail = L("<i>Bot nimadir so'rasa — ✍️ Javob yozish. Fayl kelsa — sizga yuboriladi.</i>",
                 "<i>Если бот что-то спросит — ✍️ Написать ответ. Файл придёт вам.</i>")
        return "\n".join([head, "<blockquote>" + "\n".join(f"• {x}" for x in self.lines or ["…"]) + "</blockquote>",
                          tail])

    def _status_kb(self):
        L = self.R.L
        return kb([(L("✍️ Javob yozish", "✍️ Написать ответ"), "xb:w"), (L("⏹ To'xtatish", "⏹ Остановить"), "xb:x")])

    async def show(self) -> None:
        bot = self.ctx.bot
        text, mk = self._status_text(), self._status_kb()
        if self.status_mid is not None:
            try:
                await bot.edit_message_text(text, chat_id=self.chat, message_id=self.status_mid, parse_mode="HTML",
                                            reply_markup=mk)
                return
            except Exception as exc:                       # noqa: BLE001 — «not modified» va h.k.
                if "not modified" in str(exc).lower():
                    return
                await self._drop(self.status_mid)
        try:
            sent = await bot.send_message(self.chat, text, parse_mode="HTML", reply_markup=mk)
            self.status_mid = sent.message_id
        except Exception as exc:                           # noqa: BLE001
            log.info("🎬 holat xabari: %s", type(exc).__name__)

    async def _drop(self, mid) -> None:
        try:
            await self.ctx.bot.delete_message(self.chat, mid)
        except Exception:                                  # noqa: BLE001
            pass

    # ── asosiy oqim
    async def go(self) -> None:
        L = self.R.L
        try:
            await self.show()
            self.ent = await self.client.get_entity(self.bot)
            last = await self.client.get_messages(self.ent, limit=1)
            self.base = last[0].id if last else 0
            if not last:                                   # bot bilan hali yozishma yo'q — avval /start
                await self.client.send_message(self.ent, "/start")
                self.note(L("▶️ /start bosildi — bot javobini kutyapman", "▶️ нажат /start — жду ответ бота"))
                await self.show()
                await self._settle()                       # bot til / menyu so'rasa — avval shu (sizdan so'raladi)
                if self.stopping:
                    return
            for p in self.inputs:
                await self._send(p)
                await self.sleep(GAP)
            self.note(L(f"📤 Botga yuborildi: {len(self.inputs)} ta", f"📤 Отправлено боту: {len(self.inputs)}"))
            await self.show()
            self.idle_since = self.clock()
            while not self.stopping:
                if await self._poll():
                    self.idle_since = self.clock()
                    await self.show()
                now = self.clock()
                if now - self.idle_since > IDLE_MAX:
                    self.why = L("bot 20 daqiqa jim turdi", "бот молчал 20 минут")
                    break
                if now - self.started > RUN_MAX:
                    self.why = L("1 soat o'tdi", "прошёл 1 час")
                    break
                await self.sleep(POLL)
        except asyncio.CancelledError:
            raise
        except Exception as exc:                           # noqa: BLE001
            log.info("🎬 ish: %s", type(exc).__name__)
            self.why = L(f"xato: {type(exc).__name__}", f"ошибка: {type(exc).__name__}")
        finally:
            await self._finish()

    async def _finish(self) -> None:
        L = self.R.L
        self.done = True
        if self.ask is not None and not self.ask["fut"].done():
            self.ask["fut"].set_result(None)
        if RUNS.get(self.uid) is self:
            RUNS.pop(self.uid, None)
        if self.status_mid is not None:
            await self._drop(self.status_mid)
        res = L(f"{self.results} ta fayl keldi", f"файлов пришло: {self.results}")
        why = f" ({self.why})" if self.why and not self.stopping else ""
        await ui.toast(self.ctx.bot, self.chat, f"🎬 @{h(self.bot)} — " + L("tugadi", "готово") + f": {res}{why}",
                       KEEP_NOTE)

    def stop(self) -> None:
        self.stopping = True
        if self.ask is not None and not self.ask["fut"].done():
            self.ask["fut"].set_result(None)

    async def _send(self, p: dict) -> None:
        if p["kind"] == "text":
            await self.client.send_message(self.ent, p["text"], parse_mode=None, link_preview=False)
            return
        f = io.BytesIO(p["data"])
        f.name = p.get("name") or {"voice": "voice.ogg", "round": "round.mp4", "video": "video.mp4",
                                   "photo": "photo.jpg"}.get(p["kind"], "file.bin")
        kw = {"voice": {"voice_note": True}, "round": {"video_note": True}, "video": {"supports_streaming": True},
              "file": {"force_document": True}}.get(p["kind"], {})
        await self.client.send_file(self.ent, f, caption=p.get("text") or None, parse_mode=None, **kw)

    async def _settle(self) -> None:
        """Bot javob berib bo'lguncha (SETTLE_QUIET soniya jim) — kelgan xabarlar ishlanadi."""
        t0 = last = self.clock()
        while not self.stopping and self.clock() - t0 < SETTLE_MAX:
            if await self._poll():
                last = self.clock()
                await self.show()
            elif self.clock() - last >= SETTLE_QUIET:
                return
            await self.sleep(min(POLL, 1.0))

    async def _poll(self) -> bool:
        """Botning yangi (yoki o'zgargan) xabarlari -> nimadir bo'ldimi."""
        msgs = await self.client.get_messages(self.ent, limit=10)
        fresh = sorted((m for m in msgs or [] if m.id > self.base and not getattr(m, "out", False)), key=lambda m: m.id)
        changed = False
        for m in fresh:
            if self.stopping:
                break
            ed = getattr(m, "edit_date", None)
            st = (ed.timestamp() if hasattr(ed, "timestamp") else ed, bool(getattr(m, "reply_markup", None)))
            if self.seen.get(m.id) == st:
                continue
            self.seen[m.id] = st
            changed = True
            await self._handle(m)
        return changed

    async def _handle(self, m) -> None:
        L = self.R.L
        btns = await _buttons(m)
        kind = _kind_of(m)
        if kind is not None and m.id not in self.got_media:
            self.got_media.add(m.id)
            await self._result(m, kind)
        if btns:
            await self._choose(m, btns)
            return
        if kind is None:
            text = (getattr(m, "message", "") or "").strip()
            self.note(f"🤖 «{h(_short(text))}»")
            self.text_sig = _sig(text, [])
            known = learned(self.ctx, self.bot).get(self.text_sig) or {}
            if "t" in known:                               # 🧠 shu savolga javob o'rgatilgan
                answer = unseal_text(known["t"])
                if answer:
                    await self.client.send_message(self.ent, answer, parse_mode=None, link_preview=False)
                    self.note(L("🧠 javobingiz o'zi yozildi", "🧠 ваш ответ отправлен сам"))

    async def _result(self, m, kind: str) -> None:
        """Botdan fayl keldi — sizga (✅ Shablon qilish, 🚀 Push qilish); fayl faqat xotirada."""
        from aiogram.types import BufferedInputFile
        L = self.R.L
        f = getattr(m, "file", None)
        size = getattr(f, "size", 0) or 0
        if size > MEDIA_MAX:
            self.note(L("⚠️ fayl 50 MB dan katta — olinmadi", "⚠️ файл больше 50 МБ — не взят"))
            return
        data = await self.client.download_media(m, file=bytes)
        if not data:
            return
        p = {"kind": kind, "text": (getattr(m, "message", "") or "").strip()[:4000] if kind != "file" else "",
             "data": data, "mime": getattr(f, "mime_type", "") or "", "name": getattr(f, "name", "") or ""}
        box = RESULTS.setdefault(self.uid, {})
        _gc(box)
        n = max(box, default=0) + 1
        box[n] = dict(p, ts=time.time(), bot=self.bot)
        self.results += 1
        self.note(L(f"📥 Fayl keldi: {L(*KIND_WORD.get(kind, KIND_WORD['file']))} (№{n})",
                    f"📥 Пришёл файл: {L(*KIND_WORD.get(kind, KIND_WORD['file']))} (№{n})"))
        meth, arg = SEND_AS.get(kind, ("send_document", "document"))
        mk = kb([(L("✅ Shablon qilish", "✅ В шаблон"), f"xb:sv:{n}"), (L("🚀 Push qilish", "🚀 В Пуш"), f"xb:pu:{n}")],
                [(L("🗑 Kerak emas", "🗑 Не нужно"), f"xb:dr:{n}")])
        cap = f"🎬 @{h(self.bot)} · №{n}"
        try:
            sent = await getattr(self.ctx.bot, meth)(self.chat, **{arg: BufferedInputFile(data, filename=p["name"] or
                                                                                       f"result{n}")},
                                                     **({} if kind == "round" else {"caption": cap,
                                                                                    "parse_mode": "HTML"}),
                                                     reply_markup=mk)
            box[n]["mid"] = sent.message_id
        except Exception as exc:                           # noqa: BLE001
            log.info("🎬 natija yuborilmadi: %s", type(exc).__name__)

    async def _choose(self, m, btns) -> None:
        """Tugmali xabar: o'rgatilgan bo'lsa — o'zi bosadi, bo'lmasa — sizdan so'raydi."""
        L = self.R.L
        labels = [t for _i, _j, t, _u in btns]
        text = (getattr(m, "message", "") or "").strip()
        sig = _sig(text, labels)
        known = (learned(self.ctx, self.bot).get(sig) or {}).get("b")
        if known in labels:
            await self._click(m, btns, labels.index(known), auto=True)
            return
        fut = asyncio.get_running_loop().create_future()
        self.ask = {"m": m, "btns": btns, "sig": sig, "fut": fut, "remember": True, "text": text, "mid": None}
        self.note(L("❓ Bot tugma chiqardi — sizdan so'rayapman", "❓ Бот показал кнопки — спрашиваю вас"))
        await self.show()
        await self._prompt()
        try:
            choice = await asyncio.wait_for(fut, ASK_MAX)
        except asyncio.TimeoutError:
            choice = None
            self.why = L("tugma tanlanmadi", "кнопку не выбрали")
            self.stopping = True
        finally:
            ask, self.ask = self.ask, None
            if ask and ask["mid"] is not None:
                await self._drop(ask["mid"])
        self.idle_since = self.clock()
        if choice is None or not 0 <= choice < len(btns):
            if not self.stopping:
                self.note(L("⏭ hech biri bosilmadi", "⏭ ничего не нажато"))
            return
        if ask["remember"]:
            _learn(self.ctx, self.bot, sig, {"b": labels[choice]})
        await self._click(m, btns, choice)

    async def _prompt(self) -> None:
        L = self.R.L
        a = self.ask
        lines = [L(f"🤖 <b>@{h(self.bot)}</b> tugma chiqardi:", f"🤖 <b>@{h(self.bot)}</b> показал кнопки:")]
        if a["text"]:
            lines.append(f"<blockquote>{h(a['text'][:700])}</blockquote>")
        urls = [(t, u) for _i, _j, t, u in a["btns"] if u]
        lines += [f"🔗 {h(t)}: {h(u)}" for t, u in urls]
        lines.append(L("<b>Qaysi birini bosay?</b>", "<b>Какую нажать?</b>"))
        rows = ui.grid([(("🔗 " if u else "") + (t or "…")[:40], f"xb:k:{n}") for n, (_i, _j, t, u) in enumerate(a["btns"])])
        rows.append([(L("🧠 Eslab qolish: ✅", "🧠 Запомнить: ✅") if a["remember"] else
                      L("🧠 Eslab qolish: ⬜", "🧠 Запомнить: ⬜"), "xb:rm")])
        rows.append([(L("⏭ Hech birini", "⏭ Ни одну"), "xb:k:-1"), (L("⏹ To'xtatish", "⏹ Остановить"), "xb:x")])
        text, mk = "\n".join(lines), kb(*rows)
        if a["mid"] is not None:
            try:
                await self.ctx.bot.edit_message_text(text, chat_id=self.chat, message_id=a["mid"], parse_mode="HTML",
                                                     reply_markup=mk, disable_web_page_preview=True)
                return
            except Exception:                              # noqa: BLE001
                pass
        try:
            sent = await self.ctx.bot.send_message(self.chat, text, parse_mode="HTML", reply_markup=mk,
                                                   disable_web_page_preview=True)
            a["mid"] = sent.message_id
        except Exception as exc:                           # noqa: BLE001
            log.info("🎬 savol yuborilmadi: %s", type(exc).__name__)

    async def _click(self, m, btns, n: int, auto: bool = False) -> None:
        L = self.R.L
        i, j, t, url = btns[n]
        if url:
            self.note(L(f"🔗 «{h(t)}» — havola, uni o'zingiz oching", f"🔗 «{h(t)}» — ссылка, откройте сами"))
            return
        try:
            await asyncio.wait_for(m.click(i, j), CLICK_WAIT)
        except Exception as exc:                           # noqa: BLE001 — bot javobni kechiktirsa ham bosilgan bo'ladi
            log.info("🎬 tugma: %s", type(exc).__name__)
        self.note((f"🧠 «{h(t)}» — " + L("o'zi bosdi", "нажал сам")) if auto else
                  (f"👆 «{h(t)}» — " + L("bosildi", "нажато")))

    async def answer_text(self, text: str) -> None:
        L = self.R.L
        await self.client.send_message(self.ent, text, parse_mode=None, link_preview=False)
        if self.remember_text and self.text_sig:
            _learn(self.ctx, self.bot, self.text_sig, {"t": seal_text(text)})
        self.note(L("✍️ javobingiz yuborildi", "✍️ ваш ответ отправлен") +
                  (L(" (🧠 eslab qolindi)", " (🧠 запомнено)") if self.remember_text and self.text_sig else ""))
        self.idle_since = self.clock()
        await self.show()


def _gc(box: dict) -> None:
    old = time.time() - RES_TTL
    for k in [k for k, v in box.items() if v.get("ts", 0) < old]:
        box.pop(k, None)


def _client(ctx):
    return ctx.crm.client_of(ctx.crm_pusher.account()) if ctx.crm is not None else None


# ───────────────────────── ekranlar
def _head(r: Req, sub: str = "") -> str:
    return title("🎬", r.L("BOT ORQALI TAYYORLASH", "ЧЕРЕЗ БОТА"), sub or r.L("video, ovoz — siz o'rgatgan bot",
                                                                            "видео, голос — бот, которого вы обучили"))


@screen("xb", "full")
async def svc_home(ctx, r: Req):
    a = r.args
    run = RUNS.get(r.uid)
    if a and a[0] in ("k", "rm", "x", "dr"):
        return await _action(ctx, r, run)
    if a and a[0] == "w":
        return _ask_text(r, run)
    if a and a[0] in ("sv", "sf", "pu"):
        return await _save(ctx, r)
    err = _ready(ctx, r)
    if err:
        return err
    names = bots(ctx)
    if a and a[0] == "add":
        ui.ask(r, "xbadd", "xb")
        return ui.join(_head(r), "", card([r.L("Botning username'ini yozing, masalan <code>@VideoMakerBot</code>.",
                                               "Напишите username бота, например <code>@VideoMakerBot</code>.")])), \
            kb([(r.L("✖️ Bekor qilish", "✖️ Отмена"), "xb")])
    if len(a) >= 2 and a[0] in ("b", "go", "cl", "fg", "del", "fx") and a[1].isdigit() and int(a[1]) < len(names):
        return await _bot_screen(ctx, r, int(a[1]), a[0])
    ui.WAIT.pop(r.uid, None)
    lines = [r.L("Siz qo'shgan botga (video, ovoz yasaydigan) akkauntingiz matn va fayllaringizni yuboradi.",
                 "Ваш аккаунт отправит тексты и файлы в добавленного вами бота (видео, голос)."),
             r.L("Bot tugma chiqarsa — sizdan «qaysi birini bosay?» deb so'raydi va 🧠 eslab qoladi: keyingi safar "
                 "o'zi bosadi.", "Если бот покажет кнопки — спросит «какую нажать?» и 🧠 запомнит: в следующий раз "
                 "нажмёт сам."),
             r.L("Bot fayl yuborsa — sizga keladi: ✅ Shablon qilish yoki 🚀 Push qilish.",
                 "Если бот пришлёт файл — он придёт вам: ✅ В шаблон или 🚀 В Пуш."),
             r.L("<i>Bot faqat o'sha botning yangi javoblariga qaraydi — boshqa chatlar ochilmaydi.</i>",
                 "<i>Смотрим только новые ответы этого бота — другие чаты не открываются.</i>")]
    if run is not None:
        lines += ["", r.L(f"⏳ Hozir ishlayapti: @{h(run.bot)}", f"⏳ Сейчас работает: @{h(run.bot)}")]
    rows = ui.grid([(f"🤖 @{n}"[:30], f"xb:b:{i}") for i, n in enumerate(names)])
    if run is not None:
        rows.append([(r.L("⏹ To'xtatish", "⏹ Остановить"), "xb:x")])
    rows.append([(r.L("➕ Bot qo'shish", "➕ Добавить бота"), "xb:add")])
    rows.append([(r.L("‹ 📎 Shablonlar", "‹ 📎 Шаблоны"), "xt"), (r.L("⌂ Menyu", "⌂ Меню"), "m")])
    if not names:
        lines += ["", r.L("Hali bot yo'q — ➕ Bot qo'shish.", "Ботов пока нет — ➕ Добавить бота.")]
    return ui.join(_head(r), "", card(lines)), kb(*rows)


@on_input("xbadd", "full")
async def svc_add(ctx, r: Req):
    m = USER_RE.fullmatch((r.text or "").strip().replace("https://t.me/", "").replace("t.me/", ""))
    if m is None:
        return r.L("⚠️ Username'ni yozing, masalan @VideoMakerBot", "⚠️ Напишите username, например @VideoMakerBot")
    name = m.group(1)
    client = _client(ctx)
    if client is not None:
        try:
            ent = await asyncio.wait_for(client.get_entity(name), PREVIEW_WAIT)
        except Exception:                                  # noqa: BLE001
            return r.L(f"⚠️ @{name} topilmadi — username'ni tekshiring", f"⚠️ @{name} не найден — проверьте username")
        if not getattr(ent, "bot", False):
            return r.L(f"⚠️ @{name} — bot emas", f"⚠️ @{name} — не бот")
    names = bots(ctx)
    if name.lower() not in (x.lower() for x in names):
        names.append(name)
        _set_bots(ctx, names)
    ui.WAIT.pop(r.uid, None)
    i = next(k for k, x in enumerate(names) if x.lower() == name.lower())
    return await _bot_screen(ctx, r, i, "b")


async def _bot_screen(ctx, r: Req, i: int, act: str):
    names = bots(ctx)
    bot = names[i]
    note = ""
    if act == "del":
        names.pop(i)
        _set_bots(ctx, names)
        ctx.db.set(_lkey(bot), "")
        INPUTS.pop(r.uid, None)
        r.args = []
        await ui.toast(ctx.bot, r.chat_id, r.L(f"🗑 @{bot} olib tashlandi", f"🗑 @{bot} убран"))
        return await svc_home(ctx, r)
    if act == "cl":
        INPUTS.pop(r.uid, None)
    if act == "fg":
        ctx.db.set(_lkey(bot), "")
        note = r.L("🧠 O'rganganlari unutildi", "🧠 Обученное забыто")
    if act == "go":
        return await _start(ctx, r, bot)
    items = INPUTS.setdefault(r.uid, [])
    if items and items[0].get("bot") != bot:               # boshqa bot uchun yig'ilgani — tashlanadi
        items.clear()
    ui.ask(r, "xbin", f"xb:b:{i}", i=str(i))
    n_learn = len([v for v in learned(ctx, bot).values() if v])
    lines = [r.L("Botga nima yuborilsin? <b>Matn, ovoz, video, кружок yoki rasm yuboring</b> — bir nechta bo'lsa, "
                 "ketma-ket (qaysi tartibda yuborsangiz, botga ham shunday ketadi).",
                 "Что отправить боту? <b>Пришлите текст, голос, видео, кружок или фото</b> — если несколько, по очереди "
                 "(в каком порядке пришлёте, так и уйдёт боту)."),
             r.L("Tayyor bo'lgach — ▶️ Botga yuborish.", "Когда готово — ▶️ Отправить боту.")]
    if items:
        lines += ["", r.L("Yuboriladi:", "Будет отправлено:")]
        lines += [f"{k}) {r.L(*KIND_WORD.get(p['kind'], KIND_WORD['file']))}"
                  + (f": <i>«{h(_short(p['text'], 60))}»</i>" if p.get("text") else "") for k, p in enumerate(items, 1)]
    if n_learn:
        lines += ["", r.L(f"🧠 Bot o'rgangan: {n_learn} ta qadam (o'zi bosadi / yozadi)",
                          f"🧠 Обучено шагов: {n_learn} (нажмёт / напишет сам)")]
    if note:
        lines += ["", note]
    rows = []
    if items:
        rows.append([(r.L(f"▶️ Botga yuborish ({len(items)})", f"▶️ Отправить боту ({len(items)})"), f"xb:go:{i}")])
        rows.append([(r.L("🧹 Tozalash", "🧹 Очистить"), f"xb:cl:{i}")])
    if n_learn:
        rows.append([(r.L("🧠 Unutish", "🧠 Забыть обученное"), f"xb:fg:{i}")])
    rows.append([(r.L("🗑 Botni olib tashlash", "🗑 Убрать бота"), f"xb:del:{i}"), (r.L("‹ Orqaga", "‹ Назад"), "xb")])
    return ui.join(_head(r, f"🤖 @{h(bot)}"), "", card(lines)), kb(*rows)


@on_input("xbin", "full")
async def svc_input(ctx, r: Req, i: str = "0"):
    names = bots(ctx)
    k = int(i) if str(i).isdigit() else -1
    if not 0 <= k < len(names):
        ui.WAIT.pop(r.uid, None)
        r.args = []
        return await svc_home(ctx, r)
    items = INPUTS.setdefault(r.uid, [])
    if len(items) >= IN_MAX:
        return r.L(f"⚠️ Bir martada {IN_MAX} tagacha", f"⚠️ За раз — до {IN_MAX}")
    p = await _take(ctx, r)
    if isinstance(p, str):
        return p
    items.append(dict(p, bot=names[k]))
    return await _bot_screen(ctx, r, k, "b")


async def _start(ctx, r: Req, bot: str):
    items = [x for x in INPUTS.get(r.uid) or [] if x.get("bot") == bot]
    if not items:
        return r.L("⚠️ Avval botga yuboriladigan narsani yuboring", "⚠️ Сначала пришлите, что отправить боту")
    if r.uid in RUNS:
        return r.L("⏳ Oldingi ish hali ketyapti — ⏹ To'xtatish yoki tugashini kuting",
                   "⏳ Предыдущая ещё идёт — ⏹ Остановить или дождитесь")
    client = _client(ctx)
    if client is None:
        return r.L("⚠️ Akkauntingiz hozir ulanmagan — ⚙️ → 📲 Akkauntlar", "⚠️ Аккаунт сейчас не подключён — ⚙️ → 📲")
    INPUTS.pop(r.uid, None)
    ui.WAIT.pop(r.uid, None)
    run = Run(ctx, r.uid, r.chat_id, r.lang, bot, items, client)
    RUNS[r.uid] = run
    run.task = asyncio.create_task(run.go())
    ui._bg.add(run.task)
    run.task.add_done_callback(ui._bg.discard)
    await ui.toast(ctx.bot, r.chat_id, r.L(f"🎬 @{h(bot)} ga yuboryapman — javoblari shu chatga keladi",
                                           f"🎬 Отправляю @{h(bot)} — ответы придут сюда"))
    r.args = []
    return await svc_home(ctx, r)


async def _action(ctx, r: Req, run: Run | None):
    """Savol xabaridagi tugmalar: xb:k:<n> — shu tugma; xb:rm — 🧠; xb:x — to'xtatish; xb:dr:<№> — natijani o'chirish."""
    a = r.args
    if a[0] == "dr":
        box = RESULTS.get(r.uid) or {}
        box.pop(int(a[1]) if len(a) >= 2 and a[1].isdigit() else -1, None)
        await _del(ctx, r)
        return None
    if run is None or run.done:
        await _del(ctx, r)
        await ui.toast(ctx.bot, r.chat_id, r.L("ℹ️ Bu ish allaqachon tugagan", "ℹ️ Эта задача уже завершена"))
        return None
    if a[0] == "x":
        run.stop()
        RUNS.pop(r.uid, None)
        if getattr(r, "message", None) is not None and r.message.message_id in (run.status_mid, (run.ask or {}).get("mid")):
            return None                                    # holat / savol xabaridan — ular o'zi o'chadi
        r.args = []
        return await svc_home(ctx, r)
    if run.ask is None:
        await _del(ctx, r)
        return None
    if a[0] == "rm":
        run.ask["remember"] = not run.ask["remember"]
        await run._prompt()
        return None
    n = int(a[1]) if len(a) >= 2 and a[1].lstrip("-").isdigit() else -1
    if not run.ask["fut"].done():
        run.ask["fut"].set_result(n)
    return None


async def _del(ctx, r: Req) -> None:
    if getattr(r, "message", None) is not None:
        try:
            await ctx.bot.delete_message(r.chat_id, r.message.message_id)
        except Exception:                                  # noqa: BLE001
            pass


def _ask_text(r: Req, run: Run | None):
    if run is None or run.done:
        return r.L("ℹ️ Hozir ish yo'q", "ℹ️ Сейчас задачи нет")
    ui.ask(r, "xbt", "xb")
    run.remember_text = False
    if getattr(r, "message", None) is not None and r.message.message_id == run.status_mid:
        run.status_mid = None                              # holat xabari panelga aylanadi — keyingisi yangidan
    return ui.join(_head(r, f"🤖 @{h(run.bot)}"), "", card([
        r.L("Botga javobni yozing — aynan shunday ketadi.", "Напишите ответ боту — уйдёт ровно так."),
        r.L("<i>Holat xabarida — botning oxirgi yozgani.</i>", "<i>В сообщении статуса — что бот написал последним.</i>")])), \
        kb([(r.L("🧠 Eslab qolish: ⬜", "🧠 Запомнить: ⬜"), "xbw")], [(r.L("✖️ Bekor qilish", "✖️ Отмена"), "xb")])


@screen("xbw", "full")
async def svc_remember(ctx, r: Req):
    """✍️ ekranidagi 🧠 (xb:wr → xbw) — bu savolga javob keyingi safar o'zi yozilsinmi."""
    run = RUNS.get(r.uid)
    if run is None:
        return await svc_home(ctx, r)
    run.remember_text = not run.remember_text
    ui.ask(r, "xbt", "xb")
    return ui.join(_head(r, f"🤖 @{h(run.bot)}"), "", card([
        r.L("Botga javobni yozing — aynan shunday ketadi.", "Напишите ответ боту — уйдёт ровно так."),
        r.L("🧠 Bot shu savolni yana bersa — bu javob o'zi yoziladi.", "🧠 Если бот снова спросит это — ответ уйдёт сам.")
        if run.remember_text else ""])), \
        kb([(r.L("🧠 Eslab qolish: ✅", "🧠 Запомнить: ✅") if run.remember_text else
             r.L("🧠 Eslab qolish: ⬜", "🧠 Запомнить: ⬜"), "xbw")], [(r.L("✖️ Bekor qilish", "✖️ Отмена"), "xb")])


@on_input("xbt", "full")
async def svc_text(ctx, r: Req):
    run = RUNS.get(r.uid)
    text = (r.text or "").strip()
    if run is None or run.done:
        ui.WAIT.pop(r.uid, None)
        r.args = []
        return await svc_home(ctx, r)
    if not text:
        return r.L("⚠️ Javobni matn bilan yozing", "⚠️ Напишите ответ текстом")
    ui.WAIT.pop(r.uid, None)
    try:
        await run.answer_text(text)
    except Exception as exc:                               # noqa: BLE001
        return r.L(f"⚠️ Yuborilmadi ({type(exc).__name__})", f"⚠️ Не отправлено ({type(exc).__name__})")
    r.args = []
    return await svc_home(ctx, r)


# ───────────────────────── natija → ✅ shablon (📎 papkasi, nomi) yoki 🚀 Push
async def _save(ctx, r: Req):
    a = r.args
    box = RESULTS.get(r.uid) or {}
    _gc(box)
    n = int(a[1]) if len(a) >= 2 and a[1].isdigit() else -1
    p = box.get(n)
    if p is None:
        return r.L("⚠️ Bu fayl eskirgan — botdan qaytadan oling", "⚠️ Файл устарел — получите у бота заново")
    err = _ready(ctx, r)
    if err:
        return err
    clean = {k: p[k] for k in ("kind", "text", "data", "mime", "name")}
    if a[0] == "pu":                                       # 🚀 Push: 🌅/☀️/🌙 → «Nechta lidga?»
        return _ask_slot(r, clean)
    if a[0] == "sf" and len(a) >= 3 and a[2].isdigit():
        folders = TFOLD.get(r.uid) or []
        fi = int(a[2])
        if not 0 <= fi < len(folders):
            r.args = ["sv", str(n)]
            return await _save(ctx, r)
        key, label = folders[fi]
        PENDING[r.uid] = clean
        ui.ask(r, "xtname", f"xt:f:{fi}", folder=key, label=label, i=str(fi))
        return ui.join(_tpl_head(r, label), "", card([
            r.L(f"✅ {r.L(*KIND_WORD.get(p['kind'], KIND_WORD['file']))} · №{n}",
                f"✅ {r.L(*KIND_WORD.get(p['kind'], KIND_WORD['file']))} · №{n}"),
            "", r.L("Endi shablon <b>nomini</b> yozing (80 belgigacha) — CRM'da shu nom bilan ko'rinadi.",
                    "Теперь напишите <b>название</b> шаблона (до 80 символов) — так он будет называться в CRM.")])), \
            kb([(r.L("✖️ Bekor qilish", "✖️ Отмена"), "xb")])
    tok = NO_PIN.set(True)
    try:
        folders = await asyncio.wait_for(_tpl_folders(ctx), PREVIEW_WAIT)
    except Exception as exc:                               # noqa: BLE001
        return ui.join(_head(r), "", card([_crm_err(r, exc), r.L(*CRM_FIX)])), \
            kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), f"xb:sv:{n}")], nav(r, "xb"))
    finally:
        NO_PIN.reset(tok)
    TFOLD[r.uid] = folders
    rows = ui.grid([("📁 " + label[:28], f"xb:sf:{n}:{i}") for i, (_k, label) in enumerate(folders)])
    rows.append([(r.L("✖️ Bekor qilish", "✖️ Отмена"), "xb")])
    return ui.join(_head(r, r.L(f"✅ shablon · №{n}", f"✅ шаблон · №{n}")), "", card([
        r.L("Qaysi 📁 papkaga qo'shay?", "В какую 📁 папку добавить?")])), kb(*rows)
