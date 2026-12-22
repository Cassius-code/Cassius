"""📣 Push paneli — CRM orqali (egasi, 2026-12-08). Push xabari — CRM'dagi alohida «PUSH» papkasidagi shablon (video,
ovoz, кружок, rasm, fayl yoki matn — egasi botga yuboradi, bot CRM'ga qo'shadi). Kimga — eski Push qoidalari: lid
qachon yozgani (🌅 / ☀️ / 🌙, davr, baza, jim turish, takror), 🏷 lid statuslari tugma bilan. Akkaunt — bitta.
Har bo'lim alohida (egasi, 2026-12-09): 📣 Push — faqat Push; 📎 Shablonlar — bosh menyuda, o'z bo'limi (oddiy
shablonlar, «Мои»); 🔗 CRM ulanishi (bot, akkaunt, kirishni tekshirish) — ⚙️ Sozlamalarda. Lidlarning xabarlari
o'qilmaydi."""
from __future__ import annotations

import asyncio
import io
import json
import logging
import re
import time
from datetime import datetime

from . import people as P
from . import variants as V
from . import ui
from .crm import BIN_MAX, LIST_MAX, NO_PIN, PUSH_FOLDER, CrmError, NoChats, catalog_sections
from .crm_push import COLD, MARKS, NOREPLY, REPEAT_MAX, VAR_QUEUE
from .timeutil import parse_date, parse_minutes, parse_number
from .ui import Req, card, h, kb, nav, on_input, screen, title

log = logging.getLogger("panel_crm")

MAX_MEDIA = 20 * 1024 * 1024                    # Telegram bot API shundan kattasini yuklab bermaydi
LOADING_AFTER = 0.4                             # CRM shundan uzoq o'ylasa — panelda darhol «⏳ …» (tugma ishladi)
PREVIEW_WAIT = 60                               # ✅ Boshlashdan oldingi hisob CRM'dan shuncha soniyada kelmasa — xato
QUICK_MAX = 5000                                # 🚀 «Nechta lidga?» — ⚙️ 🔢 Soni bilan bir xil chegara
QUICK_ADD_WAIT = 600                            # Push CRM'ga shuncha soniyada qo'shilmasa (PIN kutilsa ham) — boshlanmaydi
KIND_UZ = {"voice": "🎤 ovozli", "round": "⭕ кружок", "video": "🎬 video", "photo": "🖼 rasm", "file": "📄 fayl",
           "text": "✏️ matn"}
KIND_RU = {"voice": "🎤 голосовое", "round": "⭕ кружок", "video": "🎬 видео", "photo": "🖼 фото", "file": "📄 файл",
           "text": "✏️ текст"}
SLOT_ICON = {"morning": "🌅", "day": "☀️", "evening": "🌙", "night": "💤"}
SLOT_NAME = {"morning": ("🌅 Ertalabki push", "🌅 Утренний пуш"), "day": ("☀️ Kunduzgi push", "☀️ Дневной пуш"),
             "evening": ("🌙 Kechki push", "🌙 Вечерний пуш"), "night": ("💤 Xayrli tun", "💤 Спокойной ночи")}
SLOT_GO = {"morning": ("🌅 Ertalabkiga o'tish", "🌅 На утренний"), "day": ("☀️ Kunduzgiga o'tish", "☀️ На дневной"),
           "evening": ("🌙 Kechkiga o'tish", "🌙 На вечерний"), "night": ("💤 Xayrli tunga o'tish", "💤 На «Спокойной ночи»")}
SPEED_UZ = {"fast": "tez 1–2 s", "normal": "oddiy 2–3 s", "slow": "ehtiyot 3–5 s"}
SPEED_RU = {"fast": "быстро 1–2 с", "normal": "обычно 2–3 с", "slow": "осторожно 3–5 с"}
DRIPS = (("", "Hammasi birdan", "Всё сразу"), ("5/5", "5 daqiqada 5 ta", "5 шт. за 5 мин"),
         ("7/10", "10 daqiqada 7 ta", "7 шт. за 10 мин"), ("8/10", "10 daqiqada 8 ta", "8 шт. за 10 мин"))
PERIODS = (("7", "7 kun", "7 дней"), ("14", "14 kun", "14 дней"), ("30", "30 kun", "30 дней"),
           ("60", "60 kun", "60 дней"), ("all", "Hammasi", "Все"))
DATE_RE = r"\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{2,4}"


class Brief(dict):
    """Faqat xotirada va qisqa: yozilganidan ttl soniya o'tib unutiladi (egasi, 2026-12-09: shablon nomini «qisqa
    soniyaga ko'rsin va esidan chiqarsin», bazada qolmasin, CRM'da yo'qolmasin)."""

    def __init__(self, ttl: int):
        super().__init__()
        self.ttl, self._ts = ttl, {}

    def _gc(self) -> None:
        old = time.monotonic() - self.ttl
        for k in [k for k, t in self._ts.items() if t <= old]:
            self._ts.pop(k, None)
            super().pop(k, None)

    def __setitem__(self, k, v) -> None:
        self._gc()
        super().__setitem__(k, v)
        self._ts[k] = time.monotonic()

    def __getitem__(self, k):
        self._gc()
        return super().__getitem__(k)

    def __contains__(self, k) -> bool:
        self._gc()
        return super().__contains__(k)

    def get(self, k, d=None):
        self._gc()
        return super().get(k, d)

    def pop(self, k, *d):
        self._ts.pop(k, None)
        return super().pop(k, *d)

    def left(self, k) -> float:
        """Unutilishiga necha soniya qoldi (yo'q bo'lsa — 0)."""
        t = self._ts.get(k)
        return 0.0 if t is None else max(0.0, t + self.ttl - time.monotonic())


PENDING: dict[int, dict] = {}                    # egasi → yuborgan media/matn (nom kutilmoqda); faqat xotirada
STAT: dict[int, list] = {}                       # kim → ekrandagi CRM statuslari (tugmada — tartib raqami)
TFOLD: dict[int, list] = {}                      # kim → ekrandagi papkalar (tugmada — tartib raqami)
_PIN_LOCK: dict[int, asyncio.Lock] = {}          # bir vaqtda faqat bitta PIN so'raladi
_TLOCK = asyncio.Lock()                          # shablonlar navbat bilan (yangi papka ikki marta ochilmasin)
FOLDER_MAX = 40                                  # CRM'da papka nomi shuncha belgigacha
# 🔗 CRM ulanishi ⚙️ Sozlamalarda; 📣 Push ichida ham «⚙️ Sozlamalar» bor (Push'niki) — yo'l ⌂ Menyu'dan yoziladi
CRM_FIX = ("CRM'ga kirib bo'lmasa: ⌂ Menyu → ⚙️ Sozlamalar → 🔗 CRM → «🔐 Kirishni tekshirish» (PIN so'ralsa — shu "
           "chatga yozasiz).", "Если не входит в CRM: ⌂ Меню → ⚙️ Настройки → 🔗 CRM → «🔐 Проверить вход» (если "
           "спросит PIN — напишете сюда).")


def _kind(r: Req, k: str) -> str:
    return (KIND_RU if r.lang == "ru" else KIND_UZ).get(k, k)


def _accounts(ctx, r: Req) -> list[tuple[int, str, bool]]:
    """(akkaunt, nomi, ulanganmi): botga ulangan akkauntlar (-1 — birinchi ulangani; egasi: «asosiy akk degan gap
    keremas» — nomi shunchaki akkaunt)."""
    from .accounts import MAIN
    ub = ctx.userbot
    out = [(MAIN, "📲 " + (getattr(ub, "me_label", "") or r.L("Akkaunt", "Аккаунт")),
            ub is not None and getattr(ub, "state", "") == "online")]
    rows = ctx.db.all("SELECT * FROM accounts WHERE paused=0 ORDER BY id")
    # egasi (2026-12-09): CRM ekranlarida akkaunt — botning o'zi qo'ygan «Push N» va @username siz, faqat nomi
    # (qolmasa yoki ikkitasi bir xil bo'lsa — ajratish uchun to'liq)
    same = [re.sub(r"^push\s*\d+\b", "", a["name"] or "", flags=re.I).strip(" ·-—") for a in rows]
    for a, short in zip(rows, same):
        acc = ctx.pool.sender(a["id"]) if ctx.pool is not None else None
        name = short if short and same.count(short) == 1 else f"{a['name']} {a['label']}".strip()
        out.append((a["id"], f"📲 {name}", acc is not None and getattr(acc, "state", "") == "online"))
    return out


def _acc_name(ctx, r: Req, acc_id: int) -> str:
    return next((n for a, n, _o in _accounts(ctx, r) if a == acc_id), f"#{acc_id}")


def _acc_line(ctx, r: Req) -> str:
    acc = ctx.crm_pusher.account()
    if ctx.crm_pusher.unset():                             # sherik — o'z akkaunti topilmadi
        return r.L("⚠️ sizniki tanlanmagan — ⚙️ Sozlamalar → 🔗 CRM → 📲 Akkaunt",
                   "⚠️ ваш не выбран — ⚙️ Настройки → 🔗 CRM → 📲 Аккаунт")
    for a, name, online in _accounts(ctx, r):
        if a == acc:
            name = name.removeprefix("📲 ")
            return f"{'🟢' if online else '🔴'} {h(name)}" + ("" if online else r.L(" — ulanmagan", " — не подключён"))
    return r.L("⚠️ tanlanmagan — ⚙️ Sozlamalar → 🔗 CRM → 📲 Akkaunt", "⚠️ не выбран — ⚙️ Настройки → 🔗 CRM → 📲 Аккаунт")


def crm_line(ctx, r: Req) -> str:
    """⚙️ Sozlamalar uchun bitta qator — 🔗 CRM: akkaunt va bot (faqat bazadan, CRM'ga so'rov yo'q)."""
    bot = ctx.db.get("crm_bot")
    return _acc_line(ctx, r) + " · " + (f"@{h(bot)}" if bot else r.L("⚠️ CRM boti ko'rsatilmagan", "⚠️ бот CRM не указан"))


NAMES_TRY: dict[int, float] = {}                 # akkaunt → oxirgi so'rov (CRM javob bermasa — ekran har safar kutmasin)
NAMES_WAIT = 15                                  # nomlar CRM'dan shuncha soniyada kelmasa — ekran nomsiz chiqadi
NAMES_SHORT = 1.5                                # tugma bosilganda ekran nomni shunchagina kutadi — qolgani fonda,
                                                 # keyingi yangilanishda chiqadi (egasi, 2026-12-21: «qotishlar bor»)
NAMES_BG: dict[int, asyncio.Task] = {}
# chat toza tursin (egasi, 2026-12-21: «shaxsiy chat to'lib ketyapti xabarga — toza tursin deganman»): bot o'zi
# yuborgan xabarlar shuncha soniyadan keyin o'chadi; natija 📣 va bosh menyuda baribir ko'rinib turadi
KEEP_SHORT, KEEP_NOTE, KEEP_LONG = 20, 60, 120


def push_name(ctx, p) -> str:
    """📣 Push nomi — CRM'dagi Push shablonining nomi (bazada yo'q; xotirada bir daqiqa)."""
    cp = ctx.crm_pusher
    return TNAME.get(cp.tpl(p["id"], cp.account()) or "", "")


async def push_names(ctx, force: bool = False) -> None:
    """📣 Push nomlari CRM'ning «PUSH» papkasidan — xotiraga bir daqiqaga (bazaga yozilmaydi). CRM javob bermasa —
    nomsiz (№ va turi) ko'rsatiladi. Daqiqada bir martadan ko'p so'ralmaydi (force — 📚 ro'yxatda)."""
    cp = ctx.crm_pusher
    acc = cp.account()
    if ctx.crm is None or not ctx.db.get("crm_bot") or ctx.crm.client_of(acc) is None:
        return
    if not force and all((cp.tpl(p["id"], acc) or "") in TNAME for p in cp.pushes() if cp.tpl(p["id"], acc)):
        return
    if time.monotonic() - NAMES_TRY.get(acc, -1e9) < (5 if force else 60):
        return
    NAMES_TRY[acc] = time.monotonic()
    task = NAMES_BG.get(acc)
    if task is None or task.done():
        NAMES_BG[acc] = task = asyncio.create_task(_push_names(ctx, acc))
    wait = 0 if ui.LIVE.get() else NAMES_WAIT if force else NAMES_SHORT
    if wait:
        try:
            await asyncio.wait_for(asyncio.shield(task), wait)
        except Exception:
            pass                                    # ulgurmadi — ekran nomsiz, nom fonda keladi


async def _push_names(ctx, acc: int) -> None:
    tok = NO_PIN.set(True)
    try:
        remember(await asyncio.wait_for(ctx.crm.session(acc).templates(PUSH_FOLDER), NAMES_WAIT))
    except Exception as exc:
        log.info("📣 Push nomlari olinmadi (%s)", type(exc).__name__)
    finally:
        NO_PIN.reset(tok)


async def _loading(ctx, r: Req, coro, text: str):
    """CRM'dan uzoq olinadigan ekran: javob tez kelmasa, panel darhol «⏳ …» bo'ladi (egasi, 2026-12-21: «bot
    knopkalari sekin javob beryapti») — tugmalar yashiriladi, ikkinchi marta bosilmaydi. Natija — coro'niki."""
    task = asyncio.ensure_future(coro)
    done, _ = await asyncio.wait({task}, timeout=LOADING_AFTER)
    if not done and getattr(ctx, "bot", None) is not None:
        try:
            async with ui.lock(r.chat_id):
                await ui.show(ctx.bot, r.chat_id, text, None)
        except Exception:                                   # ko'rsatilmasa ham — natija baribir chiqadi
            pass
    return await task


def _push_label(ctx, r: Req, p) -> str:
    name = re.sub(r" · \d+/\d+$", "", push_name(ctx, p) or "")
    n = ctx.crm_pusher.nvars(p)
    return f"№{p['id']} · {_kind(r, p['kind'])}" + (f" · 🎲{n}" if n > 1 else "") + (f" · «{h(name)}»" if name else "")


def menu_lines(ctx, r: Req) -> list[str]:
    """Bosh menyu uchun (jonli — faqat bazadan): hozirgi Push, ketayotgani yoki oxirgi natija, CRM akkaunti."""
    cp = ctx.crm_pusher
    cur = cp.current()
    if cp.chain_on():
        out = [f"📣 {r.L('Push', 'Пуш')} — " + (f"⛓ <b>{_chain_text(ctx, r)}</b>" if cp.chain(cp.account()) else
                                               r.L("yo'q (📣 Push → ➕ Yangi Push)", "нет (📣 Пуш → ➕ Новый Пуш)"))]
    else:
        out = [f"📣 {r.L('Push', 'Пуш')} — " + (f"<b>{_push_label(ctx, r, cur)}</b>" if cur is not None else
                                               r.L("yo'q (📣 Push → ➕ Yangi Push)", "нет (📣 Пуш → ➕ Новый Пуш)"))]
    if cp.running:
        out.append(f"⏳ {r.L('Yuborilmoqda', 'Идёт рассылка')} — <b>{h(cp.progress_text or '…')}</b>")
    else:
        last = cp.last_run()
        if last is not None:
            out.append("🧾 " + _run_line(ctx, r, last).split("\n")[0])
    out.append(f"📲 {r.L('Akkaunt', 'Аккаунт')} — {_acc_line(ctx, r)}")
    if not ctx.db.get("crm_bot"):
        out.append(r.L("⚠️ CRM boti ko'rsatilmagan — ⚙️ Sozlamalar → 🔗 CRM",
                       "⚠️ Бот CRM не указан — ⚙️ Настройки → 🔗 CRM"))
    return out


def _cold_label(ctx, r: Req) -> str:
    n = ctx.crm_pusher.cold_after()
    return r.L(f"🧊 Javob bermaganlar ({n}+ Push)", f"🧊 Не ответили ({n}+ Пушей)")


def _noreply_label(r: Req) -> str:
    return r.L("📭 Bugun Push olib javob bermaganlar", "📭 Получили Пуш сегодня и не ответили")


def _statuses_text(ctx, r: Req) -> str:
    sel = ctx.crm_pusher.statuses()
    out = [h(v) for k, v in sel.items() if k not in MARKS]
    for mark, label in ((NOREPLY, _noreply_label(r)), (COLD, _cold_label(ctx, r))):
        if mark in sel:
            out.insert(0, label + (r.L(" — faqat ular", " — только им") if not out else ""))
    return ", ".join(out) if out else r.L("hammasi", "все")


def _chain_text(ctx, r: Req) -> str:
    """⛓ №1 → №2 → №3 (shu akkauntda shabloni bor Push'lar)."""
    cp = ctx.crm_pusher
    ids = [f"№{p['id']}" for p in cp.chain(cp.account())]
    return " → ".join(ids[:8]) + (" → …" if len(ids) > 8 else "") if ids else r.L("bo'sh", "пусто")


def _period_text(ctx, r: Req) -> str:
    from .panel_push import dstr
    db = ctx.crm_pusher.prefs                      # har sherikning o'z sozlamasi
    a, b = db.get("push_range_from"), db.get("push_range_to")
    if a or b:
        return f"{dstr(a) if a else '…'} – {dstr(b) if b else r.L('bugun', 'сегодня')}"
    days = db.get_int("push_days")
    return r.L(f"oxirgi {days} kun", f"последние {days} дн.") if days > 0 else r.L("hammasi (bazadan)", "все (с базы)")


def _drip_text(ctx, r: Req) -> str:
    n, m = ctx.crm_pusher.pb.drip()
    return r.L(f"{m} daqiqada {n} tadan", f"по {n} каждые {m} мин") if n else r.L("o'chiq (hammasi birdan)",
                                                                                  "выкл (всё сразу)")


def _speed_text(ctx, r: Req) -> str:
    sp = ctx.crm_pusher.prefs.get("push_speed")
    return (SPEED_RU if r.lang == "ru" else SPEED_UZ).get(sp, sp)


def _ready(ctx, r: Req) -> str | None:
    """CRM bilan ishlashdan oldin: bot va akkaunt bormi (bo'lmasa — nima qilish kerak)."""
    if not ctx.db.get("crm_bot"):
        return r.L("⚠️ Avval CRM botini yozing: ⌂ Menyu → ⚙️ Sozlamalar → 🔗 CRM → «🤖 CRM boti»",
                   "⚠️ Сначала укажите бот CRM: ⌂ Меню → ⚙️ Настройки → 🔗 CRM → «🤖 Бот CRM»")
    acc = ctx.crm_pusher.account()
    if ctx.crm_pusher.unset():
        return r.L("⚠️ Sizning CRM akkauntingiz tanlanmagan: ⌂ Menyu → ⚙️ Sozlamalar → 🔗 CRM → «📲 Akkaunt». "
                   "Ro'yxatda yo'q bo'lsa — avval ⚙️ → 📲 Akkauntlar orqali ulang.",
                   "⚠️ Ваш аккаунт CRM не выбран: ⌂ Меню → ⚙️ Настройки → 🔗 CRM → «📲 Аккаунт». "
                   "Нет в списке — сначала подключите: ⚙️ → 📲 Аккаунты.")
    if not any(a == acc and online for a, _n, online in _accounts(ctx, r)):
        return r.L("⚠️ CRM akkaunti ulanmagan: ⌂ Menyu → ⚙️ Sozlamalar → 🔗 CRM → «📲 Akkaunt»",
                   "⚠️ Аккаунт CRM не подключён: ⌂ Меню → ⚙️ Настройки → 🔗 CRM → «📲 Аккаунт»")
    return None


def pin_asker(ctx, chat: int, uid: int, lang: str, who: str):
    """CRM PIN so'rasa — egasi shu chatga yozadi (xabar darhol o'chadi), 3 daqiqa kutiladi. To'g'ri kelgan PIN
    eslab qolinadi (shifrlangan) — keyingi kirishlarda bot uni o'zi kiritadi (egasi: «pinni eslab qolsin»)."""
    from .panel_settings import PIN_WAIT
    L = (lambda uz, ru: ru if lang == "ru" else uz)

    async def ask_pin(note: str) -> str | None:
        async with _PIN_LOCK.setdefault(uid, asyncio.Lock()):
            fut = asyncio.get_running_loop().create_future()
            PIN_WAIT[uid] = fut
            ui.WAIT[uid] = {"act": "xpin", "data": {}, "back": "u"}
            msg = await ctx.bot.send_message(chat, (f"⚠️ {note}\n" if note else "") + L(
                f"🔢 CRM ({who}) PIN so'radi. 6 xonali CRM PIN'ini shu chatga yozing — xabaringiz darhol o'chadi. "
                "Bot PIN'ni eslab qoladi va keyin o'zi kiritadi. 3 daqiqa kutaman.",
                f"🔢 CRM ({who}) просит PIN. Напишите сюда 6-значный PIN CRM — сообщение сразу удалится. Бот "
                "запомнит PIN и дальше будет вводить его сам. Жду 3 минуты."))
            try:
                return await asyncio.wait_for(fut, 180)
            except asyncio.TimeoutError:
                return None
            finally:
                PIN_WAIT.pop(uid, None)
                if (ui.WAIT.get(uid) or {}).get("act") == "xpin":
                    ui.WAIT.pop(uid, None)
                try:                                     # egasi: chat toza tursin — so'rov PIN'dan keyin o'chadi
                    await ctx.bot.delete_message(chat, msg.message_id)
                except Exception:
                    pass
    return ask_pin


@on_input("xpin", "full")
async def pin_in(ctx, r: Req):
    from .panel_settings import PIN_WAIT
    pin = re.sub(r"\D", "", r.text or "")
    if len(pin) != 6:
        return r.L("⚠️ PIN — 6 ta raqam", "⚠️ PIN — 6 цифр")
    fut = PIN_WAIT.get(r.uid)
    if fut is None or fut.done():
        return r.L("⚠️ PIN hozir kutilmayapti", "⚠️ PIN сейчас не ожидается")
    fut.set_result(pin)
    return ui.join(title("🔐", "CRM PIN"), "", card([
        r.L("⏳ PIN yuborildi — tekshirilmoqda. Xabaringiz o'chirildi. To'g'ri bo'lsa, bot uni eslab qoladi.",
            "⏳ PIN отправлен — проверяю. Ваше сообщение удалено. Если верный — бот его запомнит.")])), kb(nav(r))


# ───────────────────────── 📣 bosh sahifa (jonli yangilanadi — faqat bazadan, CRM'ga so'rov yo'q)
def _repeat_text(r: Req, m: int) -> str:
    """🔁 Takror: 0 — cheklovsiz; 45 daq; 3 soat; 1 soat 30 daq."""
    if m <= 0:
        return r.L("cheklovsiz", "без ограничения")
    hh, mm = divmod(m, 60)
    if not hh:
        return r.L(f"{mm} daq", f"{mm} мин")
    return r.L(f"{hh} soat" + (f" {mm} daq" if mm else ""), f"{hh} ч" + (f" {mm} мин" if mm else ""))


@screen("u", "full")
async def home(ctx, r: Req):
    cp, db = ctx.crm_pusher, ctx.db
    ui.view(r, "u")
    await push_names(ctx)                                  # nomlar xotirada yo'q bo'lsa (qayta ishga tushgan) — CRM'dan
    cur = cp.current()
    acc = cp.account()
    chain = cp.chain(acc) if cp.chain_on() else None
    if chain:
        now_push = [f"⛓ {r.L('Zanjir', 'Цепочка')}: <b>{_chain_text(ctx, r)}</b>",
                    r.L("Har lid navbatdagisini oladi: №1 ni olgan — keyin keyingisini. Javob yozgan lid ham zanjirda "
                        "qoladi — yana jim bo'lsa, navbatdagisi ketadi.", "Каждый лид получает следующий по очереди: "
                        "получил №1 — потом следующий. Ответивший лид тоже остаётся — замолчит, получит следующий.")]
    elif chain is not None:
        now_push = [r.L("<i>⛓ Zanjirda Push yo'q — «➕ Yangi Push» bosing va video, ovoz yoki matn yuboring.</i>",
                        "<i>⛓ В цепочке нет Пушей — нажмите «➕ Новый Пуш» и пришлите видео, голосовое или текст.</i>")]
    elif cur is None:
        now_push = [r.L("<i>Push yo'q — «➕ Yangi Push» bosing va video, ovoz yoki matn yuboring.</i>",
                        "<i>Пуша нет — нажмите «➕ Новый Пуш» и пришлите видео, голосовое или текст.</i>")]
    else:
        now_push = [f"📚 <b>{_push_label(ctx, r, cur)}</b>",
                    r.L(f"Oldi: <b>{cp.got_count(cur['id'])}</b> ta lid — ularga bu Push boshqa ketmaydi",
                        f"Получили: <b>{cp.got_count(cur['id'])}</b> — им этот Пуш больше не уйдёт")]
    sync = sync_note(ctx, r, acc)                          # 📚 umumiy: sherik qo'shgan Push'lar — shu CRM'ga ham
    if sync:
        now_push.append(sync)
    n = cp.limit()
    rules = [f"🏷 {r.L('Statuslar', 'Статусы')} — <b>{_statuses_text(ctx, r)}</b>",
             f"🗓 {r.L('Davr', 'Период')} — {_period_text(ctx, r)} · "
             + r.L("FD'dagi va bugun RD'ga o'tgan yangi lidlarga — yo'q", "лидам в FD и новым, переведённым в RD сегодня, — нет"),
             f"🔢 {r.L('Bir martada', 'За раз')} — <b>{n or r.L('hammasiga', 'всем')}</b> · ⚡ {_speed_text(ctx, r)}"
             + (f" · ⏱ {_drip_text(ctx, r)}" if ctx.crm_pusher.pb.drip()[0] else ""),
             f"📲 {_acc_line(ctx, r)}"]
    need = _ready(ctx, r)                                  # CRM ulanmagan — «🔗 CRM» tugmasi shu yerda ham
    if need and not db.get("crm_bot"):
        rules.append(r.L("⚠️ CRM boti ko'rsatilmagan — pastda «🔗 CRM ulash»",
                         "⚠️ Бот CRM не указан — ниже «🔗 Подключить CRM»"))
    parts = [title("📣", r.L("PUSH", "ПУШ"), r.L("issiq lidlarga xabar · CRM orqali", "сообщение горячим лидам · через CRM")),
             "", card(now_push), card(rules)]
    if cp.running:
        parts.append(card([f"⏳ {r.L('Yuborilmoqda', 'Идёт рассылка')} — <b>{h(cp.progress_text or '…')}</b>",
                           r.L("<i>Raqamlar shu yerda o'zi yangilanadi. Menyuga o'tsangiz ham Push davom etadi.</i>",
                               "<i>Цифры обновляются здесь сами. Можно уйти в меню — рассылка продолжится.</i>")]))
    else:
        last = cp.last_run()
        if last is not None:
            parts.append(card([_run_line(ctx, r, last)]))
    rows = []
    if cp.running:
        rows.append([(r.L("⏹ To'xtatish", "⏹ Остановить"), "xx")])
    else:                                                  # ▶️ Start — bosh menyuda (egasi, 2026-12-22)
        rows += _slot_rows(r, "xs")
    rows += ui.grid([(r.L("➕ Yangi Push", "➕ Новый Пуш"), "xn"), (r.L("📚 Push'lar", "📚 Пуши"), "xl"),
                     (r.L("🏷 Statuslar", "🏷 Статусы"), "xst"), (r.L("🧾 Natija", "🧾 Результат"), "xh"),
                     (r.L("🔄 Lidlar", "🔄 Лиды"), "xv"), (r.L("⚙️ Push sozlamalari", "⚙️ Настройки Пуша"), "xo")])
    if need:
        rows.append([(r.L("🔗 CRM ulash", "🔗 Подключить CRM"), "xk")])
    pend = ctx.door.pending(r.uid) if getattr(ctx, "door", None) is not None else 0
    if pend:                                               # 📱 APK'dan qo'yilgan ishlar
        rows.append([(r.L(f"⏰ Rejalar · {pend}", f"⏰ Планы · {pend}"), "xr")])
    rows.append(nav(r))
    return ui.join(*parts), kb(*rows)


@screen("xc", "full")
async def home_old(ctx, r: Req):
    """Eski «🌐 CRM Push» tugmasi (oldingi xabarlarda) — endi 📣 Push'ning o'zi."""
    r.args = []
    return await home(ctx, r)


def _run_line(ctx, r: Req, row) -> str:
    when = datetime.fromtimestamp(row["started_ts"], ctx.tz).strftime("%d.%m %H:%M")
    st = {"done": "✅", "stopped": "⏹", "running": "⏳", "interrupted": "⚠️"}.get(row["status"], "")
    icon = "📱" if row["slot"] == "apk" else SLOT_ICON.get(row["slot"], "")      # 📱 — APK'dan qo'yilgan ish
    out = (f"{st} {when} · {icon} №{row['push_id']} · "
           f"{r.L('yuborildi', 'отправлено')} <b>{row['sent']}</b>/{row['total']}"
           + (f" · ✖️ {row['failed']}" if row["failed"] else ""))
    try:
        note = json.loads(row["note"] or "{}")
    except ValueError:
        note = {}
    for v in note.values():
        if isinstance(v, dict) and v.get("chain"):
            out = out.replace(f"№{row['push_id']}", "⛓ " + ", ".join(f"№{k}·{n}" for k, n in v["chain"].items()), 1)
        if isinstance(v, dict) and v.get("why"):
            out += f"\n⚠️ {h(v['why'])}"
    return out


# ───────────────────────── ▶️ yuborish: avval kimga ketishi ko'rsatiladi (eski Push'dagidek), keyin ✅ Boshlash
def _rule(ctx, r: Req, slot: str) -> str:
    idle = ctx.crm_pusher.idle_for(slot)
    parts = [r.L("Bugun gaplashmaganlarga.", "Тем, с кем сегодня не общались.") if slot == "morning" else
             r.L("Bugun gaplashganlardan boshlab — aloqada bo'lganlarga. Oxirgi 5 soatda kelgan yangi lidga yuborilmaydi.",
                 "Начиная с тех, с кем общались сегодня, — тем, кто на связи. Новым лидам за последние 5 часов — нет.")
             if slot == "night" else "",
             r.L("Tartib: oxirgi yozishmasi eng yangisidan eskisiga.", "Порядок: от самой свежей переписки к старым."),
             r.L(f"Oxirgi {idle} daqiqada gaplashganlarga (lid yoki xodim yozgan) yuborilmaydi — yuborish paytida ham "
                 "tekshiriladi.", f"Тем, с кем общались за последние {idle} мин (писал лид или сотрудник), не "
                 "отправляется — проверяется и в момент отправки.") if idle else ""]
    return " ".join(x for x in parts if x)


@screen("xs", "full")
async def start(ctx, r: Req):
    cp = ctx.crm_pusher
    slot = r.args[0] if r.args and r.args[0] in SLOT_ICON else "day"
    if cp.running:
        return r.L("⏳ Push allaqachon ketyapti", "⏳ Рассылка уже идёт")
    cur = cp.current()
    chain = cp.chain(cp.account()) if cp.chain_on() else None
    err = _ready(ctx, r)
    if err:
        return err
    if (chain is None and cur is not None and not cp.tpl(cur["id"], cp.account())) or (chain == [] and cp.pushes()):
        sync_start(ctx, cp.account(), r.lang)              # sherik qo'shgan Push — shu CRM'ga ko'chiriladi
        return r.L("⏳ Push sizning CRM'ingizga ko'chirilmoqda — bir-ikki daqiqadan keyin qayta bosing",
                   "⏳ Пуш копируется в вашу CRM — нажмите снова через минуту-две")
    if (cur if chain is None else chain) in (None, []):
        return r.L("⚠️ Avval Push qo'shing — «➕ Yangi Push»", "⚠️ Сначала добавьте Пуш — «➕ Новый Пуш»")
    if len(r.args) >= 2 and r.args[1] == "go":
        _run_job(ctx, r, slot)
        await asyncio.sleep(0)                             # Push boshlansin — ekranda darhol «yuborilmoqda»
        ui.view(r, "u")
        r.args = []
        return await home(ctx, r)
    name = r.L(*SLOT_NAME[slot])
    head = [f"<b>{name}</b> · " + (f"⛓ {_chain_text(ctx, r)}" if chain is not None else f"📚 {_push_label(ctx, r, cur)}"),
            f"<i>{_rule(ctx, r, slot)}</i>"]
    tok = NO_PIN.set(True)                                 # ekran PIN kutib qolmasin — kerak bo'lsa ⚙️ → 🔐 da
    try:
        aud = await _loading(ctx, r, asyncio.wait_for(cp.preview(slot), PREVIEW_WAIT), ui.join(
            title("🚀", r.L("PUSHNI TASDIQLANG", "ПОДТВЕРДИТЕ ПУШ")), "",
            card(head + ["", r.L("⏳ CRM'dan lidlar olinmoqda…", "⏳ Получаю лидов из CRM…")])))
    except (CrmError, asyncio.TimeoutError) as exc:
        hint = await _shift_hint(ctx, r)                   # CRM'da pauza — xato emas
        if hint is not None:
            return ui.join(title("🚀", r.L("PUSHNI TASDIQLANG", "ПОДТВЕРДИТЕ ПУШ")), "", card(head + [""] + hint[0])), \
                kb([hint[1], (r.L("🔄 Qayta urinish", "🔄 Ещё раз"), f"xs:{slot}")], nav(r, "u"))
        why = str(exc) if isinstance(exc, CrmError) else r.L("CRM javob bermadi", "CRM не ответил")
        return ui.join(title("🚀", r.L("PUSHNI TASDIQLANG", "ПОДТВЕРДИТЕ ПУШ")), "", card(head + ["", f"⚠️ {h(why)}",
                                                                                                r.L(*CRM_FIX)])), \
            kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), f"xs:{slot}"), ("🔗 CRM", "xk")], nav(r, "u"))
    finally:
        NO_PIN.reset(tok)
    n, g, s = len(aud["items"]), aud["groups"], aud["stat"]
    steps = [f"{i + 1}) {a} — <b>{b}</b>" for i, (a, b) in enumerate(
        [(r.L("bugun", "сегодня"), g["today"]), (r.L("kecha", "вчера"), g["yesterday"]),
         (r.L("shu hafta", "на этой неделе"), g["week"]), (r.L("eskiroq", "раньше"), g["older"])]) if b]
    repeat = cp.repeat_minutes()
    cold_n = cp.cold_after()
    sk = _skipped_text(ctx, r, s)
    info = head + ["", _taken_line(ctx, r, aud.get("total", s["rows"]), aud.get("archived", 0))]
    if s.get("moved"):
        info.append(r.L(f"🔀 {s['moved']} ta chat birdaniga ko'chgan (boshqa operatorga o'tib-qaytgan) — bu suhbat "
                        "emas, oxirgi haqiqiy yozishmasi olindi.",
                        f"🔀 {s['moved']} чатов переданы разом (другому оператору и обратно) — это не переписка, "
                        "взята последняя настоящая."))
    info.append("")
    if steps:
        info += [r.L("Oxirgi yozishmasi:", "Последняя переписка:")] + steps + [""]
    info.append(r.L(f"Jami: <b>{n}</b> · ≈ {cp.estimate_minutes(n)} daq", f"Всего: <b>{n}</b> · ≈ {cp.estimate_minutes(n)} мин")
                if n else r.L("Hozir yuboriladigan lid yo'q.", "Сейчас некому отправлять."))
    if chain is not None and aud["by_push"]:
        info.append("⛓ " + ", ".join(f"№{k} — <b>{v}</b>" for k, v in aud["by_push"].items()))
    if cp.cold_mode():
        info.append(r.L(f"🧊 Faqat {cold_n}+ Push'ga javob bermaganlarga.", f"🧊 Только тем, кто не ответил на {cold_n}+ Пушей."))
    if NOREPLY in cp.statuses():
        info.append(r.L("📭 Faqat bugun Push olib, keyin javob yozmaganlarga.",
                        "📭 Только тем, кто получил Пуш сегодня и не ответил."))
    if aud["pool"] > n:
        info.append(r.L(f"Mos keladi: {aud['pool']} ta, bir martada — {n} ta (🔢 Soni — ⚙️ Push sozlamalarida; "
                        "qolgani keyingi safar).",
                        f"Подходит: {aud['pool']}, за раз — {n} (🔢 Количество — в ⚙️ настройках Пуша; остальные "
                        "в следующий раз)."))
    dn, dm = ctx.crm_pusher.pb.drip()
    if n and dn:
        info.append(r.L(f"⏱ Bo'lib: {dm} daqiqada {dn} tadan", f"⏱ Частями: по {dn} каждые {dm} мин"))
    if sk:
        info.append(sk)
    if not n:                                              # nega hech kim yo'q — tushunarli qilib (egasi, 2026-12-21)
        info += _empty_hint(ctx, r, s, repeat)
    if aud.get("capped"):
        info.append(r.L(f"⚠️ CRM bitta ro'yxatda {LIST_MAX} tagacha beradi — statuslar bo'yicha yig'ildi, lekin "
                        "eng eskilari baribir ko'rinmadi.",
                        f"⚠️ CRM отдаёт до {LIST_MAX} в списке — собрано по статусам, но самые старые всё равно "
                        "не видны."))
    rows = [[(r.L("✅ Boshlash", "✅ Начать"), f"xs:{slot}:go")]] if n else []
    rows += ui.grid([(r.L(*SLOT_GO[k]), f"xs:{k}") for k in SLOT_ICON if k != slot], 2)
    rows.append(nav(r, "u"))
    return ui.join(title("🚀", r.L("PUSHNI TASDIQLANG", "ПОДТВЕРДИТЕ ПУШ")), "", card(info)), kb(*rows)


SKIP_KEYS = ("gone", "refused", "fd", "new", "waiting", "unpushed", "replied", "window", "got_before",
             "done", "cold", "warm", "repeated", "busy", "today")   # audience() tartibida; har lid — bittasida


def _skipped_text(ctx, r: Req, s: dict) -> str:
    """«O'tkazildi (N): sabab — son, …» — ☀️ kartasida ham, 🔄 Lidlar'da ham AYNAN shu (egasi, 2026-12-21: «raqamlarni
    solishtirib chiq — aniq, tiniq hisoblasin»). Har lid bitta sababda sanaladi: lidlar = tayyor + o'tkazilganlar."""
    cp = ctx.crm_pusher
    repeat, cold_n = cp.repeat_minutes(), cp.cold_after()
    names = {"gone": ("chatni o'chirgan / bloklagan", "удалили чат / заблокировали"),
             "refused": ("CRM kecha-bugun yubormagan", "CRM не отправил за сутки"),
             "fd": ("hozir FD'da (stavka)", "сейчас в FD (ставка)"),
             "new": ("bugun RD'ga o'tgan yangi lid", "новые лиды, сегодня переведены в RD"),
             "waiting": ("javob kutayotgan", "ждут ответа"),
             "unpushed": ("bugun Push olmagan", "сегодня Пуш не получали"),
             "replied": ("Push'dan keyin yozishgan", "писали после Пуша"),
             "window": ("davrdan tashqari", "вне периода"),
             "got_before": ("shu Push'ni olgan", "уже получали этот Пуш"),
             "done": ("⛓ zanjirni tugatgan", "⛓ прошли всю цепочку"),
             "cold": (f"🧊 {cold_n} ta Push'ga javob bermagan", f"🧊 не ответили на {cold_n} Пуша"),
             "warm": ("javob berib turgan (🧊 emas)", "отвечают (не 🧊)"),
             "repeated": (f"{_repeat_text(r, repeat)} ichida Push olgan", f"получали Пуш за {_repeat_text(r, repeat)}"),
             "busy": ("hozir gaplashayotgan", "сейчас в переписке"),
             "today": ("bugun gaplashgan", "сегодня общались")}
    got = [(r.L(*names[k]), s.get(k, 0)) for k in SKIP_KEYS if s.get(k, 0)]
    if not got:
        return ""
    total = sum(n for _a, n in got)
    return r.L(f"O'tkazildi ({total}): ", f"Пропущено ({total}): ") + ", ".join(f"{a} — {b}" for a, b in got)


def _taken_line(ctx, r: Req, total: int, archived: int) -> str:
    """📋 nechta faol lid olindi; 🗄 arxivdagilar (CRM «Все»da yo'q — o'chirgan/bloklagan) — Push ketmaydi."""
    sts = [st for st in ctx.crm_pusher.statuses() if st not in MARKS]
    line = (r.L(f"📋 Tanlangan statuslardagi faol lidlar: <b>{total}</b>", f"📋 Активные лиды выбранных статусов: <b>{total}</b>")
            if sts else r.L(f"📋 Faol lidlar (CRM «Все»): <b>{total}</b>", f"📋 Активные лиды (CRM «Все»): <b>{total}</b>"))
    if archived:
        line += "\n" + r.L(f"🗄 Arxivda yana <b>{archived}</b> ta (o'chirgan / bloklagan) — ularga Push ketmaydi",
                           f"🗄 Ещё <b>{archived}</b> в архиве (удалили / заблокировали) — им Пуш не уходит")
    return line


def _empty_hint(ctx, r: Req, s: dict, repeat: int) -> list[str]:
    """«Hozir yuboriladigan lid yo'q» bo'lganda — asosiy sabab va nima qilish kerak (bitta-ikki qator)."""
    cur = ctx.crm_pusher.current()
    top = max(("got_before", "repeated", "window", "new", "waiting", "done", "cold", "warm", "today",
               "busy", "replied", "unpushed"),
              key=lambda k: s.get(k, 0))
    if not s.get(top):
        return []
    no = f"№{cur['id']}" if cur is not None else ""
    tips = {
        "got_before": r.L(f"💡 Bu ro'yxatdagi lidlarning ko'pi {no} ni allaqachon olgan — bitta Push bir lidga bir "
                          "marta ketadi. Yana yuborish uchun «➕ Yangi Push» qo'shing (yangi raqam).",
                          f"💡 Большинство лидов уже получили {no} — один Пуш уходит лиду один раз. Чтобы отправить "
                          "ещё, добавьте «➕ Новый Пуш» (новый номер)."),
        "repeated": r.L(f"💡 Ko'pchiligi oxirgi {_repeat_text(r, repeat)} ichida Push olgan. Bu vaqtni ⚙️ Push "
                        "sozlamalari → 🔁 Takror'da o'zgartirasiz (0 — cheklovsiz).",
                        f"💡 Большинство получили Пуш за последние {_repeat_text(r, repeat)}. Время меняется в "
                        "⚙️ Настройки Пуша → 🔁 Повтор (0 — без ограничения)."),
        "window": r.L("💡 Ko'pchiligi 🗓 davrdan tashqarida — ⚙️ Push sozlamalari → 🗓 Davr'ni kengaytiring.",
                      "💡 Большинство вне 🗓 периода — расширьте ⚙️ Настройки Пуша → 🗓 Период."),
        "new": r.L("💡 Ko'pchiligi bugun RD'ga o'tgan yangi lid — ularga Push ertadan ketadi. Kodlari — 📣 → "
                   "«🔄 Lidlar».",
                   "💡 Большинство — новые, сегодня переведены в RD, Пуш им уйдёт завтра. Коды — 📣 → «🔄 Лиды»."),
        "done": r.L("💡 Hamma ⛓ zanjirni tugatgan — zanjirga «➕ Yangi Push» qo'shing.",
                    "💡 Все прошли ⛓ цепочку — добавьте «➕ Новый Пуш»."),
        "cold": r.L("💡 Ko'pchiligi 🧊 javob bermaganlar — ularga 🏷 Statuslar → «🧊 Javob bermaganlar» bilan yuboring.",
                    "💡 Большинство — 🧊 без ответа: им — 🏷 Статусы → «🧊 Без ответа»."),
        "replied": r.L("💡 Bugun Push olganlarning ko'pi javob yozgan — 📭 ularga ketmaydi.",
                       "💡 Большинство получивших Пуш сегодня ответили — 📭 им не уходит."),
        "unpushed": r.L("💡 Bu lidlarning ko'pi bugun Push olmagan — 📭 faqat bugun Push olganlarga ketadi. Hammaga "
                        "yuborish uchun 🏷 Statuslar'da 📭 ni olib tashlang.",
                        "💡 Большинство этих лидов сегодня Пуш не получали — 📭 только для получивших. Чтобы "
                        "отправить всем, снимите 📭 в 🏷 Статусах."),
    }
    tip = tips.get(top)
    return ["", tip] if tip else []


def _run_job(ctx, r: Req, slot: str, ovr: dict | None = None) -> None:
    cp = ctx.crm_pusher
    chat, lang, uid = r.chat_id, r.lang, r.uid
    L = (lambda uz, ru: ru if lang == "ru" else uz)

    async def job():
        res = await cp.run(slot, lambda acc: pin_asker(ctx, chat, uid, lang, _acc_name(ctx, r, acc)), ovr)
        if res.get("error") == "no_acc":
            await ui.toast(ctx.bot, chat, L("⚠️ Push boshlanmadi: sizning CRM akkauntingiz tanlanmagan — ⚙️ → 🔗 CRM "
                                            "→ 📲 Akkaunt", "⚠️ Пуш не начат: ваш аккаунт CRM не выбран — ⚙️ → "
                                            "🔗 CRM → 📲 Аккаунт"), KEEP_NOTE)
        if res.get("error"):
            return
        v = next(iter(res["stats"].values()))
        no = ("⛓ " + ", ".join(f"№{k}·{n}" for k, n in v["chain"].items())) if v.get("chain") else f"№{res['push_id']}"
        lines = [L(f"{SLOT_ICON[slot]} Push {no} " + ("to'xtatildi" if res["status"] == "stopped" else "tugadi")
                   + f": {v['sent']}/{v['total']}", f"{SLOT_ICON[slot]} Пуш {no} "
                   + ("остановлен" if res["status"] == "stopped" else "завершён") + f": {v['sent']}/{v['total']}")]
        if v["failed"]:
            lines.append(L(f"✖️ Yuborilmadi: {v['failed']}", f"✖️ Не отправлено: {v['failed']}"))
        if v.get("gone"):
            lines.append(L(f"🚫 Chatni o'chirgan / bloklagan — o'tkazildi: {v['gone']}",
                           f"🚫 Удалили чат / заблокировали — пропущено: {v['gone']}"))
        if v["skipped"]:
            lines.append(L(f"⏭ Gaplashib qolgani uchun o'tkazildi: {v['skipped']}",
                           f"⏭ Пропущено — заговорили: {v['skipped']}"))
        if v["why"]:
            lines.append(f"⚠️ {v['why']}")
        if v.get("capped"):
            lines.append(L(f"⚠️ CRM ro'yxatni {LIST_MAX} tagacha beradi — undan eskilari ko'rinmadi.",
                           f"⚠️ CRM отдаёт список до {LIST_MAX} — более старые не видны."))
        await ui.toast(ctx.bot, chat, "\n".join(lines), KEEP_NOTE, html=False)   # natija 📣 va menyuda ham bor
    ui.bg(job())


@screen("xx", "full")
async def stop(ctx, r: Req):
    ctx.crm_pusher.stop()
    ui.view(r, "u")
    r.args = []
    return await home(ctx, r)


# ───────────────────────── 🏷 lid statuslari (egasi: «lid statuslarini tanlab chiqaman, qo'lda knopka bosib»)
@screen("xst", "full")
async def statuses(ctx, r: Req):
    cp = ctx.crm_pusher
    sel = cp.statuses()
    a = r.args
    opts = STAT.get(r.uid)
    note = ""
    if a and a[0] == "c":
        sel = {}
        cp.set_statuses(sel)
        ui.view(r, "xst")
    elif a and a[0] in ("cold", "nr"):                 # 🧊 / 📭 — bittasi (ikkalasi birga — chalkash)
        mark, other, icon = (COLD, NOREPLY, "🧊") if a[0] == "cold" else (NOREPLY, COLD, "📭")
        if sel.pop(mark, None) is None:
            sel.pop(other, None)
            sel = {mark: icon, **sel}
        cp.set_statuses(sel)
        ui.view(r, "xst")
    elif len(a) >= 2 and a[0] == "t" and opts is not None and a[1].isdigit() and int(a[1]) < len(opts):
        v, label = opts[int(a[1])]
        if v in sel:
            sel.pop(v)
        else:
            sel[v] = label
        cp.set_statuses(sel)
        ui.view(r, "xst")
    if opts is None or not a:                              # ochilganda — CRM'dagi statuslar (PIN so'ralmaydi)
        tok = NO_PIN.set(True)
        try:
            opts = await asyncio.wait_for(ctx.crm.session(cp.account()).statuses(), PREVIEW_WAIT)
        except (CrmError, asyncio.TimeoutError) as exc:
            opts = []
            note = "⚠️ " + (h(exc) if isinstance(exc, CrmError) else r.L("CRM javob bermadi", "CRM не ответил"))
        finally:
            NO_PIN.reset(tok)
        opts += [(v, label) for v, label in sel.items() if v not in MARKS and all(v != x for x, _l in opts)]
        STAT[r.uid] = opts
    n = cp.cold_after()
    lines = [r.L("Push faqat belgilangan (✅) statusdagi lidlarga ketadi. Hech biri belgilanmasa — hammasiga.",
                 "Пуш уйдёт только лидам с отмеченными (✅) статусами. Если ничего не отмечено — всем."),
             r.L(f"🧊 Javob bermaganlar — ketma-ket {n} ta Push'ga javob yozmagan lidlar. Oddiy Push ularga ketmaydi; "
                 "🧊 ni belgilasangiz — Push faqat ularga ketadi (alohida Push).",
                 f"🧊 Не ответили — лиды, не ответившие на {n} Пуша подряд. Обычный Пуш им не уходит; отметите 🧊 — "
                 "Пуш уйдёт только им (отдельный Пуш)."),
             r.L("📭 Bugun Push olib javob bermaganlar — bugun Push olgan va undan keyin chatda hech kim yozmagan "
                 "lidlar. Belgilasangiz — Push faqat ularga ketadi; 🗓 davr, 🔁 takror va 🧊 hisobga olinmaydi.",
                 "📭 Получили Пуш сегодня и не ответили — лиды, получившие Пуш сегодня, после которого в чате никто "
                 "не писал. Отметите — Пуш уйдёт только им; 🗓 период, 🔁 повтор и 🧊 не учитываются."),
             f"{r.L('Hozir', 'Сейчас')}: <b>{_statuses_text(ctx, r)}</b>"]
    if note:
        lines += [note, r.L(*CRM_FIX)]
    elif not opts:
        lines.append(r.L("CRM'da status topilmadi.", "В CRM статусы не найдены."))
    btn = [(("✅ " if v in sel else "⚪ ") + label[:28], f"xst:t:{i}") for i, (v, label) in enumerate(opts)]
    rows = [[(("✅ " if COLD in sel else "⚪ ") + _cold_label(ctx, r), "xst:cold")],
            [(("✅ " if NOREPLY in sel else "⚪ ") + _noreply_label(r), "xst:nr")]] + ui.grid(btn, 2)
    if sel:
        rows.append([(r.L("♻️ Hammasiga (belgilarni olib tashlash)", "♻️ Всем (снять отметки)"), "xst:c")])
    if note:
        rows.append([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), "xst"), ("🔗 CRM", "xk")])
    rows.append(nav(r, "u"))
    return ui.join(title("🏷", r.L("LID STATUSLARI", "СТАТУСЫ ЛИДОВ")), "", card(lines)), kb(*rows)


# ───────────────────────── ⚙️ Push sozlamalari (eski Push sozlamalarining o'zi; CRM ulanishi — ⚙️ Sozlamalar → 🔗 CRM)
SET_ASK = {
    "push_limit": ("Bir martada nechta lidga? Son yozing. <code>0</code> — hammasiga.",
                   "Скольким лидам за раз? Напишите число. <code>0</code> — всем."),
    "push_idle_minutes": ("Necha daqiqa ichida gaplashganlarga (lid yoki xodim yozgan) Push yubormaslik? Masalan "
                          "<code>60</code> yoki <code>2 soat</code>.",
                          "Сколько минут после переписки (писал лид или сотрудник) не слать Пуш? Например "
                          "<code>60</code> или <code>2ч</code>."),
    "push_night_idle": ("💤 Xayrli tun: necha daqiqa jim turgan lidga yuborsin? Masalan <code>30</code> yoki "
                        "<code>1 soat</code>. <code>-</code> — umumiy ⏳ Jim turgan bilan bir xil.",
                        "💤 «Спокойной ночи»: сколько минут лид должен молчать? Например <code>30</code> или "
                        "<code>1ч</code>. <code>-</code> — как общий ⏳ Молчит."),
    "push_repeat_minutes": ("🔁 Bir lidga Push'lar orasida kamida qancha vaqt o'tsin? Masalan <code>60</code>, "
                            "<code>2 soat</code> yoki <code>0</code> — cheklovsiz (bir kunda bir necha Push ham ketadi). "
                            "Bitta Push raqami bir lidga baribir bir marta ketadi.",
                            "🔁 Сколько минимум между Пушами одному лиду? Например <code>60</code>, <code>2ч</code> "
                            "или <code>0</code> — без ограничения. Один и тот же Пуш лиду всё равно уходит один раз."),
    "crm_cold_after": ("🧊 Necha ta Push'ga javob bermasa, oddiy Push to'xtasin? Son yozing (1–20), masalan <code>3</code>.",
                       "🧊 После скольких Пушей без ответа больше не слать обычный Пуш? Число 1–20, например "
                       "<code>3</code>."),
    "range": ("Sana oralig'i: <code>01.10.2026 20.10.2026</code> yoki bitta sana (o'sha kundan bugungacha).",
              "Даты: <code>01.10.2026 20.10.2026</code> или одна дата (с неё по сегодня)."),
}


@screen("xo", "full")
async def settings(ctx, r: Req):
    db = ctx.crm_pusher.prefs                      # har sherikning o'z sozlamalari (egasi, 2026-12-21)
    a = r.args
    if a and a[0] == "speed":
        order = ["slow", "normal", "fast"]
        cur = db.get("push_speed") if db.get("push_speed") in order else "normal"
        db.set("push_speed", order[(order.index(cur) + 1) % 3])
        ui.view(r, "xo")
    elif a and a[0] == "chain":
        db.set("crm_chain", "0" if ctx.crm_pusher.chain_on() else "1")
        ui.view(r, "xo")
    elif a and a[0] == "var":                      # 🎲 variantlar: tasodifiy ↔ navbat bilan (egasi, 2026-12-22)
        db.set("push_var_order", "" if ctx.crm_pusher.var_queue() else VAR_QUEUE)
        ui.view(r, "xo")
    elif a and a[0] == "tidy":                     # 🗄 hamma sheriklar uchun bitta (fondagi ish)
        ctx.db.set("crm_tidy_off", "0" if ctx.db.flag("crm_tidy_off") else "1")
        ui.view(r, "xo")
    elif a and a[0] in SET_ASK:
        ui.ask(r, "xset", "xop" if a[0] == "range" else "xo", key=a[0])
        return ui.join(title("⚙️", r.L("PUSH SOZLAMASI", "НАСТРОЙКА ПУША")), "",
                       card([r.L(*SET_ASK[a[0]])])), ui.cancel_kb(r, "xop" if a[0] == "range" else "xo")
    mins = r.L("daq", "мин")
    n = ctx.crm_pusher.limit()
    lines = [f"🔢 {r.L('Bir martada', 'За раз')} — <b>{n or r.L('hammasiga', 'всем')}</b>",
             f"⚡ {r.L('Tezlik', 'Скорость')} — {_speed_text(ctx, r)}",
             f"⏱ {r.L('Bo‘lib yuborish', 'Частями')} — {_drip_text(ctx, r)}",
             f"⏳ {r.L('Jim turgan', 'Молчит')} — {db.get_int('push_idle_minutes')} {mins} "
             f"<i>({r.L('shu vaqt ichida gaplashganlarga yuborilmaydi', 'кто общался за это время — не шлём')})</i>",
             f"💤 {r.L('Xayrli tun jim turgan', 'Спок. ночи: молчит')} — {_night_text(ctx, r)}",
             f"🔁 {r.L('Takror', 'Повтор')} — {_repeat_text(r, ctx.crm_pusher.repeat_minutes())} "
             f"<i>({r.L('bir lidga Push‘lar orasida', 'между Пушами одному лиду')})</i>",
             f"🗓 {r.L('Davr', 'Период')} — {_period_text(ctx, r)} "
             f"<i>({r.L('CRM‘dagi hamma lid, shu davrda yozishganlari', 'все лиды CRM, кто переписывался за период')})</i>",
             f"⛓ {r.L('Zanjir', 'Цепочка')} — " + (r.L("✅ yoqilgan (har lid navbatdagi Push'ni oladi)",
                                                      "✅ вкл (каждый лид получает следующий Пуш)")
                                                if ctx.crm_pusher.chain_on() else
                                                r.L("o'chiq (hammaga 📚 hozirgi Push)", "выкл (всем 📚 текущий Пуш)")),
             f"🎲 {r.L('Variantlar', 'Варианты')} — " + (
                 r.L("navbat bilan (10 xil, 100 lid — har biri 10 taga; ortgani tasodifiy)",
                     "по очереди (10 вариантов, 100 лидов — каждому по 10; остаток случайно)")
                 if ctx.crm_pusher.var_queue() else r.L("tasodifiy (har lidga)", "случайно (каждому лиду)")),
             f"🧊 {r.L('Javobsiz', 'Без ответа')} — {ctx.crm_pusher.cold_after()} "
             f"<i>({r.L('shuncha Push‘ga javob bermaganga oddiy Push ketmaydi', 'столько Пушей без ответа — обычный Пуш не шлём')})</i>",
             f"🗄 {r.L('Avto-arxiv', 'Авто-архив')} — " + (r.L("o'chiq", "выкл") if ctx.db.flag("crm_tidy_off") else
                                                       r.L("✅ har soatda chatni o'chirgan / bloklagan lidlar CRM "
                                                           "«Архив»iga", "✅ каждый час удалившие чат / заблокировавшие "
                                                           "— в «Архив» CRM")),
             r.L("<i>FD'dagi lidga va bugun RD'ga o'tgan yangi lidga Push ketmaydi (stavka paytida hech narsa ketmasin).</i>",
                 "<i>Лиду в FD и новому за сегодня Пуш не уходит (во время ставки ничего не уйдёт).</i>")]
    btn = [(f"🔢 {r.L('Soni', 'Количество')}", "xo:push_limit"), (f"⚡ {r.L('Tezlik', 'Скорость')}", "xo:speed"),
           (f"⏱ {r.L('Bo‘lib', 'Частями')}", "xod"), (f"⏳ {r.L('Jim turgan', 'Молчит')}", "xo:push_idle_minutes"),
           (f"💤 {r.L('Xayrli tun', 'Спок. ночи')}", "xo:push_night_idle"),
           (f"🔁 {r.L('Takror', 'Повтор')}", "xo:push_repeat_minutes"), (f"🗓 {r.L('Davr', 'Период')}", "xop"),
           (f"⛓ {r.L('Zanjir', 'Цепочка')}", "xo:chain"), (f"🎲 {r.L('Variantlar', 'Варианты')}", "xo:var"), (f"🧊 {r.L('Javobsiz', 'Без ответа')}", "xo:crm_cold_after"),
           (f"🗄 {r.L('Avto-arxiv', 'Авто-архив')}", "xo:tidy")]
    return ui.join(title("⚙️", r.L("PUSH SOZLAMALARI", "НАСТРОЙКИ ПУША")), "", card(lines)), kb(*ui.grid(btn), nav(r, "u"))


def _night_text(ctx, r: Req) -> str:
    raw = (ctx.crm_pusher.prefs.get("push_night_idle") or "").strip()
    mins = r.L("daq", "мин")
    if raw.isdigit():
        return f"{int(raw)} {mins}"
    return r.L(f"umumiy ⏳ bilan bir xil ({ctx.crm_pusher.idle_for('day')} {mins})",
               f"как общий ⏳ ({ctx.crm_pusher.idle_for('day')} {mins})")


@on_input("xset", "full")
async def setting_in(ctx, r: Req, key: str):
    db, text = ctx.crm_pusher.prefs, (r.text or "").strip()
    if key == "push_limit":
        v = parse_number(text)
        if v is None or not 0 <= v <= 5000:
            return r.L("⚠️ 0 dan 5000 gacha son yozing", "⚠️ Напишите число от 0 до 5000")
        db.set(key, str(int(v)))
    elif key == "push_night_idle" and text in ("-", "—", "–"):
        db.set(key, "")
    elif key in ("push_idle_minutes", "push_repeat_minutes", "push_night_idle"):
        try:
            v = parse_minutes(text)
        except ValueError:
            return r.L("⚠️ Masalan: 60 yoki 2 soat", "⚠️ Например: 60 или 2ч")
        if key == "push_repeat_minutes" and v > REPEAT_MAX:
            return r.L("⚠️ Ko'pi bilan 7 kun", "⚠️ Не больше 7 дней")
        db.set(key, str(v))
    elif key == "crm_cold_after":
        v = parse_number(text)
        if v is None or not 1 <= v <= 20:
            return r.L("⚠️ 1 dan 20 gacha son yozing", "⚠️ Напишите число от 1 до 20")
        db.set(key, str(int(v)))
    elif key == "range":
        found = re.findall(DATE_RE, text)
        try:
            a = parse_date(found[0]) if found else None
            b = parse_date(found[1]) if len(found) > 1 else None
        except ValueError:
            a = None
        if a is None or (b is not None and b < a):
            return r.L("⚠️ Masalan: 01.10.2026 20.10.2026", "⚠️ Например: 01.10.2026 20.10.2026")
        db.set("push_range_from", a.isoformat())
        db.set("push_range_to", b.isoformat() if b else "")
        db.set("push_days", "0")
    else:
        ui.WAIT.pop(r.uid, None)
        return None
    ui.WAIT.pop(r.uid, None)
    r.args = []
    return await (period(ctx, r) if key == "range" else settings(ctx, r))


@screen("xod", "full")
async def drip(ctx, r: Req):
    """⏱ Bo'lib yuborish: N ta, keyin tanaffus (eski Push'dagi sozlamaning o'zi)."""
    db = ctx.crm_pusher.prefs
    if r.args and r.args[0] in {k or "0" for k, _u, _r in DRIPS}:
        db.set("push_drip", "" if r.args[0] == "0" else r.args[0])
        ui.view(r, "xod")
    cur = db.get("push_drip") or ""
    btn = [(("✅ " if k == cur else "") + r.L(uz, ru), f"xod:{k or '0'}") for k, uz, ru in DRIPS]
    lines = [r.L("Push bir yo'la emas, bo'lib-bo'lib ketadi: N ta, keyin tanaffus. Lidlar javob yozishga ulguradi.",
                 "Пуш идёт не разом, а частями: N штук, потом пауза. Лиды успевают ответить."),
             f"{r.L('Hozir', 'Сейчас')}: <b>{_drip_text(ctx, r)}</b>"]
    return ui.join(title("⏱", r.L("BO'LIB YUBORISH", "ЧАСТЯМИ")), "", card(lines)), kb(*ui.grid(btn, 2), nav(r, "xo"))


@screen("xop", "full")
async def period(ctx, r: Req):
    """🗓 Davr: Push faqat shu davrda yozishgan lidlarga (eski Push'dagi sozlamaning o'zi)."""
    db = ctx.crm_pusher.prefs
    if r.args and r.args[0] in {k for k, _u, _r in PERIODS}:
        db.set("push_range_from", "")
        db.set("push_range_to", "")
        db.set("push_days", "0" if r.args[0] == "all" else r.args[0])
        ui.view(r, "xop")
    cur = db.get_int("push_days") if not (db.get("push_range_from") or db.get("push_range_to")) else -1
    btn = [(("✅ " if (k == "all" and cur == 0) or (k.isdigit() and int(k) == cur) else "") + r.L(uz, ru), f"xop:{k}")
           for k, uz, ru in PERIODS]
    lines = [r.L("Lidlar vaqt o'tib soviydi. Push faqat shu davrda yozishgan lidlarga ketadi.",
                 "Лиды со временем остывают. Пуш — только тем, с кем была переписка в этот период."),
             f"{r.L('Hozir', 'Сейчас')}: <b>{_period_text(ctx, r)}</b>"]
    rows = ui.grid(btn, 3) + [[(r.L("📆 Sana oralig'i", "📆 Даты"), "xo:range")], nav(r, "xo")]
    return ui.join(title("🗓", r.L("PUSH DAVRI", "ПЕРИОД ПУША")), "", card(lines)), kb(*rows)


# ───────────────────────── 🔗 CRM ulanishi — ⚙️ Sozlamalarda (egasi, 2026-12-09: «har bir bo'lim alohida»): 📣 Push ham,
# 📎 Shablonlar ham CRM'ga shu bot va akkaunt orqali kiradi. 🔐 — CRM'ga kirib ko'rish (PIN so'ralsa — shu yerda).
def watch_line(ctx, r: Req) -> str:
    """🩺 CRM nazorati — oxirgi tekshiruv natijasi (bir-ikki qator)."""
    v = ctx.crm_watch.last
    if v is None:
        return r.L("🩺 CRM nazorati — har 30 daqiqada o'zi tekshiradi (hali tekshirmadi)",
                   "🩺 Контроль CRM — сам проверяет каждые 30 минут (ещё не проверял)")
    at = datetime.fromtimestamp(v["ts"], ctx.tz).strftime("%H:%M")
    if v["ok"] is None:
        why = {"pin": r.L("PIN kerak — «🔐 Kirishni tekshirish»", "нужен PIN — «🔐 Проверить вход»"),
               "no_acc": r.L("akkaunt ulanmagan", "аккаунт не подключён")}.get(v["note"], r.L("CRM ulanmagan", "CRM не подключён"))
        return f"🩺 {at} — {r.L('tekshirib bo‘lmadi', 'не удалось проверить')}: {why}"
    if v["ok"] and v["note"] == "paused":
        return f"🩺 {at} — " + r.L("⏸ CRM'da pauza (tanaffus) — bu xato emas", "⏸ В CRM пауза (перерыв) — это не ошибка")
    if v["ok"] and v["note"] == "off":
        return f"🩺 {at} — " + r.L("⏹ CRM'da smena boshlanmagan — bu xato emas", "⏹ Смена в CRM не начата — это не ошибка")
    if v["ok"]:
        return f"🩺 {at} — " + r.L("✅ CRM joyida, bot ishlaydi", "✅ CRM в порядке, бот работает")
    return f"🩺 {at} — ⚠️ " + "; ".join(h(r.L(u, ru)) for _k, u, ru in v["problems"][:3])


@screen("xk", "full")
async def crm_link(ctx, r: Req):
    if r.args and r.args[0] == "chk":
        err = _ready(ctx, r)
        if err:
            return err
        _check_job(ctx, r)
        ui.view(r, "xk")
        await ui.toast(ctx.bot, r.chat_id, r.L("⏳ CRM'ga kirib ko'ryapman — natija shu chatga keladi",
                                               "⏳ Пробую войти в CRM — результат придёт сюда"))
    acc = ctx.crm_pusher.account()
    if r.args and r.args[0] == "cw" and getattr(ctx, "crm_watch", None) is not None:      # 🩺 hozir tekshirish
        err = _ready(ctx, r)
        if err:
            return err
        await ui.toast(ctx.bot, r.chat_id, r.L("🩺 CRM'ni tekshiryapman…", "🩺 Проверяю CRM…"))
        try:
            await asyncio.wait_for(ctx.crm_watch.check(force_js=True), RESCAN_WAIT)
        except asyncio.TimeoutError:
            pass
        ui.view(r, "xk")
    if r.args and r.args[0] == "pf" and ctx.crm is not None:
        ctx.crm.pin_forget(acc)
        ui.view(r, "xk")
        await ui.toast(ctx.bot, r.chat_id, r.L("🗑 PIN unutildi — keyingi kirishda so'raladi",
                                               "🗑 PIN забыт — спросит при следующем входе"))
    bot = ctx.db.get("crm_bot")
    saved = bool(bot) and ctx.crm is not None and ctx.crm.pin_saved(acc)
    lines = [f"🤖 {r.L('CRM boti', 'Бот CRM')} — " + (f"@{h(bot)}" if bot else r.L("⚠️ ko'rsatilmagan", "⚠️ не указан")),
             f"📲 {r.L('Akkaunt', 'Аккаунт')} — {_acc_line(ctx, r)}",
             "🔐 PIN — " + (r.L("✅ eslab qolingan (bot o'zi kiritadi)", "✅ запомнен (бот вводит сам)") if saved else
                           r.L("hali yo'q — birinchi kirishda so'raladi va eslab qolinadi",
                               "пока нет — спросит при первом входе и запомнит"))]
    if getattr(ctx, "crm_watch", None) is not None:
        lines.append(watch_line(ctx, r))
    hint = [r.L("<i>🔐 Kirishni tekshirish — bot CRM'ga kirib ko'radi. PIN so'ralsa, shu chatga yozasiz — bot uni "
                "eslab qoladi.</i>",
                "<i>🔐 Проверить вход — бот войдёт в CRM. Если спросит PIN — напишете сюда, бот его запомнит.</i>")]
    rows = ui.grid([(f"🤖 {r.L('CRM boti', 'Бот CRM')}", "xb"), (f"📲 {r.L('Akkaunt', 'Аккаунт')}", "xa")])
    rows.append([(f"🔐 {r.L('Kirishni tekshirish', 'Проверить вход')}", "xk:chk")]
                + ([(f"🗑 {r.L('PIN unutilsin', 'Забыть PIN')}", "xk:pf")] if saved else []))
    if getattr(ctx, "crm_watch", None) is not None:
        rows.append([(f"🩺 {r.L('CRM ishlayaptimi — tekshirish', 'Работает ли CRM — проверить')}", "xk:cw")])
    rows.append(nav(r, "s"))
    return ui.join(title("🔗", "CRM", r.L("📣 Push va 📎 Shablonlar CRM'ga shu orqali kiradi",
                                          "📣 Пуш и 📎 Шаблоны входят в CRM через это")), "", card(lines), card(hint)), \
        kb(*rows)


@screen("xa", "full")
async def account(ctx, r: Req):
    cp = ctx.crm_pusher
    if len(r.args) >= 2 and r.args[0] == "s" and r.args[1].lstrip("-").isdigit():
        acc = int(r.args[1])
        if any(a == acc for a, _n, _o in _accounts(ctx, r)):
            cp.set_account(acc)
        ui.view(r, "xa")
    cur = None if cp.unset() else cp.account()
    lines = [r.L("📣 Push, 📎 Shablonlar va ⏱ Avto-dojim sizda shu akkaunt orqali ishlaydi: CRM shu akkauntda ochiladi. "
                 "Har kim o'zinikini tanlaydi.", "📣 Пуш, 📎 Шаблоны и ⏱ Авто-дожим у вас работают через этот "
                 "аккаунт: CRM открывается в нём. Каждый выбирает свой."),
             f"{r.L('Hozir', 'Сейчас')}: <b>{_acc_line(ctx, r)}</b>"]
    rows = [[(("✅ " if a == cur else "⚪ ") + ("🟢 " if online else "🔴 ") + name.removeprefix("📲 ")[:40], f"xa:s:{a}")]
            for a, name, online in _accounts(ctx, r)]
    rows.append(nav(r, "xk"))
    return ui.join(title("📲", r.L("CRM AKKAUNTI", "АККАУНТ CRM")), "", card(lines)), kb(*rows)


@screen("xb", "full")
async def bot_ask(ctx, r: Req):
    ui.ask(r, "xbot", "xk")
    cur = ctx.db.get("crm_bot")
    return ui.join(title("🤖", r.L("CRM BOTI", "БОТ CRM")), "", card([
        r.L("CRM ochiladigan botning username'ini yozing, masalan <code>@crm2048bot</code>.",
            "Напишите username бота, в котором открывается CRM, например <code>@crm2048bot</code>.")]
        + ([r.L(f"Hozir: @{h(cur)}", f"Сейчас: @{h(cur)}")] if cur else []))), ui.cancel_kb(r, "xk")


@on_input("xbot", "full")
async def bot_set(ctx, r: Req):
    u = P.norm_username((r.text or "").strip())
    if not u or not P.valid_username(u):
        return r.L("⚠️ Username noto'g'ri — masalan @crm2048bot", "⚠️ Неверный username — например @crm2048bot")
    ctx.db.set("crm_bot", u)
    ui.WAIT.pop(r.uid, None)
    if ctx.crm is not None:
        await ctx.crm.close()
    r.args = []
    return await crm_link(ctx, r)


def _check_job(ctx, r: Req, acc: int | None = None, bot: str | None = None) -> None:
    """🔐 CRM'ga kirib ko'rish (PIN so'ralsa — shu chatga, keyin bot uni eslab qoladi)."""
    acc = ctx.crm_pusher.account() if acc is None else acc
    chat, lang, uid = r.chat_id, r.lang, r.uid
    name = _acc_name(ctx, r, acc).removeprefix("📲 ") + (f" · @{bot}" if bot else "")
    L = (lambda uz, ru: ru if lang == "ru" else uz)

    async def job():
        try:
            s = ctx.crm.session(acc, pin_asker(ctx, chat, uid, lang, name), bot=bot)
            folder = await s.ensure_folder(PUSH_FOLDER)
            tpls = await s.templates(folder)
            rows = await s.chats("all")
            sts = await s.statuses()
            text = L(f"✅ {name}: CRM'ga kirildi. «{folder}» papkasida {len(tpls)} ta Push shabloni, ro'yxatda "
                     f"{len(rows)} ta chat, {len(sts)} ta lid statusi.",
                     f"✅ {name}: вход в CRM есть. В папке «{folder}» шаблонов Пуша: {len(tpls)}, чатов в списке: "
                     f"{len(rows)}, статусов лидов: {len(sts)}.")
            if len(rows) >= LIST_MAX:
                text += L(f" (CRM bir ro'yxatda {LIST_MAX} tagacha beradi.)", f" (CRM отдаёт в списке до {LIST_MAX}.)")
            if ctx.crm.pin_saved(acc, bot):
                text += L(" 🔐 PIN eslab qolingan — keyingi safar bot o'zi kiritadi.",
                          " 🔐 PIN запомнен — дальше бот введёт его сам.")
        except CrmError as exc:
            text = f"⚠️ {name}: CRM — {exc}"
        except Exception as exc:
            log.exception("CRM kirishni tekshirish")
            text = f"⚠️ {name}: CRM ({type(exc).__name__})"
        await ui.toast(ctx.bot, chat, text, KEEP_NOTE, html=False)
    ui.bg(job())


# ───────────────────────── 🔁 kim qo'shsa — ikkala CRM'ga (egasi, 2026-12-10: «sherik yozuvi kerak emas, undan ko'ra
# kim shablon qo'shsa, ikkalasiga ham qo'shilsin»). 📎 Shablonlar'ga qo'shilgan (📥 guruhdan ko'chirilgan ham) shablon
# boshqa egalarning CRM akkauntiga ham o'sha nomli papkaga qo'shiladi; ✏️ nomi va 🗑 o'chirish ham u yerda — qaysi tomonda
# o'zgartirilsa ham. 📤 (📎 Shablonlar'da) — oldin qo'shilganlarini bir marta. Sozlash yo'q: akkauntlar — har egasining o'zi
# (CrmPusher.accounts). PIN — har kim o'z akkauntida bir marta (🔐), keyin eslab qolinadi.
_MLOCK = asyncio.Lock()
_COPY = {"busy": False}


def _main_bot(ctx) -> str:
    return (ctx.db.get("crm_bot") or "").strip().lstrip("@")


def _targets(ctx) -> list[int]:
    """Shablon yana qaysi akkauntlarga qo'shiladi: boshqa egalarning CRM akkauntlari."""
    cp = ctx.crm_pusher
    mine = cp.account()
    return [a for a in cp.accounts() if a != mine]


def _mnote(r: Req, err: str | None) -> str:
    """Ikkinchi CRM natijasi panel uchun: None — boshqa akkaunt yo'q (hech narsa yozilmaydi)."""
    if err is None:
        return ""
    if not err:
        return r.L("🔁 Ikkinchi CRM'da ham ✅", "🔁 Во второй CRM тоже ✅")
    return "⚠️ " + r.L("🔁 Ikkinchi CRM'da bo'lmadi: ", "🔁 Во второй CRM не вышло: ") + err.removeprefix("⚠️ ")


async def _mirror_do(ctx, r: Req, acc: int, fn, timeout: float = PREVIEW_WAIT) -> str:
    tok = NO_PIN.set(True)                             # u yerda PIN so'ralsa — eslab qolingani; bo'lmasa xato
    try:
        s = ctx.crm.session(acc)
        async with _MLOCK:
            return await asyncio.wait_for(fn(s), timeout)
    except Exception as exc:
        return _crm_err(r, exc)
    finally:
        NO_PIN.reset(tok)


async def _each(ctx, r: Req, jobs: list) -> str | None:
    """[(akkaunt, fn)] — hammasi; -> None (hech narsa yo'q), "" (hammasi ✅) yoki birinchi xato."""
    if not jobs:
        return None
    errs = [e for e in [await _mirror_do(ctx, r, acc, fn, t) for acc, fn, t in jobs] if e]
    return errs[0] if errs else ""


async def mirror_add(ctx, r: Req, folder: str, name: str, p: dict, src: str) -> str | None:
    """📎 qo'shilgan shablon boshqa egalarning CRM'iga ham. -> None, "" (qo'shildi) yoki xato sababi."""
    if not src:
        return None
    mine = ctx.crm_pusher.account()

    def job(acc):
        async def go(s):
            f = await s.ensure_folder(folder)
            tid, _k = await _put(s, f, name, p)
            ctx.db.run("INSERT OR REPLACE INTO crm_mirror(src, dst, folder, bot, acc_id, ts, src_acc) VALUES(?,?,?,?,?,?,?)",
                       (f"{src}@{acc}", tid, f, _main_bot(ctx).lower(), acc, int(time.time()), mine))
            return ""
        return go
    return await _each(ctx, r, [(acc, job(acc), 300) for acc in _targets(ctx)])


def _links(ctx, tid: str) -> list[dict]:
    """Shu shablonning boshqa CRM'lardagi nusxalari {acc, tid, folder, key} — qaysi tomonda qo'shilgan bo'lsa ham."""
    cp = ctx.crm_pusher
    mine, shared = cp.account(), cp.shared()
    out = []
    for row in ctx.db.all("SELECT * FROM crm_mirror WHERE src=? OR src LIKE ?", (tid, f"{tid}@%")):
        if (row["src_acc"] or shared) == mine and row["acc_id"] != mine:          # bu yerdan qo'shilgan → u yerdagisi
            out.append({"acc": row["acc_id"], "tid": row["dst"], "folder": row["folder"], "key": row["src"]})
    for row in ctx.db.all("SELECT * FROM crm_mirror WHERE dst=? AND acc_id=?", (tid, mine)):
        acc = row["src_acc"] or shared                                           # u yerdan qo'shilgan → asli
        if acc != mine:
            out.append({"acc": acc, "tid": row["src"].split("@")[0], "folder": row["folder"], "key": row["src"]})
    return out


async def mirror_rename(ctx, r: Req, src: str, name: str) -> str | None:
    def job(x):
        async def go(s):
            t = next((y for y in await s.templates(x["folder"]) if y["id"] == x["tid"]), None)
            if t is None:
                return r.L("u yerda bu shablon topilmadi", "там этого шаблона нет")
            await s.tpl_rename(t, name)
            return ""
        return go
    return await _each(ctx, r, [(x["acc"], job(x), PREVIEW_WAIT) for x in _links(ctx, src)])


async def mirror_off(ctx, r: Req, src: str) -> str | None:
    def job(x):
        async def go(s):
            try:
                await s.tpl_off(x["tid"])
            except CrmError as exc:
                if exc.status != 404:                  # u yerda allaqachon o'chirilgan — yaxshi
                    raise
            ctx.db.run("DELETE FROM crm_mirror WHERE src=?", (x["key"],))
            return ""
        return go
    return await _each(ctx, r, [(x["acc"], job(x), PREVIEW_WAIT) for x in _links(ctx, src)])


@screen("xm", "full")
async def mirror_home(ctx, r: Req):
    """Eski «👥 Sherik CRM» tugmasi (oldingi xabarlarda) — endi sozlash yo'q: 🔗 CRM."""
    r.args = []
    return await crm_link(ctx, r)


def _copy_job(ctx, r: Req) -> None:
    """📤 O'z CRM'ingizdagi hamma oddiy shablon (o'z papkalaringiz, «PUSH»siz) — boshqa egalarning CRM'iga, o'sha nomli
    papkalarga. Oldin ko'chirilgani (crm_mirror, qaysi tomondan bo'lsa ham) qayta ko'chmaydi. Zanjir va albom — ko'chmaydi
    (CRM ularni bir bo'lakda bermaydi). Shablon nomi va fayli faqat ko'chirish paytida xotirada (bazaga yozilmaydi)."""
    chat, lang = r.chat_id, r.lang
    L = (lambda uz, ru: ru if lang == "ru" else uz)
    R2 = _LangR(lang)

    async def job():
        n = {"ok": 0, "had": 0, "chain": 0, "big": 0, "bad": 0}
        why, stop = "", ""
        _COPY["busy"] = True
        tok = NO_PIN.set(True)
        try:
            src = ctx.crm.session(ctx.crm_pusher.account())
            bad_row = 0
            for key, _label in await asyncio.wait_for(_tpl_folders(ctx), PREVIEW_WAIT):
                async with _TLOCK:
                    items = await asyncio.wait_for(src.templates(key), PREVIEW_WAIT)
                for t in items:
                    if not t.get("edit"):
                        continue                               # jamoa/umumiy — hammaga o'zi ko'rinadi
                    if _links(ctx, t["id"]):
                        n["had"] += 1
                        continue
                    try:
                        p = await _payload(src, t)
                    except Exception as exc:
                        n["bad"] += 1
                        why = why or _crm_err(R2, exc)
                        continue
                    if isinstance(p, str):
                        n[{"chain": "chain", "big": "big"}.get(p, "bad")] += 1
                        continue
                    err = await mirror_add(ctx, R2, key, t["title"], p, t["id"])
                    if err is None:
                        stop = L("ikkinchi CRM akkaunti yo'q", "второго аккаунта CRM нет")
                        break
                    if err:
                        n["bad"] += 1
                        why = why or err
                        bad_row += 1
                        if bad_row >= 3:                       # ketma-ket 3 ta — u yerdagi CRM ishlamayapti
                            stop = err
                            break
                    else:
                        n["ok"] += 1
                        bad_row = 0
                if stop:
                    break
        except Exception as exc:
            stop = _crm_err(R2, exc)
            if not isinstance(exc, CrmError):
                log.exception("📤 hammasini ko'chirish")
        finally:
            NO_PIN.reset(tok)
            _COPY["busy"] = False
        out = [L("📤 <b>Ikkinchi CRM'ga ko'chirish</b>", "📤 <b>Копирование во вторую CRM</b>"),
               L(f"✅ ko'chirildi: {n['ok']}", f"✅ скопировано: {n['ok']}")]
        if n["had"]:
            out.append(L(f"⏭ oldin ko'chirilgan: {n['had']}", f"⏭ уже были: {n['had']}"))
        if n["chain"]:
            out.append(L(f"⛓ zanjir/albom — ko'chmaydi: {n['chain']} (CRM'da qo'lda)",
                         f"⛓ цепочки/альбомы не копируются: {n['chain']} (вручную в CRM)"))
        if n["big"]:
            out.append(L(f"📦 50 MB dan katta: {n['big']}", f"📦 больше 50 МБ: {n['big']}"))
        if n["bad"]:
            out.append(L(f"✖️ bo'lmadi: {n['bad']}", f"✖️ не вышло: {n['bad']}")
                       + (f" — {why.removeprefix('⚠️ ')}" if why else ""))     # _crm_err — allaqachon xavfsiz
        if stop:
            out.append("⚠️ " + L("To'xtadi: ", "Остановлено: ") + stop.removeprefix("⚠️ ")
                       + L(" — qayta bossangiz, qolganidan davom etadi.", " — нажмите снова, продолжит с оставшихся."))
        await ui.toast(ctx.bot, chat, "\n".join(out), KEEP_LONG)
    ui.bg(job())


class _LangR:
    """Fondagi ish uchun tilni biladigan kichik Req o'rnini bosuvchi (r.L)."""

    def __init__(self, lang: str):
        self.lang = lang

    def L(self, uz: str, ru: str) -> str:
        return ru if self.lang == "ru" else uz


# ───────────────────────── ➕ yangi Push (media yoki matn → nom → CRM'dagi «PUSH» papkasiga)
@screen("xn", "full")
async def new_ask(ctx, r: Req):
    err = _ready(ctx, r)
    if err:
        return err
    ui.ask(r, "xnew", "u")
    return ui.join(title("➕", r.L("YANGI PUSH", "НОВЫЙ ПУШ")), "", card([
        r.L("Yuboring yoki pereslat qiling: 🎤 ovozli, ⭕ кружок, 🎬 video, 🖼 rasm, fayl (20 MB gacha) yoki matn. "
            "Media ostidagi yozuv ham birga ketadi.",
            "Пришлите или перешлите: 🎤 голосовое, ⭕ кружок, 🎬 видео, 🖼 фото, файл (до 20 МБ) или текст. "
            "Подпись к медиа тоже уйдёт."),
        r.L(f"Bot uni CRM'dagi alohida «{PUSH_FOLDER}» papkasiga shablon qilib qo'shadi — oddiy shablonlarga "
            "aralashmaydi. Matn tarjima qilinmaydi: qanday yozsangiz, lidga aynan shunday ketadi.",
            f"Бот добавит его шаблоном в отдельную папку «{PUSH_FOLDER}» в CRM — не смешивается с обычными "
            "шаблонами. Текст не переводится: как напишете, так лиду и уйдёт."),
        r.L("🎲 <b>Har lidga boshqa matn</b> (Telegram qoidalari uchun) — ikki usul, ikkalasi birga ham bo'ladi:",
            "🎲 <b>Каждому лиду другой текст</b> (для правил Telegram) — два способа, можно вместе:"),
        r.L("• bo'laklar: <code>{Assalomu alaykum|Salom|Hayrli kun}! {Narxlar tushdi|Chegirma boshlandi}</code> — bot "
            "ulardan turli matnlar yig'adi (3 × 2 = 6 xil);",
            "• части: <code>{Здравствуйте|Добрый день}! {Цены снижены|Началась скидка}</code> — бот соберёт из них "
            "разные тексты (2 × 2 = 4);"),
        r.L("• tayyor matnlar: har birini alohida qatordagi <code>---</code> bilan ajrating yoki raqamlang: "
            "<code>1) Xayrli kech</code>, <code>2) Assalomu alaykum</code>, <code>3) Salom</code>.",
            "• готовые тексты: разделите их строкой <code>---</code> или пронумеруйте: "
            "<code>1) Добрый вечер</code>, <code>2) Здравствуйте</code>, <code>3) Привет</code>."),
        r.L(f"Har lidga variantlardan biri tasodifiy ketadi (eng ko'pi {V.MAX} xil). Bot matnni o'zi o'ylab topmaydi. "
            "Tayyor matnlar aynan siz yozgandek ketadi; <code>{…|…}</code> dan yig'ilgani tartibga keltiriladi. "
            "Media ostidagi yozuvda ham ishlaydi.",
            f"Каждому лиду уходит случайный вариант (до {V.MAX}). Бот текст не сочиняет. Готовые тексты уходят "
            "в точности как написаны; собранные из <code>{…|…}</code> приводятся в порядок. Работает и в подписи к медиа."),
        r.L("Nomni bot o'zi beradi. Bu yangi raqamli Push bo'ladi" + (" — ⛓ zanjirning oxiriga qo'shiladi."
                                                                      if ctx.crm_pusher.chain_on() else "."),
            "Название бот даст сам. Это будет новый Пуш с номером" + (" — встанет в конец ⛓ цепочки."
                                                                       if ctx.crm_pusher.chain_on() else ".")),
        r.L("🚀 Keyin: 🌅 / ☀️ / 🌙 tugmasi → «Nechta lidga?» — son yozsangiz, Push darhol boshlanadi. Botga shunchaki "
            "yuborsangiz ham bo'ladi (bu tugmasiz). Sherigingizga «Push qo'shildi» xabari boradi.",
            "🚀 Потом: кнопка 🌅 / ☀️ / 🌙 → «Скольким лидам?» — напишите число, и Пуш сразу начнётся. Можно и "
            "просто прислать боту (без этой кнопки). Партнёру придёт «Пуш добавлен».")])), \
        ui.cancel_kb(r, "u")


def _media_of(m):
    """(CRM turi, file_id, hajm, mime, fayl nomi) yoki None."""
    if m.voice:
        return "voice", m.voice.file_id, m.voice.file_size, m.voice.mime_type or "audio/ogg", ""
    if m.video_note:
        return "round", m.video_note.file_id, m.video_note.file_size, "video/mp4", "round.mp4"
    if m.video:
        return "video", m.video.file_id, m.video.file_size, m.video.mime_type or "video/mp4", m.video.file_name or "video.mp4"
    if m.animation:
        a = m.animation
        return "video", a.file_id, a.file_size, a.mime_type or "video/mp4", a.file_name or "video.mp4"
    if m.photo:
        ph = m.photo[-1]
        return "photo", ph.file_id, ph.file_size, "image/jpeg", "photo.jpg"
    if m.audio:
        return "voice", m.audio.file_id, m.audio.file_size, m.audio.mime_type or "audio/mpeg", ""
    if m.document:
        d = m.document
        return "file", d.file_id, d.file_size, d.mime_type or "application/octet-stream", d.file_name or "file"
    return None


async def _take(ctx, r: Req) -> dict | str:
    """Yuborilgan (yoki pereslat qilingan) media/matn -> {kind, text, data, mime, name} yoki xato matni."""
    m = r.message
    found = _media_of(m) if m is not None else None
    if found is None:
        text = (m.text if m is not None and m.text else r.text or "").strip()
        if not text:
            return r.L("⚠️ Media yoki matn yuboring", "⚠️ Пришлите медиа или текст")
        if len(text) > 4000:
            return r.L("⚠️ 4000 belgidan oshmasin", "⚠️ Не больше 4000 символов")
        return {"kind": "text", "text": text, "data": b"", "mime": "", "name": ""}
    kind, file_id, size, mime, name = found
    if size and size > MAX_MEDIA:
        return r.L("⚠️ 20 MB dan katta — kichikroq yuboring", "⚠️ Больше 20 МБ — пришлите поменьше")
    try:
        buf = io.BytesIO()
        await ctx.bot.download(file_id, destination=buf)
    except Exception as exc:
        return r.L(f"⚠️ Yuklab bo'lmadi ({type(exc).__name__})", f"⚠️ Не удалось скачать ({type(exc).__name__})")
    return {"kind": kind, "text": (m.caption or "").strip()[:4000], "data": buf.getvalue(), "mime": mime, "name": name}


async def _put(s, folder: str, name: str, p: dict) -> tuple[str, str]:
    """Faylni CRM'ga yuklab, papkaga shablon qo'shadi -> (shablon ID, CRM'dagi turi)."""
    f, kind = None, p["kind"]
    if kind != "text":
        try:
            f = await s.upload(kind, p["data"], p["mime"])
        except CrmError:
            if kind != "round":
                raise
            kind = "video"                                  # CRM кружок'ni qabul qilmasa — oddiy video
            f = await s.upload(kind, p["data"], p["mime"])
    return await s.add_template(folder, name, kind, f, p["name"], p["text"]), kind


async def _payload(src, t: dict) -> dict | str:
    """CRM shabloni → _put uchun {kind, text, data, mime, name} (fayl faqat xotirada) yoki sabab: "chain" (zanjir yoki
    albom — CRM bir bo'lakda bermaydi), "big" (50 MB dan katta), "empty"."""
    if t.get("parts") or t["kind"] not in KIND_UZ:
        return "chain"
    txt = (t.get("ru") or t.get("uz") or "").strip()
    p = {"kind": t["kind"], "text": txt, "data": b"", "mime": "", "name": ""}
    if t["kind"] == "text":
        return p if txt else "empty"
    async with _TLOCK:
        data, ctype = await asyncio.wait_for(src.tpl_media(t), 300)
    if not data:
        return "empty"
    if len(data) > BIN_MAX:
        return "big"
    mime = (ctype or "").split(";")[0].strip() or "application/octet-stream"
    p.update(data=data, mime=mime, name={"round": "round.mp4", "video": "video.mp4", "photo": "photo.jpg",
                                          "file": "file"}.get(t["kind"], ""))
    return p


# ───────────────────────── 📚 umumiy Push ro'yxati (egasi, 2026-12-10: «bitta umumiy ro'yxat»): har Push har sherikning
# CRM'ida o'z shabloni bilan. Yangi Push — hammasiga birdan; shabloni yo'q Push (oldin qo'shilgan yoki sherik CRM'i
# keyin ulangan) — bot o'zi boshqa sherikning CRM'idagi nusxasidan ko'chiradi. Nomi va fayli faqat ko'chirish paytida
# xotirada.
SYNC: dict[int, dict] = {}                       # akkaunt → {"busy", "ts", "ok", "bad", "why"}
SYNC_EVERY = 120                                 # muvaffaqiyatsiz bo'lsa — shuncha soniyadan keyin qayta


async def sync_pushes(ctx, acc: int, lang: str = "uz") -> dict:
    """Shu akkaunt CRM'ida shabloni yo'q 📚 Push'larni boshqa sherikning CRM'idan ko'chiradi. -> {ok, bad, why}."""
    cp = ctx.crm_pusher
    st = SYNC.setdefault(acc, {"busy": False, "ts": 0.0, "ok": 0, "bad": 0, "why": ""})
    if st["busy"] or ctx.crm is None or ctx.crm.client_of(acc) is None or not cp.missing(acc):
        return st
    st.update(busy=True, ts=time.monotonic(), ok=0, bad=0, why="")
    R2 = _LangR(lang)
    tok = NO_PIN.set(True)                             # fonda PIN so'ralmaydi — eslab qolingani bo'lsa o'zi
    try:
        dst, src_of = ctx.crm.session(acc), {}
        for p in cp.missing(acc):
            done = True
            for n in range(cp.nvars(p)):                   # 🎲 har variant alohida shablon
                if cp.var(p["id"], acc, n):
                    continue
                done = await _sync_one(ctx, cp, R2, st, src_of, p["id"], acc, n, dst) and done
            if not done:
                st["bad"] += 1
    finally:
        NO_PIN.reset(tok)
        st["busy"] = False
        st["ts"] = time.monotonic()
    return st


async def _sync_one(ctx, cp, R2, st: dict, src_of: dict, pid: int, acc: int, n: int, dst) -> bool:
    """Bitta Push (varianti n) shablonini boshqa sherikning CRM'idan shu akkauntga ko'chiradi."""
    for sa in [a for a in cp.accounts() if a != acc] + [r["acc_id"] for r in ctx.db.all(
            "SELECT DISTINCT acc_id FROM crm_push_tpl WHERE push_id=? AND acc_id<>?", (pid, acc))]:
        stid = cp.var(pid, sa, n)
        if not stid or ctx.crm.client_of(sa) is None:
            continue
        try:
            if sa not in src_of:
                s = ctx.crm.session(sa)
                f = await asyncio.wait_for(s.ensure_folder(PUSH_FOLDER), PREVIEW_WAIT)
                items = remember(await asyncio.wait_for(s.templates(f), PREVIEW_WAIT))
                src_of[sa] = (s, {t["id"]: t for t in items})
            s, items = src_of[sa]
            t = items.get(stid)
            if t is None:
                continue
            pay = await _payload(s, t)
            if isinstance(pay, str):
                st["why"] = st["why"] or {"chain": R2.L("zanjir yoki albom — CRM'da qo'lda qo'shing",
                                                        "цепочка или альбом — добавьте в CRM вручную"),
                                          "big": R2.L("fayl 50 MB dan katta", "файл больше 50 МБ")}.get(
                                              pay, R2.L("shablon bo'sh", "шаблон пустой"))
                return False
            if "fold" not in src_of:
                src_of["fold"] = await asyncio.wait_for(dst.ensure_folder(PUSH_FOLDER), PREVIEW_WAIT)
            tid, _k = await asyncio.wait_for(_put(dst, src_of["fold"], t["title"], pay), 300)
            cp.set_var(pid, acc, n, tid)
            TNAME[tid] = t["title"]
            st["ok"] += 1
            return True
        except Exception as exc:
            st["why"] = st["why"] or _crm_err(R2, exc)
            if not isinstance(exc, (CrmError, asyncio.TimeoutError)):
                log.exception("📚 Push'ni sherik CRM'iga ko'chirish")
    return False


def sync_start(ctx, acc: int, lang: str = "uz") -> None:
    """Fonda ko'chirish (ekran kutib qolmaydi). Oxirgi urinish muvaffaqiyatsiz bo'lsa — SYNC_EVERY dan keyin qayta."""
    st = SYNC.get(acc) or {}
    if st.get("busy") or ctx.crm is None or ctx.crm.client_of(acc) is None or not ctx.crm_pusher.missing(acc):
        return
    if st.get("bad") and time.monotonic() - st.get("ts", 0) < SYNC_EVERY:
        return
    SYNC.setdefault(acc, {"busy": False, "ts": 0.0, "ok": 0, "bad": 0, "why": ""})["busy"] = True

    async def job():
        SYNC[acc]["busy"] = False
        await sync_pushes(ctx, acc, lang)
    ui.bg(job())


def sync_note(ctx, r: Req, acc: int) -> str:
    """📣 bosh sahifa uchun: shabloni bu CRM'da yo'q Push'lar — ko'chirilmoqda yoki nega bo'lmadi."""
    cp = ctx.crm_pusher
    miss = cp.missing(acc)
    if not miss or ctx.crm is None or not ctx.db.get("crm_bot"):
        return ""
    sync_start(ctx, acc, r.lang)
    st = SYNC.get(acc) or {}
    if st.get("busy"):
        return r.L(f"⏳ {len(miss)} ta Push sizning CRM'ingizga ko'chirilmoqda («{PUSH_FOLDER}» papkasi)…",
                   f"⏳ {len(miss)} Пуш(а) копируются в вашу CRM (папка «{PUSH_FOLDER}»)…")
    if st.get("bad"):
        return (r.L(f"⚠️ {len(miss)} ta Push sizning CRM'ingizga ko'chmadi", f"⚠️ {len(miss)} Пуш(а) не скопированы в "
                    "вашу CRM") + (f": {st['why'].removeprefix('⚠️ ')}" if st.get("why") else "")
                + r.L(" — ⚙️ → 🔗 CRM → 🔐 Kirishni tekshirish; keyin o'zi qayta uradi.",
                      " — ⚙️ → 🔗 CRM → 🔐 Проверить вход; потом бот повторит сам."))
    return r.L(f"⏳ {len(miss)} ta Push sizning CRM'ingizga ko'chiriladi…", f"⏳ {len(miss)} Пуш(а) будут скопированы "
               "в вашу CRM…")


@on_input("xnew", "full")
async def new_got(ctx, r: Req):
    p = await _take(ctx, r)
    if isinstance(p, str):
        return p
    return _ask_slot(r, p)


# ───────────────────────── 🚀 Push bir bosishda (egasi, 2026-12-22: «botga Push yubordim — ko'p 1) 2) qilib yoki
# bitta; bot nechta lidga ekanini so'raydi, jim turganlarni so'ramasin — sozlamada to'g'rilab qo'yaman; sonini yozsam —
# "ish boshlandi" desin»; «Push tashlaganimda kechki, kunduzgi, ertalabki tugma chiqarsin, keyin sonini so'rasin»;
# «Push qo'shsam — sherigimga xabar borsin: nimaligi, 🚀 Start va 👌 OK; Start'ni bossa — mendan qanday so'rasa, shunday»)
QPEND: dict[int, dict] = {}                        # egasi -> yangi Push (CRM'ga hali qo'shilmagan) — faqat xotirada
KIND_WORD = {"video": ("🎬 video", "🎬 видео"), "round": ("⭕ krujok", "⭕ кружок"), "voice": ("🎤 ovoz", "🎤 голос"),
             "photo": ("🖼 rasm", "🖼 фото"), "file": ("📄 fayl", "📄 файл"), "text": ("✏️ matn", "✏️ текст")}
SEND_AS = {"voice": ("send_voice", "voice"), "round": ("send_video_note", "video_note"), "video": ("send_video", "video"),
           "photo": ("send_photo", "photo"), "file": ("send_document", "document")}
SLOT_HINT = ("🌅 — bugun gaplashmaganlarga · ☀️ / 🌙 — oxirgi yozishmasi eng yangisidan · 💤 — xayrli tun: bugun "
             "gaplashganlardan boshlab",
             "🌅 — кто сегодня не общался · ☀️ / 🌙 — от самой свежей переписки · 💤 — спокойной ночи: начиная с "
             "сегодняшних")


def _what_lines(r: Req, kind: str, text: str) -> list[str]:
    """Push nima: turi, matni (🎲 bo'lsa — nechta xil va birinchilari)."""
    texts = V.build(text) if text else []
    head = r.L(*KIND_WORD.get(kind, ("📄 fayl", "📄 файл")))
    lines = [head + (f": <i>«{h(_short(texts[0]))}»</i>" if len(texts) == 1 else "")]
    if len(texts) > 1:
        lines.append(r.L(f"🎲 {len(texts)} xil matn — har lidga tasodifiy biri:",
                         f"🎲 {len(texts)} вариантов — каждому лиду случайный:"))
        lines += [f"{k}) <i>{h(_short(t, 70))}</i>" for k, t in enumerate(texts[:3], 1)]
        if len(texts) > 3:
            lines.append("…")
    return lines


def _slot_rows(r: Req, base: str) -> list:
    return [[(r.L("🌅 Ertalabki", "🌅 Утренний"), f"{base}:morning"), (r.L("☀️ Kunduzgi", "☀️ Дневной"), f"{base}:day")],
            [(r.L("🌙 Kechki", "🌙 Вечерний"), f"{base}:evening"), (r.L("💤 Xayrli tun", "💤 Спокойной ночи"), f"{base}:night")]]


def _ask_slot(r: Req, p: dict):
    """Yangi Push: avval qaysi Push (🌅/☀️/🌙), keyin «Nechta lidga?». Son yozilmaguncha CRM'ga hech narsa ketmaydi."""
    QPEND[r.uid] = p
    ui.WAIT.pop(r.uid, None)
    lines = _what_lines(r, p["kind"], p["text"]) + ["", r.L("<b>Qaysi Push?</b>", "<b>Какой Пуш?</b>"),
                                                     f"<i>{r.L(*SLOT_HINT)}</i>"]
    rows = _slot_rows(r, "xq:s") + [[(r.L("📚 Faqat qo'shish — keyin o'zim", "📚 Только добавить — потом сам"), "xq:add")],
                                    [(r.L("✖️ Bekor qilish", "✖️ Отмена"), "xq:x")]]
    return ui.join(title("🚀", r.L("YANGI PUSH", "НОВЫЙ ПУШ")), "", card(lines)), kb(*rows)


def _ask_n(r: Req, slot: str, head: list[str], back: str, pid: int = 0):
    ui.ask(r, "xqn", back, slot=slot, pid=pid)
    lines = head + ["", f"{r.L(*SLOT_NAME[slot])}",
                    r.L("🔢 <b>Nechta lidga yuboray?</b> Sonni yozing, masalan <code>15</code>.",
                        "🔢 <b>Скольким лидам отправить?</b> Напишите число, например <code>15</code>."),
                    r.L("<i>Jim turgan vaqt, statuslar va boshqa qoidalar — ⚙️ Push sozlamalaridagidek.</i>",
                        "<i>Время тишины, статусы и другие правила — как в ⚙️ настройках Пуша.</i>")]
    return ui.join(title("🚀", r.L("YANGI PUSH", "НОВЫЙ ПУШ") if not pid else f"PUSH №{pid}"), "", card(lines)), kb(
        [(r.L("‹ Orqaga", "‹ Назад"), back), (r.L("✖️ Bekor qilish", "✖️ Отмена"), "xq:x")])


def _short(t: str, n: int = 80) -> str:
    t = " ".join((t or "").split())
    return t if len(t) <= n else t[:n - 1] + "…"


async def free_push(ctx, r: Req):
    """Botga shunchaki yuborilgan matn yoki media (hech narsa kutilmayotganda) — yangi Push: 🌅/☀️/🌙 → «Nechta lidga?».
    Hech narsa CRM'ga ketmaydi, son yozilmaguncha. -> panel yoki None (Push emas)."""
    t = (r.text or "").strip()
    if ctx.crm is None or not ctx.db.get("crm_bot") or t.startswith("/") or re.fullmatch(r"[\d\s.,+\-]{1,20}", t or "x"):
        return None
    p = await _take(ctx, r)
    return None if isinstance(p, str) else _ask_slot(r, p)


@screen("xq", "full")
async def quick(ctx, r: Req):
    """xq:s:<slot> — yangi Push uchun son so'raladi; xq:b — Push tanlashga qaytish; xq:add — 📚 faqat qo'shish
    (keyin o'zi 🌅/☀️/🌙 bilan, avvalgidek); xq:x — bekor."""
    a = r.args
    p = QPEND.get(r.uid)
    if a and a[0] == "x":
        QPEND.pop(r.uid, None)
        r.args = []
        return await home(ctx, r)
    if p is None:
        r.args = []
        return await home(ctx, r)
    if a and a[0] == "add":
        QPEND.pop(r.uid, None)
        return await _create(ctx, r, p, "")
    if len(a) >= 2 and a[0] == "s" and a[1] in SLOT_ICON:
        return _ask_n(r, a[1], _what_lines(r, p["kind"], p["text"]), "xq:b")
    return _ask_slot(r, p)


quick_add = quick                                  # eski nom (testlar)


@screen("xps", "full")
async def partner_start(ctx, r: Req):
    """Sherik qo'shgan Push xabaridagi «🚀 Start»: xps:<№> — 🌅/☀️/🌙; xps:<№>:<slot> — «Nechta lidga?»."""
    cp = ctx.crm_pusher
    pid = int(r.args[0]) if r.args and r.args[0].isdigit() else 0
    p = cp.get(pid) if pid else None
    if p is None or p["archived"]:
        await ui.toast(ctx.bot, r.chat_id, r.L("ℹ️ Bu Push ro'yxatdan olingan", "ℹ️ Этот Пуш убран из списка"))
        r.args = []
        return await home(ctx, r)
    err = _ready(ctx, r)
    if err:
        return err
    head = [f"📚 {_push_label(ctx, r, p)}"]
    if len(r.args) >= 2 and r.args[1] in SLOT_ICON:
        return _ask_n(r, r.args[1], head, f"xps:{pid}", pid)
    ui.WAIT.pop(r.uid, None)
    return ui.join(title("🚀", f"PUSH №{pid}"), "", card(head + ["", r.L("<b>Qaysi Push?</b>", "<b>Какой Пуш?</b>"),
                                                                  f"<i>{r.L(*SLOT_HINT)}</i>"])), \
        kb(*_slot_rows(r, f"xps:{pid}"), [(r.L("✖️ Bekor qilish", "✖️ Отмена"), "u")])


@on_input("xqn", "full")
async def quick_count(ctx, r: Req, slot: str = "day", pid: int = 0):
    raw = re.sub(r"\s", "", r.text or "")
    if not raw.isdigit() or not 1 <= int(raw) <= QUICK_MAX:
        return r.L(f"⚠️ Nechta lidga — 1 dan {QUICK_MAX} gacha son yozing, masalan 15",
                   f"⚠️ Скольким лидам — число от 1 до {QUICK_MAX}, например 15")
    slot = slot if slot in SLOT_ICON else "day"
    n, cp = int(raw), ctx.crm_pusher
    err = _ready(ctx, r)
    if err:
        return err
    if pid:                                              # mavjud Push (sherik qo'shgan) — shu akkauntdan
        ui.WAIT.pop(r.uid, None)
        acc, r.args = cp.account(), []
        if cp.running:
            return r.L("⏳ Push allaqachon ketyapti", "⏳ Рассылка уже идёт")
        if not cp.tpl(pid, acc):
            sync_start(ctx, acc, r.lang)
            return r.L("⏳ Bu Push sizning CRM'ingizga ko'chirilmoqda — bir-ikki daqiqadan keyin sonni yana yozing",
                       "⏳ Пуш копируется в вашу CRM — через минуту-две напишите число снова")
        _run_job(ctx, r, slot, {"push_id": pid, "limit": n})
        await asyncio.sleep(0)
        await ui.toast(ctx.bot, r.chat_id, _began(r, slot, pid, n))
        return await home(ctx, r)
    p = QPEND.pop(r.uid, None)
    ui.WAIT.pop(r.uid, None)
    r.args = []
    if p is None:
        return await home(ctx, r)
    if cp.running:                                       # boshqa Push ketyapti — bu Push ro'yxatga qo'shiladi
        start_push(ctx, r.uid, r.chat_id, r.lang, p)
        await ui.toast(ctx.bot, r.chat_id, r.L("⏳ Hozir boshqa Push ketyapti — bu Push 📚 ro'yxatga qo'shildi, u "
                                               "tugagach 🌅/☀️/🌙 bilan boshlang.", "⏳ Сейчас идёт другой Пуш — этот "
                                               "добавлен в 📚 список, запустите его 🌅/☀️/🌙 после."), KEEP_NOTE)
        return await home(ctx, r)
    done = asyncio.Event()
    pid = start_push(ctx, r.uid, r.chat_id, r.lang, p, done=done, quiet=True)
    acc = cp.account()

    async def go():
        try:
            await asyncio.wait_for(done.wait(), QUICK_ADD_WAIT)
        except asyncio.TimeoutError:
            return
        if cp.tpl(pid, acc) and not cp.running:          # CRM'ga qo'shilmasa — xatosi o'zi xabar qilingan
            _run_job(ctx, r, slot, {"push_id": pid, "limit": n})
    ui.bg(go())
    await ui.toast(ctx.bot, r.chat_id, _began(r, slot, pid, n))
    return await home(ctx, r)


def _began(r: Req, slot: str, pid: int, n: int) -> str:
    return r.L(f"🚀 Ish boshlandi: {SLOT_ICON[slot]} Push №{pid} — {n} tagacha lidga. Tugagach natija keladi.",
               f"🚀 Начал: {SLOT_ICON[slot]} Пуш №{pid} — до {n} лидов. Итог придёт по окончании.")


async def notify_partners(ctx, uid: int, pid: int, p: dict, name: str) -> None:
    """Push qo'shildi — boshqa sheriklarga: nima qo'shilgani (media — o'zi), «🚀 Start» va «👌 OK» (bosilsa — o'chadi)."""
    from aiogram.types import BufferedInputFile
    cp = ctx.crm_pusher
    others = [i for i in cp.people() if i != uid]
    nt = getattr(ctx, "notifier", None)
    locked = getattr(nt, "locked", None)
    for o in others:
        lang = ctx.lang(o) if hasattr(ctx, "lang") else "uz"
        r = _LangR(lang)
        lines = [r.L(f"🆕 <b>Sherigingiz yangi Push qo'shdi: №{pid}</b>", f"🆕 <b>Партнёр добавил новый Пуш: №{pid}</b>"),
                 f"<i>{h(name)}</i>"] + _what_lines(r, p["kind"], p["text"])
        text = "\n".join(lines)
        if locked is not None and locked(o):              # 🔒 qulf paytida — xabar kutib turadi (media'siz)
            await nt.send_keyed([o], text, kb([(r.L("🚀 Start", "🚀 Старт"), f"xpn:s:{pid}"),
                                                         (r.L("👌 OK", "👌 OK"), f"qn:pa:{pid}")]), key=f"pa:{pid}")
            continue
        media = None
        try:
            if p["kind"] != "text" and p.get("data"):     # nima qo'shilgani — o'zi (ko'rib / eshitib)
                meth, arg = SEND_AS.get(p["kind"], ("send_document", "document"))
                f = BufferedInputFile(p["data"], filename=p.get("name") or f"push{pid}")
                try:
                    media = await getattr(ctx.bot, meth)(o, **{arg: f})
                except Exception as exc:                   # media ketmasa ham — xabar baribir boradi
                    log.info("Sherikka Push media: %s", type(exc).__name__)
            extra = f":{media.message_id}" if media is not None else ""
            await ctx.bot.send_message(o, text, parse_mode="HTML", reply_markup=kb(
                [(r.L("🚀 Start", "🚀 Старт"), f"xpn:s:{pid}{extra}"), (r.L("👌 OK", "👌 OK"), f"xpn:ok:{pid}{extra}")]))
        except Exception as exc:                           # sherik botni bloklagan va h.k. — Push baribir qo'shilgan
            log.info("Sherikka Push xabari: %s", type(exc).__name__)


@screen("xpn", "full")
async def partner_note(ctx, r: Req):
    """Sherik xabaridagi tugmalar: xpn:ok:<№>[:media] — xabar (va media) o'chadi; xpn:s:<№>[:media] — o'chadi va 🚀."""
    a = r.args
    for mid in ([r.message.message_id] if getattr(r, "message", None) is not None else []) + \
            ([int(a[2])] if len(a) >= 3 and a[2].isdigit() else []):
        try:
            await ctx.bot.delete_message(r.chat_id, mid)
        except Exception:
            pass
    if len(a) >= 2 and a[0] == "s" and a[1].isdigit():
        r.args = [a[1]]
        return await partner_start(ctx, r)
    return None


@on_input("xtitle", "full")
async def new_title(ctx, r: Req):
    """Eski: nom so'ralardi (oldingi xabardan kelgan javob) — endi nomni bot o'zi beradi."""
    p = PENDING.pop(r.uid, None)
    if p is None:
        ui.WAIT.pop(r.uid, None)
        return r.L("⚠️ Avval media yoki matn yuboring — «➕ Yangi Push»", "⚠️ Сначала пришлите медиа или текст — «➕ Новый Пуш»")
    return await _create(ctx, r, p, (r.text or "").strip())


async def _create(ctx, r: Req, p: dict, raw: str):
    """➕ Push: nomni bot beradi (egasi, 2026-12-21: «har doim Push'ga bot o'zi nom bersin»); 🎲 matnda {a|b} yoki
    «---» bo'lsa — har variant CRM'da alohida shablon, har lidga tasodifiy biri."""
    ui.WAIT.pop(r.uid, None)
    start_push(ctx, r.uid, r.chat_id, r.lang, p, raw)
    r.args = []
    out = await home(ctx, r)
    return ui.join(out[0], "", card([r.L("⏳ CRM'ga qo'shilmoqda — tayyor bo'lsa qisqa xabar keladi (o'zi o'chadi).",
                                          "⏳ Добавляю в CRM — когда будет готово, придёт короткое сообщение (само удалится).")])), out[1]


def _slot_now(ctx) -> str:
    """🚀 bir bosishli Push qaysi qoida bilan ketsin — soatga qarab (🌅 ertalab — bugun gaplashmaganlarga)."""
    hour = datetime.fromtimestamp(time.time(), ctx.tz).hour
    return "morning" if 5 <= hour < 12 else "day" if hour < 18 else "evening"


def start_push(ctx, uid: int, chat: int, lang: str, p: dict, raw: str = "", done: asyncio.Event | None = None,
               quiet: bool = False) -> int:
    """➕ Push yaratish (botda ham, 📱 AI'dan ham bir xil): ro'yxatga yoziladi, CRM'ga fonda qo'shiladi -> Push raqami.
    Tayyor bo'lgach — qisqa xabar (o'zi o'chadi)."""
    cp = ctx.crm_pusher
    texts = V.build(p["text"]) if p["text"] else [""]
    texts = texts or [""]
    nid = (ctx.db.scalar("SELECT COALESCE(MAX(id), 0) FROM crm_pushes") or 0) + 1
    auto = f"Push №{nid} · {datetime.fromtimestamp(time.time(), ctx.tz):%d.%m}"
    name = auto if raw in ("", "-", "—") else raw[:80]
    pid = cp.create(name, p["kind"], bool(texts[0]))
    L = (lambda uz, ru: ru if lang == "ru" else uz)
    acc = cp.account()
    who = _acc_name(ctx, _LangR(lang), acc)

    async def job():
        try:
            s = ctx.crm.session(acc, pin_asker(ctx, chat, uid, lang, who))
            folder = await s.ensure_folder(PUSH_FOLDER)
            many = len(texts) > 1
            tid, kind = await _put(s, folder, f"{name} · 1/{len(texts)}" if many else name, dict(p, text=texts[0]))
        except CrmError as exc:
            await ui.toast(ctx.bot, chat, L(f"⚠️ №{pid} CRM'ga qo'shilmadi: {exc}", f"⚠️ №{pid} не добавлен в CRM: {exc}"),
                           KEEP_NOTE, html=False)
            return
        except Exception as exc:
            log.exception("CRM Push shabloni")
            await ui.toast(ctx.bot, chat, L(f"⚠️ №{pid} CRM'ga qo'shilmadi ({type(exc).__name__})",
                                            f"⚠️ №{pid} не добавлен в CRM ({type(exc).__name__})"), KEEP_NOTE)
            return
        if kind != p["kind"]:
            ctx.db.run("UPDATE crm_pushes SET kind=? WHERE id=?", (kind, pid))
        cp.set_tpl(pid, acc, tid)
        TNAME[tid] = name
        made, why = 1, ""
        for i, txt in enumerate(texts[1:], 1):              # 🎲 qolgan variantlar — o'sha papka, o'sha fayl
            try:
                vt, _k = await _put(s, folder, f"{name} · {i + 1}/{len(texts)}", dict(p, kind=kind, text=txt))
            except Exception as exc:
                why = why or _crm_err(_LangR(lang), exc)
                if not isinstance(exc, (CrmError, asyncio.TimeoutError)):
                    log.exception("🎲 Push varianti")
                continue
            cp.set_var(pid, acc, made, vt)
            made += 1
        cp.set_vars(pid, made)
        cp.set_current(pid)
        if done is not None:                               # 🚀 Push boshlansin (sheriklarga ko'chirish — keyin)
            done.set()
        # bitta qisqa xabar — o'zi o'chadi (egasi, 2026-12-21: «chat toza tursin»); Push 📣 da ko'rinib turadi
        msg = [L(f"✅ №{pid} «{h(name)}» CRM'ga qo'shildi", f"✅ №{pid} «{h(name)}» добавлен в CRM")
               + (L(" — ⛓ zanjirning oxiriga.", " — в конец ⛓ цепочки.") if cp.chain_on() else
                  L(" — endi hozirgi Push.", " — теперь текущий Пуш."))]
        keep = KEEP_SHORT
        if many:
            keep = KEEP_NOTE
            msg.append(L(f"🎲 <b>{made}</b> xil matn — har lidga tasodifiy biri ketadi. Masalan:",
                         f"🎲 <b>{made}</b> вариантов — каждому лиду случайный. Например:"))
            msg += [f"{k}) <i>{h(t[:140])}{'…' if len(t) > 140 else ''}</i>" for k, t in enumerate(texts[:3], 1)]
            dup = V.total(p["text"]) - len(texts)          # bir xillari (egasi: «10 xil qo'shdim — 8 ta topdi»)
            if 0 < dup and len(texts) < V.MAX:
                msg.append(L(f"♻️ {dup} tasi boshqasi bilan aynan bir xil — takrori olinmadi.",
                             f"♻️ {dup} в точности совпали с другими — повторы не добавлены."))
            if made < len(texts):
                msg.append("⚠️ " + L(f"{len(texts) - made} tasi qo'shilmadi: ", f"{len(texts) - made} не добавлены: ")
                           + why.removeprefix("⚠️ "))
        elif texts[0]:                                     # bitta matn — ko'rinib tursin (egasi, 2026-12-21: 10 ta
            if "\n" in texts[0]:                          # matn bitta bo'lib ketgan, 3 ta lidga shunday jo'natilgan)
                keep = KEEP_NOTE
            msg.append(L("✏️ Bitta matn — hamma lidga bir xil ketadi.", "✏️ Один текст — всем лидам одинаковый."))
        others = [a for a in cp.accounts() if a != acc and ctx.crm.client_of(a) is not None]
        bad = []
        for other in others:                               # 📚 umumiy ro'yxat — sheriklarning CRM'iga ham
            st = await sync_pushes(ctx, other, lang)
            if len(cp.variants(pid, other)) < made:
                bad.append(st["why"] or L("hali ko'chirilmoqda", "ещё копируется"))
        if others:
            msg.append(L("🔁 Ikkinchi CRM'ga ham ✅", "🔁 Во вторую CRM тоже ✅") if not bad else
                       "⚠️ " + L("🔁 Ikkinchi CRM'ga ko'chmadi: ", "🔁 Во вторую CRM не скопирован: ")
                       + bad[0].removeprefix("⚠️ ") + L(" — bot keyinroq o'zi qayta uradi.", " — бот повторит позже сам."))
            keep = max(keep, KEEP_NOTE if bad else keep)
        cp.set_current_all(pid)                            # sherikda ham hozirgi Push (egasi, 2026-12-22)
        try:                                               # sheriklar bilsin (egasi, 2026-12-22: «u bilmay qolyapti»)
            await notify_partners(ctx, uid, pid, p, name)
        except Exception:
            log.exception("Sherikka Push xabari")
        if quiet and not any(m.startswith(("⚠️", "♻️")) or "\n⚠️" in m for m in msg):
            return                                         # 🚀: «ish boshlandi» allaqachon aytilgan — chat toza
        await ui.toast(ctx.bot, chat, "\n".join(msg), keep)

    async def run():
        try:
            await job()
        finally:
            if done is not None:
                done.set()
    ui.bg(run())
    return pid


# ───────────────────────── 📚 Push'lar
@screen("xl", "full")
async def library(ctx, r: Req):
    cp = ctx.crm_pusher
    a = r.args
    acc = cp.account()
    await push_names(ctx, force=not (a and a[0].isdigit()))
    if a and a[0].isdigit():
        p = ui.must(cp.get(int(a[0])))
        if len(a) >= 2 and a[1] == "c":
            cp.set_current(p["id"])
            ui.view(r, f"xl:{p['id']}")
        elif len(a) >= 2 and a[1] == "a":
            cp.archive(p["id"])
            ui.view(r, "xl")
            r.args = []
            return await library(ctx, r)
        cur = cp.current()
        has = cp.tpl(p["id"], acc)
        lines = [f"<b>{_push_label(ctx, r, p)}</b>",
                 r.L(f"Qo'shilgan: {datetime.fromtimestamp(p['created_ts'], ctx.tz):%d.%m.%Y %H:%M}",
                     f"Добавлен: {datetime.fromtimestamp(p['created_ts'], ctx.tz):%d.%m.%Y %H:%M}"),
                 r.L(f"Olgan: <b>{cp.got_count(p['id'])}</b> ta lid", f"Получили: <b>{cp.got_count(p['id'])}</b>"),
                 *([r.L(f"🎲 {cp.nvars(p)} xil matn — har lidga tasodifiy biri",
                        f"🎲 {cp.nvars(p)} вариантов — каждому лиду случайный")] if cp.nvars(p) > 1 else []),
                 r.L("✅ CRM'da bor («PUSH» papkasi)", "✅ Есть в CRM (папка «PUSH»)") if has else
                 r.L("⚠️ Bu akkauntda shablon yo'q — yuborib bo'lmaydi", "⚠️ В этом аккаунте нет шаблона — не отправить")]
        rows = []
        if cp.chain_on():
            ids = [x["id"] for x in cp.chain(acc)]
            lines.append(r.L(f"⛓ Zanjirda {ids.index(p['id']) + 1}-o'rinda (raqam tartibida)",
                             f"⛓ В цепочке {ids.index(p['id']) + 1}-й (по порядку номеров)") if p["id"] in ids else
                         r.L("⛓ Zanjirda yo'q — shabloni yo'q", "⛓ Не в цепочке — нет шаблона"))
        elif cur is None or cur["id"] != p["id"]:
            rows.append([(r.L("✅ Hozirgi qilish", "✅ Сделать текущим"), f"xl:{p['id']}:c")])
        else:
            lines.append(r.L("📣 Hozirgi Push — 🌅/☀️/🌙 shuni yuboradi", "📣 Текущий Пуш — 🌅/☀️/🌙 отправят его"))
        rows.append([(r.L("🗄 Ro'yxatdan olib tashlash", "🗄 Убрать из списка"), f"xl:{p['id']}:a")])
        rows.append(nav(r, "xl"))
        return ui.join(title("📚", r.L("PUSH", "ПУШ")), "", card(lines)), kb(*rows)
    cur = cp.current()
    items = cp.pushes()[:20]
    chain = [x["id"] for x in cp.chain(acc)] if cp.chain_on() else None
    lines = [r.L("Har Push — raqam: bitta raqam bitta lidga ikki marta ketmaydi. 👥 — nechta lid olgan. Ro'yxatdan "
                 "olib tashlansa ham CRM'dagi shablon o'chmaydi.", "Каждый Пуш — номер: один номер одному лиду дважды "
                 "не уйдёт. 👥 — сколько лидов получили. Убранный из списка шаблон в CRM не удаляется.")]
    lines.append(r.L(f"⛓ Zanjir: {_chain_text(ctx, r)} — har lid navbatdagisini oladi. Ro'yxatdan olib tashlangani "
                     "zanjirdan chiqadi.", f"⛓ Цепочка: {_chain_text(ctx, r)} — каждый лид получает следующий. Убранный "
                     "из списка выходит из цепочки.") if chain is not None else
                 r.L("Bosing — shu Push hozirgi bo'ladi.", "Нажмите — этот Пуш станет текущим."))
    if not items:
        lines.append(r.L("Hali Push yo'q — «➕ Yangi Push».", "Пушей пока нет — «➕ Новый Пуш»."))
    def mark(p) -> str:
        if chain is not None:
            return f"⛓{chain.index(p['id']) + 1} " if p["id"] in chain else "⚠️ "
        return "✅ " if cur is not None and cur["id"] == p["id"] else ""
    rows = [[(mark(p) + f"№{p['id']} · {_kind(r, p['kind'])}" + (f" · {push_name(ctx, p)[:20]}" if push_name(ctx, p) else "")
              + f" · 👥 {cp.got_count(p['id'])}",
              f"xl:{p['id']}")] for p in items]
    rows.append([(r.L("➕ Yangi Push", "➕ Новый Пуш"), "xn")])
    rows.append(nav(r, "u"))
    return ui.join(title("📚", r.L("PUSH'LAR", "ПУШИ")), "", card(lines)), kb(*rows)


# ───────────────────────── 🧾 natija
RESCAN_WAIT = 120                                 # 🔄 hamma ro'yxat (statuslar bo'yicha ham) — sekinroq


async def _shift_hint(ctx, r: Req):
    """CRM'da pauza (tanaffus) yoki smena boshlanmagan bo'lsa — bu xato emas: tushunarli matn va CRM'dagi tugma bilan bir
    xil «▶️ Davom etish» / «▶️ Smenani boshlash» (egasi, 2026-12-22: «ekranda pauza turgan bo'lsa — men tanaffusdaman;
    uni yo'qotish uchun «Davom etish» bosilsa bo'ldi»). -> (qatorlar, tugma) yoki None (pauza emas)."""
    tok = NO_PIN.set(True)
    try:
        state = await asyncio.wait_for(ctx.crm.session(ctx.crm_pusher.account()).shift(), PREVIEW_WAIT)
    except Exception:
        return None
    finally:
        NO_PIN.reset(tok)
    if state == "paused":
        return ([r.L("⏸ Siz CRM'da <b>pauzadasiz</b> (tanaffus) — bu xato emas.",
                     "⏸ Вы в CRM <b>на паузе</b> (перерыв) — это не ошибка."),
                 r.L("«▶️ Davom etish» — CRM'dagi «Продолжить» bilan bir xil: tanaffus tugaydi, Push ishlaydi.",
                     "«▶️ Продолжить» — то же, что «Продолжить» в CRM: перерыв закончится, Пуш заработает.")],
                (r.L("▶️ Davom etish", "▶️ Продолжить"), "xsh:resume"))
    if state == "off":
        return ([r.L("⏹ CRM'da <b>smena boshlanmagan</b> — bu xato emas.", "⏹ В CRM <b>смена не начата</b> — это не ошибка."),
                 r.L("«▶️ Smenani boshlash» — CRM'dagi «Начать смену» bilan bir xil.",
                     "«▶️ Начать смену» — то же, что «Начать смену» в CRM.")],
                (r.L("▶️ Smenani boshlash", "▶️ Начать смену"), "xsh:start"))
    return None


@screen("xsh", "full")
async def shift_btn(ctx, r: Req):
    """▶️ Davom etish / ▶️ Smenani boshlash — CRM'dagi tugma bilan bir xil (faqat egasi bossa)."""
    act = r.args[0] if r.args else ""
    if act in ("resume", "start"):
        tok = NO_PIN.set(True)
        try:
            now = await asyncio.wait_for(ctx.crm.session(ctx.crm_pusher.account()).shift_act(act), PREVIEW_WAIT)
            msg = r.L("▶️ Smena davom etyapti — CRM'da ham", "▶️ Смена продолжается — в CRM тоже") if now == "on" else \
                r.L("⚠️ CRM smenani o'zgartirmadi — CRM'ning o'zida bosing", "⚠️ CRM не изменил смену — нажмите в самой CRM")
        except (CrmError, asyncio.TimeoutError) as exc:
            msg = "⚠️ " + (h(exc) if isinstance(exc, CrmError) else r.L("CRM javob bermadi", "CRM не ответил"))
        finally:
            NO_PIN.reset(tok)
        await ui.toast(ctx.bot, r.chat_id, msg)
    ui.view(r, "u")
    r.args = []
    return await home(ctx, r)


@screen("xv", "full")
async def rescan(ctx, r: Req):
    """🔄 Lidlarni qayta ko'rish: bot CRM'dagi lidlarni qaytadan sanaydi va nimalar bo'layotganini ko'rsatadi (faqat
    sonlar — ism, kod va yozishma ko'rsatilmaydi)."""
    cp = ctx.crm_pusher
    head = title("🔄", r.L("LIDLAR — CRM'DA NIMA BOR", "ЛИДЫ — ЧТО В CRM"))
    need = _ready(ctx, r)
    if need:
        return ui.join(head, "", card([need])), kb(nav(r, "u"))
    acc = cp.account()
    tok = NO_PIN.set(True)                                 # ekran PIN kutib qolmasin
    try:
        v = await _loading(ctx, r, asyncio.wait_for(cp.rescan(acc), RESCAN_WAIT), ui.join(
            head, "", card([r.L("⏳ CRM'dagi hamma lid sanalmoqda…", "⏳ Считаю всех лидов в CRM…")])))
    except (CrmError, asyncio.TimeoutError) as exc:
        hint = await _shift_hint(ctx, r)                   # CRM'da pauza — xato emas
        if hint is not None:
            return ui.join(head, "", card(hint[0])), kb([hint[1], (r.L("🔄 Qayta urinish", "🔄 Ещё раз"), "xv")],
                                                        nav(r, "u"))
        why = str(exc) if isinstance(exc, CrmError) else r.L("CRM javob bermadi", "CRM не ответил")
        return ui.join(head, "", card([f"⚠️ {h(why)}", r.L(*CRM_FIX)])), \
            kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), "xv")], nav(r, "u"))
    finally:
        NO_PIN.reset(tok)
    lines = [f"📲 {_acc_line(ctx, r)}", "",
             r.L(f"📋 CRM'da: <b>{v['total']}</b> ta lid", f"📋 В CRM: <b>{v['total']}</b> лидов"),
             r.L(f"   • faol (CRM «Все»): <b>{v['active']}</b>", f"   • активные (CRM «Все»): <b>{v['active']}</b>")]
    if v["archived"]:
        lines.append(r.L(f"   • 🗄 arxivda (o'chirgan / bloklagan): <b>{v['archived']}</b> — Push ketmaydi",
                         f"   • 🗄 в архиве (удалили / заблокировали): <b>{v['archived']}</b> — Пуш не уходит"))
    tidy = getattr(ctx, "crm_tidy", None)
    moved = tidy.today(acc) if tidy is not None else 0
    if moved:                                              # 🗄 avto-arxiv (egasi, 2026-12-22)
        lines.append(r.L(f"   • 🗄 bugun bot arxivga o'tkazdi: <b>{moved}</b> (chatni o'chirgan / bloklagan)",
                         f"   • 🗄 сегодня бот перенёс в архив: <b>{moved}</b> (удалили чат / заблокировали)"))
    if v["fd_out"]:
        lines.append(r.L(f"   • 🟡 FD'da (stavka): <b>{v['fd_out']}</b>", f"   • 🟡 в FD (ставка): <b>{v['fd_out']}</b>"))
    if v["by_status"]:
        rest = v["total"] - sum(n for _s, n in v["by_status"])
        parts = [f"{h(name)} — {n}" for name, n in v["by_status"] if n]
        if rest > 0:
            parts.append(r.L(f"statussiz — {rest}", f"без статуса — {rest}"))
        lines.append(r.L("🏷 Statuslar (arxiv bilan): ", "🏷 Статусы (с архивом): ") + " · ".join(parts))
    lines.append("")

    def codes(cs: list[str]) -> str:
        cs = [h(c) for c in cs if c]
        return (" — " + ", ".join(cs[:12]) + (" …" if len(cs) > 12 else "")) if cs else ""
    lines.append(r.L(f"🆕 Bugun RD'ga o'tgan yangi lid: <b>{len(v['new_codes'])}</b>",
                     f"🆕 Сегодня переведены в RD: <b>{len(v['new_codes'])}</b>") + codes(v["new_codes"]))
    lines.append(r.L(f"🔁 O'rin bosish (hamkasbdan vaqtincha): <b>{len(v['cover_codes'])}</b> — Push oddiy liddek",
                     f"🔁 Замена (временно от коллеги): <b>{len(v['cover_codes'])}</b> — Пуш как обычным")
                 + codes(v["cover_codes"]))
    sent = [f"№{p} — {n}" for p, n in v["by_push"]] + ([f"📱 APK — {v['apk_today']}"] if v["apk_today"] else [])
    lines.append(r.L(f"📣 Bugun Push olgan: <b>{v['pushed_today']}</b>", f"📣 Получили Пуш сегодня: <b>{v['pushed_today']}</b>")
                 + (f" ({' · '.join(sent)})" if sent else ""))
    no = f" (№{v['push']})" if v["push"] else ""
    lines += ["", r.L(f"✅ Hozir ☀️ / 🌙 Push'ga tayyor{no}: <b>{v['ready']}</b>",
                      f"✅ Готовы к ☀️ / 🌙 Пушу сейчас{no}: <b>{v['ready']}</b>")]
    if v["sts"]:
        lines.append(r.L(f"🏷 Faqat tanlangan statuslar: {v['rows']} ta faol lid",
                         f"🏷 Только выбранные статусы: {v['rows']} активных"))
    sk = _skipped_text(ctx, r, v["stat"])
    if sk:
        lines.append(sk)
    if not v["ready"]:
        lines += _empty_hint(ctx, r, v["stat"], cp.repeat_minutes())
    if v["capped"]:
        lines.append(r.L(f"⚠️ Ba'zi ro'yxatlar {LIST_MAX} taga yetdi — eng eski lidlar ko'rinmasligi mumkin.",
                         f"⚠️ Некоторые списки дошли до {LIST_MAX} — самые старые могут быть не видны."))
    lines += ["", r.L("<i>☀️ / 🌙 kartasi bilan bir xil hisob: faol = tayyor + o'tkazildi. Lidlarning ismi va "
                      "yozishmalari o'qilmaydi — faqat bugun RD'ga o'tgan va o'rin bosish lidlarining kodi.</i>",
                      "<i>Тот же счёт, что в карточке ☀️ / 🌙: активные = готовы + пропущены. Имена и переписка "
                      "лидов не читаются — только коды переведённых в RD сегодня и замены.</i>")]
    return ui.join(head, "", card(lines)), kb([(r.L("🔄 Yana ko'rish", "🔄 Ещё раз"), "xv")], nav(r, "u"))


@screen("xh", "full")
async def history(ctx, r: Req):
    cp = ctx.crm_pusher
    acc = cp.account()
    rows = ctx.db.all("SELECT * FROM crm_runs WHERE acc_id=? OR (acc_id IS NULL AND ?) ORDER BY id DESC LIMIT 10",
                      (acc, 1 if acc == cp.shared() else 0))
    lines = [_run_line(ctx, r, x) for x in rows] or [r.L("Hali Push bo'lmagan.", "Пуша ещё не было.")]
    return ui.join(title("🧾", r.L("PUSH NATIJASI", "РЕЗУЛЬТАТ ПУША")), "", card(["\n\n".join(lines)])), kb(nav(r, "u"))


# ───────────────────────── 📎 Shablonlar — alohida bo'lim, bosh menyuda (egasi, 2026-12-09: «har bir bo'lim alohida
# bo'lsin … shablon qo'shish tushunarsiz va g'alati — to'g'rila, ideal va go'zal qil»). CRM'dagi oddiy shablonlar:
# chatda 📎 → «Шаблоны» orqali yuboriladi («Мои» — 📲 CRM akkaunti ko'radi). Papka → ichidagi shablonlar ko'rinadi →
# shu chatga yuboring yoki pereslat qiling → nom → qo'shildi: natija shu ekranning o'zida (alohida xabar yo'q),
# keyingisini darhol yuborsa bo'ladi. Shablonni bossangiz (egasi, 2026-12-09): 👁 Ko'rish (bot uni shu chatga yuboradi),
# ✏️ Nomini o'zgartirish, 🗑 O'chirish — CRM'ning o'z «Изменить» va «Удалить»i. 📣 Push'ning «PUSH» papkasi bu yerda
# ko'rinmaydi. Ekranlar CRM PIN'ini so'ramaydi — kerak bo'lsa ⚙️ Sozlamalar → 🔗 CRM → 🔐.
KIND_ICON = {"voice": "🎤", "audio": "🎤", "round": "⭕", "video_note": "⭕", "video": "🎬", "photo": "🖼",
             "image": "🖼", "file": "📄", "doc": "📄", "document": "📄", "text": "✏️", "chain": "⛓"}
TPL_PAGE = 20                                    # papka ekranida shuncha shablon tugmasi (qolgani — ◀ ▶ sahifalar)
ROOT = "Шаблоны"                                 # CRM'dagi asosiy (papkasiz) bo'lim
TLIST: dict[int, dict] = Brief(600)              # kim → ochiq papka {i, folder, label, items} (tugmada — tartib raqami)
CSEC: dict[int, list] = Brief(600)               # kim → 📎'dagi jamoa va umumiy bo'limlar (katalogdan) [(kalit, nom, shablonlar)]


# Shablon ID → nomi: bazaga yozilmaydi (egasi, 2026-12-09: «sen va server nomini ko'rmasin») — CRM'dan olinadi va
# bir daqiqadan keyin unutiladi.
TNAME: dict[str, str] = Brief(60)


def remember(items: list[dict]) -> list[dict]:
    for t in items:
        if t.get("id"):
            TNAME[t["id"]] = t.get("title") or ""
    return items


def sec_label(r: Req, key: str, name: str) -> str:
    """Katalog bo'limi tugmasi: 👥 FD+RD · 🌐 Umumiy · 👤 Meniki · 📁 papka."""
    if key.startswith("team-"):
        return "👥 " + name
    if key == "common":
        return "🌐 " + r.L("Umumiy", "Общие")
    if key == "own":
        return "👤 " + r.L("Meniki", "Мои")
    if key == "other":
        return "📄 " + r.L("Boshqalar", "Прочие")
    return "📁 " + name


async def all_sections(ctx, shared: bool = False) -> list[tuple[str, str, list[dict]]]:
    """CRM'dagi hamma shablon (chatdagi «📎 → Шаблоны» katalogi) bo'limlarga bo'lingan; Push va Avto-dojim'ning o'z
    papkalari yo'q. shared — faqat jamoa va umumiy («Мои» 📁 papkalarda ko'rinadi). PIN so'ramaydi."""
    tok = NO_PIN.set(True)
    try:
        s = ctx.crm.session(ctx.crm_pusher.account())
        try:
            items, folders = await asyncio.wait_for(s.catalog(), PREVIEW_WAIT)
        except NoChats:                                  # chat yo'q — katalog ochilmaydi: hech bo'lmasa o'z papkalari
            items, folders = [], []
            for key, _label in await asyncio.wait_for(_tpl_folders(ctx), PREVIEW_WAIT):
                for t in await asyncio.wait_for(s.templates(key), PREVIEW_WAIT):
                    items.append({**t, "scope": "own", "folder": key, "pin": False, "grade": "both", "url": "",
                                  "ptexts": []})
                if key:
                    folders.append(key)
    finally:
        NO_PIN.reset(tok)
    remember(items)
    if shared:
        items = [t for t in items if t["scope"] != "own"]
    return catalog_sections(items, folders, skip=(PUSH_FOLDER, "DOJIM"))


def _crm_err(r: Req, exc) -> str:
    if isinstance(exc, CrmError):
        return "⚠️ " + h(exc)
    if isinstance(exc, asyncio.TimeoutError):
        return r.L("⚠️ CRM javob bermadi", "⚠️ CRM не ответил")
    log.warning("CRM bilan aloqa: %s", type(exc).__name__, exc_info=exc)
    return r.L(f"⚠️ CRM bilan aloqa yo'q ({type(exc).__name__})", f"⚠️ Нет связи с CRM ({type(exc).__name__})")


def _tpl_head(r: Req, label: str) -> str:
    return title("📁", h(label), r.L("📎 Shablonlar", "📎 Шаблоны"))


def _tpl_nav(r: Req) -> list:
    return [(r.L("‹ Papkalar", "‹ Папки"), "xt"), (r.L("⌂ Menyu", "⌂ Меню"), "m")]


async def _tpl_folders(ctx) -> list[tuple[str, str]]:
    """CRM'dagi oddiy shablon papkalari (kalit, nomi): «Шаблоны» (asosiy) doim birinchi; jamoa papkalari va «PUSH» — yo'q."""
    out = [("", ROOT)]
    for f in await ctx.crm.session(ctx.crm_pusher.account()).folders():
        key = f.get("name") or ""
        if f.get("team") or key.upper() in (PUSH_FOLDER, "DOJIM") or any(key == k for k, _l in out):
            continue
        out.append((key, f.get("label") or key))
    return out


@screen("xt", "full")
async def tpl_home(ctx, r: Req):
    err = _ready(ctx, r)
    if err:
        return err
    a = r.args
    if a and a[0] == "n":
        ui.ask(r, "xfold", "xt")
        return ui.join(title("📁", r.L("YANGI PAPKA", "НОВАЯ ПАПКА"), r.L("📎 Shablonlar", "📎 Шаблоны")), "", card([
            r.L(f"Papka nomini yozing ({FOLDER_MAX} belgigacha) — bot uni CRM'da ochadi.",
                f"Напишите название папки (до {FOLDER_MAX} символов) — бот создаст её в CRM.")])), \
            kb([(r.L("✖️ Bekor qilish", "✖️ Отмена"), "xt")])
    if len(a) >= 2 and a[0] == "f":
        names = TFOLD.get(r.uid) or []
        i = int(a[1]) if a[1].isdigit() else -1
        if not 0 <= i < len(names):
            return r.L("⚠️ Ro'yxat eskirgan — 📎 Shablonlar'ni qaytadan oching",
                       "⚠️ Список устарел — откройте 📎 Шаблоны заново")
        return await _tpl_folder(ctx, r, i, *names[i], page=int(a[2]) if len(a) >= 3 and a[2].isdigit() else 0)
    note = ""
    if a and a[0] == "all":                              # 📤 oldin qo'shilganlarini ikkinchi CRM'ga
        ui.view(r, "xt")
        if not _targets(ctx):
            note = r.L("⚠️ Ikkinchi CRM akkaunti yo'q — u botga ulanib, 📣 yoki 📎 ni bir marta ochsin",
                       "⚠️ Второго аккаунта CRM нет — пусть он подключится к боту и откроет 📣 или 📎")
        elif _COPY["busy"]:
            note = r.L("⏳ Ko'chirish ketyapti — tugasa natija shu chatga keladi",
                       "⏳ Копирование идёт — результат придёт сюда")
        else:
            _copy_job(ctx, r)
            note = r.L("⏳ Shablonlarni ikkinchi CRM'ga ko'chiryapman — tugasa natija shu chatga keladi",
                       "⏳ Копирую шаблоны во вторую CRM — результат придёт сюда")
    if len(a) >= 2 and a[0] == "t":
        return await _tpl_card(ctx, r, int(a[1]) if a[1].isdigit() else -1, a[2] if len(a) >= 3 else "")
    if len(a) >= 2 and a[0] == "c":
        return await _tpl_cat(ctx, r, int(a[1]) if a[1].isdigit() else -1,
                              page=int(a[2]) if len(a) >= 3 and a[2].isdigit() else 0)
    head = title("📎", r.L("SHABLONLAR", "ШАБЛОНЫ"), r.L("CRM'dagi hamma shablon — chatda 📎 → «Шаблоны»",
                                                         "все шаблоны CRM — в чате 📎 → «Шаблоны»"))
    lines = [r.L("📁 — sizning papkalaringiz: ochasiz, yangi shablon qo'shasiz.",
                 "📁 — ваши папки: открываете и добавляете новые шаблоны."),
             r.L("👥 🌐 — jamoa va umumiy shablonlar (CRM'da hammaga ko'rinadi).",
                 "👥 🌐 — шаблоны команды и общие (в CRM видны всем)."),
             f"📲 {_acc_line(ctx, r)}",
             r.L("🔁 Kim qo'shsa — ikkala CRM'ga ham qo'shiladi (✏️ nomi va 🗑 o'chirish ham). 📤 — oldin qo'shilganlarini "
                 "bir marta ko'chiradi.", "🔁 Кто бы ни добавил — добавится в обе CRM (✏️ название и 🗑 удаление тоже). "
                 "📤 — один раз перенесёт добавленные раньше."),
             r.L("<i>Push shablonlari bu yerda emas — 📣 Push'da.</i>", "<i>Шаблоны Пуша не здесь — в 📣 Пуш.</i>")]
    if note:
        lines.append(note)
    tok = NO_PIN.set(True)                               # ekran PIN kutib qolmasin — kerak bo'lsa ⚙️ → 🔗 CRM → 🔐
    try:
        got = await asyncio.gather(asyncio.wait_for(_tpl_folders(ctx), PREVIEW_WAIT), all_sections(ctx, shared=True),
                                   return_exceptions=True)
    finally:
        NO_PIN.reset(tok)
    folders, shared = got
    if isinstance(folders, BaseException):
        return ui.join(head, "", card(lines), card([_crm_err(r, folders), r.L(*CRM_FIX)])), \
            kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), "xt"), ("🔗 CRM", "xk")], nav(r))
    TFOLD[r.uid] = folders
    rows = ui.grid([("📁 " + label[:28], f"xt:f:{i}") for i, (_k, label) in enumerate(folders)])
    if isinstance(shared, BaseException):                # jamoa/umumiy olinmadi — o'z papkalari baribir ishlaydi
        CSEC.pop(r.uid, None)
        lines.append(r.L("⚠️ Jamoa va umumiy shablonlar olinmadi: ", "⚠️ Шаблоны команды и общие не получены: ")
                     + _crm_err(r, shared).removeprefix("⚠️ "))
    else:
        CSEC[r.uid] = shared
        rows += ui.grid([(f"{sec_label(r, key, name)[:26]} · {len(items)}", f"xt:c:{i}")
                         for i, (key, name, items) in enumerate(shared)])
    rows.append([(r.L("➕ Yangi papka", "➕ Новая папка"), "xt:n"), (r.L("📥 Guruhdan", "📥 Из группы"), "xi")])
    rows.append([(r.L("🎬 Bot orqali tayyorlash", "🎬 Сделать через бота"), "xb")])
    if _targets(ctx):
        rows.append([(r.L("⏳ Ko'chiryapman…", "⏳ Копирую…") if _COPY["busy"] else
                      r.L("📤 Hammasini ikkinchi CRM'ga", "📤 Все во вторую CRM"), "xt:all")])
    rows.append(nav(r))
    return ui.join(head, "", card(lines)), kb(*rows)


async def _tpl_cat(ctx, r: Req, i: int, note: str = "", page: int = 0, key: str | None = None):
    """👥 🌐 jamoa yoki umumiy bo'lim (CRM katalogidan): shablonlar — tugma (bosilsa 👁; o'zgartirish huquqi bo'lsa ✏️ 🗑).
    Yangi shablon bu yerga qo'shilmaydi — 📁 o'z papkalarida. key — bo'limni CRM'dan qaytadan olish (o'zgartirilgandan
    keyin)."""
    PENDING.pop(r.uid, None)
    if key is not None:
        try:
            CSEC[r.uid] = await all_sections(ctx, shared=True)
        except Exception as exc:
            return ui.join(title("📎", r.L("SHABLONLAR", "ШАБЛОНЫ")), "", card([note]) if note else "",
                           card([_crm_err(r, exc), r.L(*CRM_FIX)])), kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), "xt")], nav(r))
        i = next((n for n, (k, _n, _i) in enumerate(CSEC[r.uid]) if k == key), -1)
        if i < 0:
            r.args = []
            return await tpl_home(ctx, r)                # bo'limda shablon qolmadi
    secs = CSEC.get(r.uid)
    if secs is None or not 0 <= i < len(secs):
        return r.L("⚠️ Ro'yxat eskirgan — 📎 Shablonlar'ni qaytadan oching",
                   "⚠️ Список устарел — откройте 📎 Шаблоны заново")
    k, name, items = secs[i]
    label = sec_label(r, k, name)
    TLIST[r.uid] = {"i": i, "folder": None, "cat": k, "label": label, "items": items}
    pages = max(1, -(-len(items) // TPL_PAGE))
    page = min(max(0, page), pages - 1)
    rows = ui.grid([(("📌 " if t.get("pin") else "") + KIND_ICON.get(t["kind"], "📄") + " "
                     + ((t["title"][:23] + "…") if len(t["title"]) > 24 else (t["title"] or "—")), f"xt:t:{n}")
                    for n, t in enumerate(items) if n // TPL_PAGE == page])
    if pages > 1:
        rows.append(([("◀", f"xt:c:{i}:{page - 1}")] if page else [])
                    + [(f"{page + 1}/{pages}", f"xt:c:{i}:{page}")]
                    + ([("▶", f"xt:c:{i}:{page + 1}")] if page < pages - 1 else []))
    rows.append(_tpl_nav(r))
    lines = [r.L(f"Bu bo'limda <b>{len(items)}</b> ta shablon. Bosing — 👁 ko'rish.",
                 f"В разделе шаблонов: <b>{len(items)}</b>. Нажмите — 👁 посмотреть."),
             r.L("<i>Bu shablonlar CRM'da jamoaga yoki hammaga umumiy — yangisi bu yerga qo'shilmaydi, 📁 o'z "
                 "papkalaringizga qo'shasiz.</i>", "<i>Эти шаблоны в CRM общие — новые сюда не добавляются, "
                 "добавляйте в свои 📁 папки.</i>")]
    ic, _sp, nm = label.partition(" ")
    return ui.join(title(ic, h(nm), r.L("📎 Shablonlar", "📎 Шаблоны")), "",
                   card([note]) if note else "", card(lines)), kb(*rows)


async def _tpl_back(ctx, r: Req, cur: dict, note: str):
    """Shablon o'zgartirilgan yoki o'chirilgandan keyin — o'sha papka yoki bo'lim, CRM'dan yangi holda."""
    if cur.get("cat"):
        return await _tpl_cat(ctx, r, cur["i"], note, key=cur["cat"])
    return await _tpl_folder(ctx, r, cur["i"], cur["folder"], cur["label"], note)


async def _reload(ctx, r: Req, cur: dict) -> list[dict]:
    if cur.get("cat"):
        CSEC[r.uid] = await all_sections(ctx, shared=True)
        return next((items for k, _n, items in CSEC[r.uid] if k == cur["cat"]), [])
    return await _tpl_items(ctx, cur["folder"])


async def _tpl_items(ctx, folder: str) -> list[dict]:
    tok = NO_PIN.set(True)                               # ekran PIN kutib qolmasin
    try:
        return remember(await asyncio.wait_for(ctx.crm.session(ctx.crm_pusher.account()).templates(folder), PREVIEW_WAIT))
    finally:
        NO_PIN.reset(tok)


async def _tpl_folder(ctx, r: Req, i: int, folder: str, label: str, note: str = "", page: int = 0,
                      new_id: str | None = None):
    """📁 papka: ichidagi shablonlar — tugma (bosilsa 👁 ✏️ 🗑); shu ekranda yangi shablon kutiladi (yuboring yoki
    pereslat qiling → nom). new_id — hozir qo'shilgani: o'sha sahifa ochiladi, «🆕» bilan."""
    PENDING.pop(r.uid, None)
    try:
        items = await _tpl_items(ctx, folder)
    except Exception as exc:
        TLIST.pop(r.uid, None)
        return ui.join(_tpl_head(r, label), "", card([note]) if note else "", card([_crm_err(r, exc), r.L(*CRM_FIX)])), \
            kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), f"xt:f:{i}"), ("🔗 CRM", "xk")], _tpl_nav(r))
    TLIST[r.uid] = {"i": i, "folder": folder, "label": label, "items": items}
    ui.ask(r, "xtpl", f"xt:f:{i}", folder=folder, label=label, i=str(i))
    pages = max(1, -(-len(items) // TPL_PAGE))
    k = next((n for n, t in enumerate(items) if t["id"] == new_id), None) if new_id else None
    page = min(max(0, k // TPL_PAGE if k is not None else page), pages - 1)
    rows = ui.grid([(("🆕 " if t["id"] == new_id else KIND_ICON.get(t["kind"], "📄") + " ")
                     + ((t["title"][:23] + "…") if len(t["title"]) > 24 else (t["title"] or "—")), f"xt:t:{n}")
                    for n, t in enumerate(items) if n // TPL_PAGE == page])
    if pages > 1:
        rows.append(([("◀", f"xt:f:{i}:{page - 1}")] if page else [])
                    + [(f"{page + 1}/{pages}", f"xt:f:{i}:{page}")]
                    + ([("▶", f"xt:f:{i}:{page + 1}")] if page < pages - 1 else []))
    rows.append(_tpl_nav(r))
    listing = [r.L(f"Bu papkada <b>{len(items)}</b> ta shablon. Bosing — 👁 ko'rish, ✏️ nomi, 🗑 o'chirish.",
                   f"В папке шаблонов: <b>{len(items)}</b>. Нажмите — 👁 посмотреть, ✏️ название, 🗑 удалить.")
               if items else r.L("Bu papka hozircha bo'sh.", "Папка пока пустая.")]
    add = [r.L("➕ <b>Yangi shablon qo'shish</b>", "➕ <b>Добавить шаблон</b>"),
           r.L("1) Shu chatga yuboring yoki pereslat qiling: 🎤 ovozli, ⭕ кружок, 🎬 video, 🖼 rasm, 📄 fayl "
               "(20 MB gacha) yoki ✏️ matn.", "1) Пришлите или перешлите сюда: 🎤 голосовое, ⭕ кружок, 🎬 видео, 🖼 фото, "
               "📄 файл (до 20 МБ) или ✏️ текст."),
           r.L("2) Nomini yozing — tayyor.", "2) Напишите название — готово.")]
    return ui.join(_tpl_head(r, label), "", card([note]) if note else "", card(listing), card(add)), kb(*rows)


def _tpl_kind(r: Req, t: dict) -> str:
    if t["kind"] == "chain":
        n = len([x for x in re.split(r"[,;\s]+", t.get("parts") or "") if x])
        return r.L("⛓ zanjir", "⛓ цепочка") + (f" ({n})" if n else "")
    return _kind(r, t["kind"]) if t["kind"] in KIND_UZ else f"{KIND_ICON.get(t['kind'], '📄')} {h(t['kind'] or '—')}"


async def _tpl_card(ctx, r: Req, j: int, act: str = "", note: str = ""):
    """Bitta shablon: 👁 ko'rish, ✏️ nomini o'zgartirish, 🗑 o'chirish (o'zimizniki bo'lsa)."""
    cur = TLIST.get(r.uid)
    if cur is None or not 0 <= j < len(cur["items"]):
        return r.L("⚠️ Ro'yxat eskirgan — papkani qaytadan oching", "⚠️ Список устарел — откройте папку заново")
    t, i = cur["items"][j], cur["i"]
    q = f"«{h(t['title'])}»"
    if act in ("r", "d", "dy") and not t["edit"]:
        return r.L("🔒 Bu shablon sizniki emas — faqat ko'rish mumkin", "🔒 Шаблон не ваш — только просмотр")
    if act == "r":
        ui.ask(r, "xtren", f"xt:t:{j}", j=str(j), tid=t["id"])
        return ui.join(title("✏️", r.L("YANGI NOM", "НОВОЕ НАЗВАНИЕ"), q), "", card([
            r.L("Shablonning yangi nomini yozing (80 belgigacha).", "Напишите новое название шаблона (до 80 символов).")])), \
            kb([(r.L("✖️ Bekor qilish", "✖️ Отмена"), f"xt:t:{j}")])
    if act == "d":
        cur["del"] = t["id"]                             # «Ha» shu shablonni o'chiradi (ro'yxat o'zgargan bo'lsa ham)
        return ui.join(title("🗑", r.L("O'CHIRISH", "УДАЛЕНИЕ"), h(_where(cur))), "", card([
            r.L(f"{q} CRM'dan o'chirilsinmi?", f"Удалить {q} из CRM?")])), \
            kb([(r.L("🗑 Ha, o'chirilsin", "🗑 Да, удалить"), f"xt:t:{j}:dy"), (r.L("✖️ Yo'q", "✖️ Нет"), f"xt:t:{j}")])
    if act == "dy":
        if cur.pop("del", None) != t["id"]:
            return r.L("⚠️ Ro'yxat eskirgan — papkani qaytadan oching", "⚠️ Список устарел — откройте папку заново")
        ui.view(r, f"xt:t:{j}")                          # «Orqaga» o'chirishni qayta bajarmasin
        tok = NO_PIN.set(True)
        try:
            async with _TLOCK:
                await asyncio.wait_for(ctx.crm.session(ctx.crm_pusher.account()).tpl_off(t["id"]), PREVIEW_WAIT)
        except Exception as exc:
            note = "⚠️ " + r.L(f"{q} o'chirilmadi: ", f"{q} не удалён: ") + _crm_err(r, exc).removeprefix("⚠️ ")
        else:
            NO_PIN.reset(tok)
            tok = None
            ui.view(r, f"xt:{'c' if cur.get('cat') else 'f'}:{i}")
            mn = _mnote(r, await mirror_off(ctx, r, t["id"]))   # 👥 sherik CRM'idan ham
            return await _tpl_back(ctx, r, cur, r.L(f"🗑 {q} o'chirildi.", f"🗑 {q} удалён.") + (("\n" + mn) if mn else ""))
        finally:
            if tok is not None:
                NO_PIN.reset(tok)
    if act == "v":
        if t["kind"] == "chain":
            return r.L("⛓ Zanjirni CRM'ning o'zida ko'ring", "⛓ Цепочку смотрите в самой CRM")
        async with ui.lock(r.chat_id):
            await ui.show(ctx.bot, r.chat_id, ui.join(title(KIND_ICON.get(t["kind"], "📄"), h(t["title"]) or "—"), "", card([
                r.L(f"⏳ {q} yuklanmoqda…", f"⏳ {q} загружается…")])))
        try:
            await _preview(ctx, r, t)
        except Exception as exc:
            note = "⚠️ " + r.L(f"{q} ko'rsatilmadi: ", f"{q} не показан: ") + _crm_err(r, exc).removeprefix("⚠️ ")
        else:                                            # panel ko'rsatilgan shablon ostiga tushadi
            ui.view(r, f"xt:t:{j}")
            text, markup = await _tpl_card(ctx, r, j, note=r.L(f"👁 {q} — yuqorida (2 daqiqadan keyin o'zi o'chadi).",
                                                                   f"👁 {q} — выше (само удалится через 2 минуты)."))
            async with ui.lock(r.chat_id):
                await ui.show(ctx.bot, r.chat_id, text, markup, fresh=True, view=None)
            return None
        ui.view(r, f"xt:t:{j}")
    lines = [f"{r.L('Turi', 'Тип')}: {_tpl_kind(r, t)}"]
    if t["desc"]:
        lines.append(f"{r.L('Izoh', 'Описание')}: {h(t['desc'][:200])}")
    txt = t["ru"] or t["uz"]
    if txt:
        lines.append((r.L("Matn", "Текст") if t["kind"] == "text" else r.L("Yozuvi", "Подпись"))
                     + f": <i>{h(txt[:300])}{'…' if len(txt) > 300 else ''}</i>")
    if not t["edit"]:
        lines.append(r.L("🔒 Bu shablon sizniki emas — faqat ko'rish mumkin.", "🔒 Шаблон не ваш — только просмотр."))
    rows = [] if t["kind"] == "chain" else [[(r.L("👁 Ko'rish", "👁 Посмотреть"), f"xt:t:{j}:v")]]
    if t["edit"]:
        rows.append([(r.L("✏️ Nomini o'zgartirish", "✏️ Переименовать"), f"xt:t:{j}:r"),
                     (r.L("🗑 O'chirish", "🗑 Удалить"), f"xt:t:{j}:d")])
    rows.append([(f"‹ {_where(cur)[:22]}", f"xt:{'c' if cur.get('cat') else 'f'}:{i}:{j // TPL_PAGE}"),
                 (r.L("⌂ Menyu", "⌂ Меню"), "m")])
    return ui.join(title(KIND_ICON.get(t["kind"], "📄"), h(t["title"]) or "—", f"{h(_where(cur))} · 📎 "
                         + r.L("Shablonlar", "Шаблоны")), "", card([note]) if note else "", card(lines)), kb(*rows)


def _where(cur: dict) -> str:
    return cur["label"] if cur.get("cat") else "📁 " + cur["label"]


async def _preview(ctx, r: Req, t: dict) -> None:
    """👁 Shablonni shu chatga yuborish — qanday chiqqanini ko'rish uchun (matn — o'zi; fayl — CRM'dan olib).
    Ko'rib bo'lingach o'zi o'chadi (egasi, 2026-12-21: «shaxsiy chat toza tursin»)."""
    sent = []
    try:
        await _preview_send(ctx, r, t, sent)
    finally:
        ui.vanish(ctx.bot, r.chat_id, sent, KEEP_LONG)


async def _preview_send(ctx, r: Req, t: dict, sent: list) -> None:
    from aiogram.types import BufferedInputFile
    chat, txt = r.chat_id, (t["ru"] or t["uz"]).strip()
    if t["kind"] == "text":
        if not txt:
            raise CrmError(r.L("matni topilmadi", "текст не найден"))
        sent.append(await ctx.bot.send_message(chat, txt[:4096], parse_mode=None))
        return
    tok = NO_PIN.set(True)
    try:
        data, ctype = await asyncio.wait_for(ctx.crm.session(ctx.crm_pusher.account()).tpl_media(t), 180)
    finally:
        NO_PIN.reset(tok)
    if not data:
        raise CrmError(r.L("CRM fayl bermadi", "CRM не отдала файл"))
    if len(data) > BIN_MAX:
        raise CrmError(r.L("fayl 50 MB dan katta — Telegram bot yubora olmaydi",
                           "файл больше 50 МБ — Telegram-бот не может отправить"))
    import mimetypes
    mt = (ctype or "").split(";")[0].strip().lower()
    ext = {"audio/ogg": ".ogg", "audio/opus": ".ogg", "image/jpeg": ".jpg"}.get(mt) or mimetypes.guess_extension(mt) or ""
    name = (re.sub(r"[^\w\-. ]", "", t["title"]).strip()[:40] or "shablon") + ext
    cap = txt[:1024] or None
    way = {"voice": ("send_voice", "voice"), "round": ("send_video_note", "video_note"),
           "video": ("send_video", "video"), "photo": ("send_photo", "photo")}.get(t["kind"])
    if way is not None:
        try:
            kw = {way[1]: BufferedInputFile(data, filename=name)}
            if t["kind"] != "round":
                kw.update(caption=cap, parse_mode=None)
            sent.append(await getattr(ctx.bot, way[0])(chat, **kw))
        except Exception as exc:                         # Telegram bu turini qabul qilmadi — fayl bo'lib
            log.info("👁 shablon: %s bo'lmadi (%s) — fayl qilib", way[0], type(exc).__name__)
        else:
            if t["kind"] == "round" and cap:             # кружок yozuvi — CRM'dagidek, undan keyin
                sent.append(await ctx.bot.send_message(chat, cap, parse_mode=None))
            return
    sent.append(await ctx.bot.send_document(chat, BufferedInputFile(data, filename=name), caption=cap, parse_mode=None))


@on_input("xtren", "full")
async def tpl_rename(ctx, r: Req, j: str = "", tid: str = ""):
    m = r.message
    name = re.sub(r"\s+", " ", (r.text or "")).strip()
    if not name or len(name) > 80 or (m is not None and _media_of(m) is not None):
        return r.L("⚠️ Yangi nomni matn bilan yozing (1–80 belgi)", "⚠️ Напишите новое название текстом (1–80 символов)")
    cur = TLIST.get(r.uid)
    n = int(j) if str(j).isdigit() else -1
    if cur is None or not 0 <= n < len(cur["items"]) or cur["items"][n]["id"] != tid:
        r.args = []
        return await tpl_home(ctx, r)                    # ro'yxat eskirgan — papkalar qaytadan
    t, q = cur["items"][n], f"«{h(name)}»"
    tok = NO_PIN.set(True)
    try:
        async with _TLOCK:
            await asyncio.wait_for(ctx.crm.session(ctx.crm_pusher.account()).tpl_rename(t, name), PREVIEW_WAIT)
        t["title"] = name                                # CRM'dan qayta olinmasa ham kartada yangi nom
        note = r.L(f"✅ Yangi nom: {q}", f"✅ Новое название: {q}")
        ok = True
    except Exception as exc:
        note = "⚠️ " + r.L("Nomi o'zgarmadi: ", "Название не изменено: ") + _crm_err(r, exc).removeprefix("⚠️ ")
        ok = False
    finally:
        NO_PIN.reset(tok)
    if ok:                                               # 👥 sherik CRM'ida ham
        mn = _mnote(r, await mirror_rename(ctx, r, tid, name))
        note += ("\n" + mn) if mn else ""
    try:                                                 # yangi versiya va nom — CRM'dan qaytadan
        cur["items"] = await _reload(ctx, r, cur)
    except Exception:
        pass
    k = next((x for x, it in enumerate(cur["items"]) if it["id"] == tid), None)
    if k is None:
        return await _tpl_back(ctx, r, cur, note)
    return await _tpl_card(ctx, r, k, note=note)


@on_input("xfold", "full")
async def tpl_new_folder(ctx, r: Req):
    name = re.sub(r"\s+", " ", (r.text or "")).strip()
    if not name or len(name) > FOLDER_MAX:
        return r.L(f"⚠️ Nom 1–{FOLDER_MAX} belgi bo'lsin", f"⚠️ Название — 1–{FOLDER_MAX} символов")
    if name.upper() in (PUSH_FOLDER, "DOJIM"):
        return r.L(f"⚠️ «{h(name)}» — botning o'z papkasi, boshqa nom yozing",
                   f"⚠️ «{h(name)}» — служебная папка бота, напишите другое")
    tok = NO_PIN.set(True)
    try:
        async with _TLOCK:
            key = await asyncio.wait_for(ctx.crm.session(ctx.crm_pusher.account()).ensure_folder(name), PREVIEW_WAIT)
    except Exception as exc:
        return _crm_err(r, exc) + r.L(" — papka ochilmadi (⚙️ Sozlamalar → 🔗 CRM → 🔐)",
                                      " — папка не создана (⚙️ Настройки → 🔗 CRM → 🔐)")
    finally:
        NO_PIN.reset(tok)
    names = TFOLD.setdefault(r.uid, [("", ROOT)])
    i = next((n for n, (k, _l) in enumerate(names) if k == key), None)
    if i is None:
        names.append((key, key))
        i = len(names) - 1
    label = names[i][1]
    return await _tpl_folder(ctx, r, i, key, label, r.L(f"✅ «{h(label)}» papkasi tayyor — endi shablon yuboring.",
                                                        f"✅ Папка «{h(label)}» готова — присылайте шаблон."))


@on_input("xtpl", "full")
async def tpl_got(ctx, r: Req, folder: str = "", label: str = "", i: str = "0"):
    found = _media_of(r.message) if r.message is not None else None
    busy = found is not None and not (found[2] and found[2] > MAX_MEDIA)
    if busy:                                             # katta video Telegram'dan bir necha soniya keladi — panelda «⏳»
        async with ui.lock(r.chat_id):
            await ui.show(ctx.bot, r.chat_id, ui.join(_tpl_head(r, label), "", card([
                r.L(f"⏳ {_kind(r, found[0])} qabul qilinmoqda…", f"⏳ Принимаю: {_kind(r, found[0])}…")])))
    p = await _take(ctx, r)
    if isinstance(p, str):                               # panel «⏳» da qolmasin — papka ekrani, sababi bilan
        return await _tpl_folder(ctx, r, int(i) if str(i).isdigit() else 0, folder, label, p) if busy else p
    PENDING[r.uid] = p
    ui.ask(r, "xtname", f"xt:f:{i}", folder=folder, label=label, i=i)
    lines = [r.L(f"✅ Qabul qilindi: {_kind(r, p['kind'])}", f"✅ Принято: {_kind(r, p['kind'])}")]
    if p["kind"] == "text":
        lines.append(f"<i>{h(p['text'][:150])}{'…' if len(p['text']) > 150 else ''}</i>")
    elif p["text"]:
        lines.append(r.L("📝 Ostidagi yozuv ham shablonga qo'shiladi.", "📝 Подпись тоже войдёт в шаблон."))
    lines += ["", r.L("Endi shablon <b>nomini</b> yozing (80 belgigacha) — CRM'da shu nom bilan ko'rinadi.",
                      "Теперь напишите <b>название</b> шаблона (до 80 символов) — так он будет называться в CRM.")]
    return ui.join(_tpl_head(r, label), "", card(lines)), kb([(r.L("✖️ Bekor qilish", "✖️ Отмена"), f"xt:f:{i}")])


@on_input("xtname", "full")
async def tpl_name(ctx, r: Req, folder: str = "", label: str = "", i: str = "0"):
    m = r.message
    name = re.sub(r"\s+", " ", (r.text or "")).strip()[:80]
    if not name or (m is not None and _media_of(m) is not None):
        return r.L("⚠️ Shablon nomini matn bilan yozing", "⚠️ Напишите название шаблона текстом")
    idx = int(i) if str(i).isdigit() else 0
    p = PENDING.pop(r.uid, None)
    if p is None:                                        # bot qayta ishga tushgan — yuborilgan media xotirada qolmagan
        return await _tpl_folder(ctx, r, idx, folder, label, r.L("⚠️ Shablon topilmadi — qaytadan yuboring",
                                                                 "⚠️ Шаблон не найден — пришлите заново"))
    q = f"«{h(name)}»"
    async with ui.lock(r.chat_id):                       # katta video bir necha soniya yuklanadi — panelda «⏳»
        await ui.show(ctx.bot, r.chat_id, ui.join(_tpl_head(r, label), "", card([
            r.L(f"⏳ {q} ({_kind(r, p['kind'])}) CRM'ga qo'shilmoqda…",
                f"⏳ {q} ({_kind(r, p['kind'])}) добавляется в CRM…")])))
    tok = NO_PIN.set(True)
    try:
        async with _TLOCK:
            s = ctx.crm.session(ctx.crm_pusher.account())
            tid, kind = await _put(s, await s.ensure_folder(folder), name, p)
        note = r.L(f"✅ {q} qo'shildi", f"✅ {q} добавлен") \
            + (r.L(" (CRM кружок'ni oddiy video qilib oldi)", " (CRM принял кружок как обычное видео)")
               if kind != p["kind"] else "") \
            + r.L(" — keyingisini yuborishingiz mumkin.", " — можно присылать следующий.")
    except Exception as exc:
        tid = None
        note = "⚠️ " + r.L(f"{q} qo'shilmadi: ", f"{q} не добавлен: ") + _crm_err(r, exc).removeprefix("⚠️ ")
    finally:
        NO_PIN.reset(tok)
    if tid:                                              # 👥 sherik CRM'iga ham (ulangan bo'lsa)
        mn = _mnote(r, await mirror_add(ctx, r, folder, name, p, tid))
        note += ("\n" + mn) if mn else ""
    return await _tpl_folder(ctx, r, idx, folder, label, note, new_id=tid)
