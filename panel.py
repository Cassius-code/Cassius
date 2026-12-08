"""Admin panel (shaxsiy chat): bosh menyu va tugma/matn yo'naltirish. Bo'limlar alohida modullarda."""
from __future__ import annotations

import asyncio
import contextvars
import logging
import re
from datetime import datetime

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from . import people as P
from . import ui
from .ui import Req, card, grid, h, kb, screen, title

log = logging.getLogger("panel")
CUR_CHAT: contextvars.ContextVar = contextvars.ContextVar("panel_chat", default=None)


def _effect_watch():
    """Bot API so'rovlari: panel chatiga oddiy xabar (toast, panel) — ta'sir emas; boshqa chatga yoki fayl — ta'sir."""
    from aiogram.client.session.middlewares.base import BaseRequestMiddleware

    from .db import mark_effect

    class EffectWatch(BaseRequestMiddleware):
        async def __call__(self, make_request, bot, method):
            name = type(method).__name__
            if name.startswith(("Send", "Forward", "Copy")):
                cid = getattr(method, "chat_id", None)
                if not (name == "SendMessage" and cid is not None and str(cid) == str(CUR_CHAT.get())):
                    mark_effect()
            return await make_request(bot, method)
    return EffectWatch()

MONTHS_UZ = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr",
             "dekabr"]
MONTHS_RU = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
             "ноября", "декабря"]


# 🤝 Artur (hamkor) — 👥 Xodimlar → Artur → ⚙️ → @username yozilsa, /start bossa: faqat ko'rish (kassa, zp foizlari
# bilan, lidlar, doska); foizlarni o'zgartirish, Push, sozlamalar — yo'q (egasi, 2026-11-12)
PARTNER_SCREENS = {"k", "kr", "kdd", "kg", "kpl", "km"}


def level_of(ctx, uid: int | None) -> str:
    lv = P.admin_level(ctx.db, ctx.cfg.owner_ids, uid)
    if lv or not uid:
        return lv
    p = P.by_tg(ctx.db, uid)
    return "view" if p is not None and p["active"] and p["kassa_kind"] == "partner" else ""


def _link(ctx, user) -> None:
    """Yozgan odam xodimlar ro'yxatida @username bilan bo'lsa — Telegram ID si bog'lanadi (Artur birinchi /start).
    @username bilan kutilayotgan admin (masalan yangi 👑 ega akkaunti) bo'lsa — darajasi shu yerda beriladi."""
    if user is None or not getattr(user, "username", None) or P.admin_level(ctx.db, ctx.cfg.owner_ids, user.id):
        return
    try:
        lv = P.take_pending_admin(ctx.db, user.id, user.username)
    except Exception:
        log.exception("Kutilayotgan admin")
        lv = None
    try:
        P.identify(ctx.db, user.id, user.username)
    except Exception:
        pass
    if lv:
        ui.bg(_admin_joined(ctx, user, lv))


async def _admin_joined(ctx, user, lv: str) -> None:
    """Kutilgan admin botga kirdi: «/» menyusi va egalarga xabar («🔐 @x botga kirdi — 👑 Ega»)."""
    await set_commands(ctx, user.id)
    names = {"owner": "👑 Ega", "full": "🛠 To'liq", "view": "👁 Faqat ko'radi", "zp": "💵 Faqat zp"}
    others = [u for u in ctx.notifier.owner_ids() if u != user.id]     # o'ziga emas — boshqa egalarga
    try:
        if others:
            await ctx.notifier._send_many(others, f"🔐 @{user.username} botga kirdi — {names.get(lv, lv)}")
    except Exception:
        log.exception("Yangi admin xabari")


def make_req(ctx, uid: int, chat_id: int, data: str = "", text: str = "", message=None) -> Req:
    from .context import LANG
    lang = ctx.lang(uid)
    LANG.set(lang)                  # shu so'rov davomida chiqadigan hamma matn (savollar ham) — shu admin tilida
    level = level_of(ctx, uid)
    # 🤝 Artur (hamkor yozuviga Telegram akkaunti bog'langan admin) — egasining xodim sifatidagi kassa va zp sini ham
    # ko'radi (egasi, 2026-11-11: «Arturga hammasi, hatto mening zp im ham ko'rinsin — men ham u yerda xodimman»)
    me = P.by_tg(ctx.db, uid) if level and level != "owner" else None
    return Req(uid=uid, chat_id=chat_id, level=level, data=data, args=data.split(":")[1:] if data else [],
               text=text, message=message, lang=lang, partner=me is not None and me["kassa_kind"] == "partner")


# ───────────────────────── bosh menyu
def today_checks(db, day: str, r: Req) -> list[str]:
    """🔗 Bugun xodimlar botga yozgan cheklar (o'chirilganlarsiz), har xodim: kassa · nechta rd · $ (prays bo'yicha).
    Faqat egaga (bosh menyuda jonli yangilanadi)."""
    from .kassa_view import money, num
    rows = db.all("SELECT w.person_id pid, p.name name, w.amount amount FROM wchecks w JOIN people p ON p.id=w.person_id "
                  "WHERE w.day=? AND w.deleted=0 ORDER BY w.ts", (day,))
    if not rows:
        return []
    price = [(x["lo"], x["hi"], float(x["usd"])) for x in db.all("SELECT lo, hi, usd FROM prices")]

    def usd_of(a: int):                                    # kassa.price_for bilan bir xil: eng tor oraliq
        hit = [(hi - lo, u) for lo, hi, u in price if lo <= a <= hi]
        return min(hit)[1] if hit else None
    per: dict = {}
    for x in rows:
        s = per.setdefault(x["pid"], {"name": x["name"], "n": 0, "raw": 0, "usd": 0.0, "noprice": 0})
        u = usd_of(int(x["amount"]))
        s["n"] += 1
        s["raw"] += int(x["amount"])
        s["usd"] += u or 0.0
        s["noprice"] += u is None
    rd = r.L("rd", "рд")
    out = ["", f"<b>{r.L('🔗 Bugungi cheklar', '🔗 Чеки за сегодня')}</b>"]
    for s in sorted(per.values(), key=lambda v: -v["raw"]):
        out.append(f"{h(s['name'])} — {num(s['raw'])} · {s['n']} {rd} · <b>{money(s['usd'])} $</b>"
                   + (" ❓" if s["noprice"] else ""))
    if len(per) > 1:
        out.append(f"{r.L('Jami', 'Итого')} — <b>{num(sum(v['raw'] for v in per.values()))}</b> · "
                   f"{sum(v['n'] for v in per.values())} {rd} · <b>{money(sum(v['usd'] for v in per.values()))} $</b>")
    return out


@screen("m", "zp")
async def main_menu(ctx, r: Req):
    if not r.can("view"):               # 💵 faqat zp ko'radigan admin — uning menyusi shu
        from .panel_zp import zp_home
        r.args = []
        return await zp_home(ctx, r)
    ui.view(r, "m")                     # qayerdan ochilsa ham (til almashtirish, /start …) — jonli yangilanadi
    db, now = ctx.db, int(ctx.clock())
    t = datetime.fromtimestamp(now, ctx.tz)
    months = MONTHS_RU if r.lang == "ru" else MONTHS_UZ
    # soatda soniya yo'q: aks holda menyu har safar tahrirlanadi — Telegram tugmalarni sekinlatadi (egasi, 2026-11-02)
    when = f"{t.day} {months[t.month - 1]} · {t:%H:%M}"
    alive = db.flag("bot_enabled")
    from .timeutil import day_start
    d0 = day_start(now, ctx.tz)
    lc = ctx.tracker.live_counts(now) if ctx.tracker else {"waiting": 0, "stavka": 0, "overdue": {}}
    waiting, stavka = lc["waiting"], lc["stavka"]
    delays = db.scalar("SELECT COUNT(*) FROM alerts WHERE created_ts>=? AND status<>'void'", (d0,))
    staff = ctx.att.staff()
    day = t.date().isoformat()
    came = sum(1 for p in staff if db.one("SELECT 1 FROM attendance WHERE day=? AND person_id=? AND arrived_ts IS NOT "
                                          "NULL", (day, p["id"])))   # bugun ishlaydiganlardan kelganlari
    from .reports import new_leads                     # 🆕 bugun jami nechta lid keldi (egasi, 2026-11-12) — hisobotdagidek
    fresh = sum(n for _, n in new_leads(db, d0, d0 + 86400))
    lines = [f"<b>{r.L('Bugun', 'Сегодня')}</b>",
             f"🆕 {r.L('Yangi lidlar', 'Новые лиды')} — <b>{fresh}</b>",
             f"⏱ {r.L('Javob kutyapti', 'Ждут ответа')} — <b>{waiting}</b>",
             f"🚨 {r.L('Bugungi zaderjkalar', 'Задержек за сегодня')} — <b>{delays}</b>",
             f"🎬 {r.L('Stavkada', 'В ставке')} — <b>{stavka}</b>",
             f"🙋 {r.L('Ishda', 'На работе')} — <b>{came} / {len(staff)}</b>"]
    if r.owner:                                        # 💰 shu hafta (dushanbadan) ishlangan jami kassa, $
        from . import kassa as K
        from .kassa_view import money
        b = K.calc(db, K.week_start(t.date()), t.date())
        cash = sum(x["usd"] for x in b["rows"].values() if x["kind"] != "partner")
        lines.append(f"💰 Cash — <b>{money(cash)} $</b> <i>({r.L('dushanbadan', 'с понедельника')})</i>")
        lines += today_checks(db, day, r)                 # 🔗 kim bugun nechta chek: kassa · rd · $ (egasi, 2026-11-04)
    # har RD hozir — aniq va qisqa: 🔴 zaderjka · 🟡 tez orada zaderjka (15+ daq) · ☕ xodim tanaffusda · 🟢 joyida;
    # «kutyapti N» — shu RD da javob kutayotgan lidlar (hammasi qo'shilsa — tepadagi «Javob kutyapti»)
    live = [f"<b>{r.L('Hozir zaderjka', 'Задержки сейчас')}</b>"]
    if not db.flag("delay_enabled"):
        live.append(r.L("⚪ nazorat o'chiq", "⚪ контроль выключен"))
    elif ctx.tracker:
        live += [ctx.tracker.rd_line(f, lc, r.lang, strong=True) for f in P.folders(db) if f["delay_on"]]
    ub = ctx.userbot
    ub_ok = ub is not None and ub.state == "online"
    accs = db.all("SELECT id FROM accounts WHERE paused=0")
    online = sum(1 for a in accs if ctx.pool and ctx.pool.state_of(a["id"]) == "online")
    group_ok = bool(db.get("proyob_group_id"))
    sysline = (f"{'🟢' if ub_ok else '🔴'} {r.L('Akkaunt', 'Аккаунт')} · "
               f"{'🟢' if (not accs or online == len(accs)) else '🟡'} {r.L('Push', 'Пуш')} {online}/{len(accs)} · "
               f"{'🟢' if group_ok else '🔴'} «Проёб»")
    pu = ctx.pusher
    if getattr(ctx, "crm_pusher", None) is not None and ctx.crm_pusher.running:
        pu = ctx.crm_pusher                                # 📣 Push — CRM orqali (eski Telegram Push menyuda yo'q)
    pushline = (f"📣 {r.L('Push ketyapti', 'Идёт Пуш')} — <b>{h(pu.progress_text or '…')}</b>"
                if pu is not None and pu.running else None)
    head = title("◆", "RD CONTROL", f"{when} · " + (r.L("🟢 ishlayapti", "🟢 работает") if alive else
                                                     r.L("⛔ to'xtatilgan", "⛔ остановлен")))
    from .kassa import pending_reports
    pend = len(pending_reports(db)) if r.can("full") else 0
    buttons = [(r.L("🚨 Nazorat", "🚨 Контроль"), "c"), (r.L("💵 Kassa", "💵 Касса") + (f" ❓{pend}" if pend else ""), "k"),
               (r.L("👥 Xodimlar", "👥 Сотрудники"), "p"), (r.L("📣 Push", "📣 Пуш"), "u"),
               (r.L("📊 Hisobotlar", "📊 Отчёты"), "r"), (r.L("⚙️ Sozlamalar", "⚙️ Настройки"), "s")]
    if not r.can("full"):
        buttons = [b for b in buttons if b[1] in ("c", "p", "r") or (r.partner and b[1] == "k")]
    rows = grid(buttons)
    from . import roster as R
    empty = len(R.empty_rds(db, t.date())) if db.flag("delay_enabled") else 0
    rows.append([(r.L("👥 Hozir ishda", "👥 Сейчас на работе"), "lv")])
    rows.append([(r.L("📅 Bugun kim qayerda", "📅 Кто где сегодня") + (f" ❗{empty}" if empty else ""), "rt")])
    lang_btn = (r.L("🌐 Русский язык", "🌐 O'zbek tili"), r.L("lang:ru", "lang:uz"))
    rows.append([lang_btn, (r.L("🔒 Qulflash", "🔒 Заблокировать"), "lk")] if r.owner else [lang_btn])
    # bitta ramka: telefonda bir nechta ramka tez-tez yangilanganda biri «yo'qolib-chiqib» turardi (egasi, 2026-10-30)
    body = lines + ([""] + live if len(live) > 1 else []) + ["", sysline] + ([pushline] if pushline else [])
    return ui.join(head, "", card(body)), kb(*rows)


# ───────────────────────── jonli panel: bosh menyu va Push o'z joyida yangilanib turadi
LIVE_VIEWS = ("m", "u", "lv", "xc")
FAST_VIEWS = {"lv": 3}                  # 👥 Hozir ishda — har 3 soniyada tekshiriladi (o'zgargan bo'lsagina tahrir)
_LIVE_LAST: dict[int, float] = {}
_LIVE_PAUSE: dict[int, float] = {}
LIVE_EVERY = 5                          # soniya (bosh menyu, Push): shunchada bir tekshiriladi, son o'zgarsa — o'sha xabar tahrirlanadi
                                        # (tez-tez tahrir — Telegram botni sekinlashtiradi, tugmalar kech javob beradi)
QUIET_AFTER_TAP = 6                     # tugma bosilgandan keyin shuncha soniya panelga jonli yangilanish tegmaydi


async def live_refresh(ctx) -> int:
    """Panelda bosh menyu (yoki Push) ochiq turgan chatlar: raqamlar o'zgargan bo'lsa — xabar JOYIDA tahrirlanadi
    (yangi xabar yo'q, bildirishnoma yo'q, panel o'chib-yonmaydi). -> nechta tahrirlandi."""
    import time as _t

    from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
    from aiogram.types import LinkPreviewOptions
    n = 0
    for chat, view in list(ui.VIEW.items()):
        base = (view or "").split(":")[0]                  # «m:ru» (til almashtirilgandan keyin) ham — bosh menyu
        if base not in LIVE_VIEWS or _t.monotonic() < _LIVE_PAUSE.get(chat, 0) or chat in ui.WAIT:
            continue
        if _t.monotonic() - ui.TOUCH.get(chat, 0) < QUIET_AFTER_TAP or ui.lock(chat).locked():
            continue                                       # foydalanuvchi hozir panel bilan ishlayapti
        if _t.monotonic() - _LIVE_LAST.get(chat, 0) < FAST_VIEWS.get(base, LIVE_EVERY) - 0.5:
            continue
        _LIVE_LAST[chat] = _t.monotonic()
        async with ui.lock(chat):
            mid = ui.panel_id(chat)
            if ui.VIEW.get(chat) != view or not mid:
                continue                                   # foydalanuvchi boshqa ekranga o'tdi
            req = make_req(ctx, chat, chat, base)
            fn, need = ui.SCREENS[base]
            if not req.can(need) or ctx.notifier.locked(chat):  # 🔒 qulflangan panel — yangilanmaydi
                ui.VIEW.pop(chat, None)
                continue
            res = await fn(ctx, req)
            if not isinstance(res, tuple) or res[0] == ui.SHOWN.get(chat):
                continue
            text, markup = res
            try:
                await ctx.bot.edit_message_text(text, chat_id=chat, message_id=mid, reply_markup=markup,
                                                parse_mode="HTML", link_preview_options=LinkPreviewOptions(is_disabled=True))
                ui.SHOWN[chat] = text
                n += 1
            except TelegramRetryAfter as exc:              # Telegram «sekinroq» dedi — shu chatda biroz kutamiz
                _LIVE_PAUSE[chat] = _t.monotonic() + exc.retry_after
            except TelegramBadRequest as exc:
                if "not modified" in str(exc).lower():
                    ui.SHOWN[chat] = text
                else:
                    ui.VIEW.pop(chat, None)                # panel o'chirilgan — kuzatmaymiz
            except Exception as exc:
                log.info("Jonli panel %s: %s", chat, type(exc).__name__)
    return n


async def live_loop(ctx) -> None:
    import asyncio
    from .alive import beat
    while True:
        beat("panel")                                      # 🫀 tiriklik
        await asyncio.sleep(1)                             # har ekran o'z vaqtida (FAST_VIEWS / LIVE_EVERY)
        try:
            await live_refresh(ctx)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Jonli panel")


@screen("lang", "view")
async def switch_lang(ctx, r: Req):
    """Til aniq tanlanadi (ikki marta bosilsa ham qaytib ketmaydi) va faqat shu adminga."""
    want = r.args[0] if r.args and r.args[0] in ("uz", "ru") else ("ru" if r.lang != "ru" else "uz")
    ctx.db.set(f"lang:{r.uid}", want)
    ctx.db.set("lang", want)                               # guruh/bildirishnomalar uchun — oxirgi tanlov
    r.lang = want
    ui.HIST.pop(r.uid, None)                               # eski tildagi ko'rinishlar «Orqaga»da chiqmasin
    await set_commands(ctx, r.uid)
    return await main_menu(ctx, r)


async def refresh_panels(ctx, note: str = "") -> None:
    """Bot qayta ishga tushdi: yangi xabar yubormaymiz — mavjud panel joyida yangilanadi (chat toza).
    Panel hali yo'q egaga — bitta panel yuboriladi."""
    ui.STORE = ctx.db
    chats = set(ctx.notifier.owner_ids())
    for row in ctx.db.all("SELECT key FROM settings WHERE key LIKE 'panel:%' AND value<>''"):
        try:
            chats.add(int(row["key"].split(":", 1)[1]))
        except ValueError:
            pass
    for chat in chats:
        level = level_of(ctx, chat)
        if not level:
            continue
        req = Req(uid=chat, chat_id=chat, level=level, lang=ctx.lang(chat))
        try:
            if ctx.notifier.locked(chat):                  # 🔒 qulflangan — panel emas, «Бот сейчас не работает.»
                from .lock import DECOY
                await ui.show(ctx.bot, chat, DECOY, None, view=None)
                continue
            text, markup = await main_menu(ctx, req)
            await ui.show(ctx.bot, chat, text, markup, view="m")
            if note and level == "owner":
                await ui.toast(ctx.bot, chat, note, 30)
        except Exception as exc:
            log.info("Panel yangilanmadi %s: %s", chat, exc)


def _admin_commands(ctx, uid: int) -> list:
    """Ega/admin chatidagi «/» menyusi: panel buyruqlari; o'zi ham RD da ishlasa — /gaz ham."""
    from aiogram.types import BotCommand
    ru = ctx.lang(uid) == "ru"
    out = [BotCommand(command="menu", description="◆ Меню" if ru else "◆ Menyu"),
           BotCommand(command="hisobot", description="📊 Отчёт за сегодня" if ru else "📊 Bugungi hisobot"),
           BotCommand(command="id", description="🆔 Мой ID" if ru else "🆔 Mening ID")]
    from .wchecks import admin_person
    if admin_person(ctx, uid, P.admin_level(ctx.db, ctx.cfg.owner_ids, uid) == "owner") is not None:
        out.append(BotCommand(command="gaz", description="📋 Отчёт за день" if ru else "📋 Kunlik achot"))
    return out


async def set_commands(ctx, uid: int | None = None) -> None:
    """«/» menyusi: xodimga (hamma shaxsiy chatda) — faqat /gaz (egasi, 2026-11-11: xodimga menyu, ID kerak emas);
    ega/adminga — o'z chatida panel buyruqlari; guruhda — faqat guruhda ishlaydiganlar (chalkashmasin).
    uid berilsa — faqat shu chatga (admin bo'lmasa — xodim menyusi), uning tilida."""
    from aiogram.types import BotCommand, BotCommandScopeAllGroupChats, BotCommandScopeAllPrivateChats, BotCommandScopeChat
    worker = [BotCommand(command="gaz", description="📋 Отчёт за день")]
    if uid:
        try:
            if P.admin_level(ctx.db, ctx.cfg.owner_ids, uid):
                await ctx.bot.set_my_commands(_admin_commands(ctx, uid), scope=BotCommandScopeChat(chat_id=uid))
            else:                                          # admin emas (olib tashlandi) — umumiy (xodim) menyusi
                await ctx.bot.delete_my_commands(scope=BotCommandScopeChat(chat_id=uid))
        except Exception:
            log.info("Buyruqlar (chat) o'rnatilmadi")
        return
    group = [BotCommand(command="statistika", description="📅 Итоги недели"),
             BotCommand(command="topweek", description="🏆 Касса — эта неделя"),
             BotCommand(command="toplast", description="🏆 Касса — прошлая неделя"),
             BotCommand(command="topall", description="🏆 Касса — всего (по сегодня)"),
             BotCommand(command="frozen", description="💤 Застывшие лиды (каждая RD отдельно)"),
             BotCommand(command="cooling", description="📉 Остывающие лиды (каждая RD отдельно)"),
             BotCommand(command="clean", description="🧹 Удалить задержки, на которые уже ответили")]
    try:
        await ctx.bot.delete_my_commands()                 # umumiy (hamma chat) menyu — eski botdan qolmasin
        await ctx.bot.set_my_commands(worker, scope=BotCommandScopeAllPrivateChats())
        await ctx.bot.set_my_commands(group, scope=BotCommandScopeAllGroupChats())
    except Exception:
        log.info("Buyruqlar o'rnatilmadi")
    for u in dict.fromkeys(list(ctx.notifier.owner_ids()) + [a["user_id"] for a in P.admins(ctx.db)]):
        try:
            await ctx.bot.set_my_commands(_admin_commands(ctx, u), scope=BotCommandScopeChat(chat_id=u))
        except Exception:
            log.info("Buyruqlar (admin %s) o'rnatilmadi", u)


# ───────────────────────── yo'naltirish
def build_router(ctx) -> Router:
    from . import (lock, panel_control, panel_crm, panel_insights, panel_kassa, panel_live,  # noqa: F401
                   panel_people, panel_push, panel_reports, panel_roster, panel_settings, panel_zp, private)
    from .db import EFFECTS
    r = Router(name="panel")
    ui.STORE = ctx.db
    try:
        ctx.bot.session.middleware(_effect_watch())
    except Exception:
        log.info("Effect middleware o'rnatilmadi")

    async def render(req: Req, res, edit_id=None, fresh=False, effects: int = 0):
        if res is None:
            return
        if isinstance(res, str):
            await ui.toast(ctx.bot, req.chat_id, res)
            return
        text, markup = res
        data, safe = ui.history_entry(req, effects)
        if safe:
            req.view = data                                 # amal bajarilgan bo'lsa — amalsiz manzil (jonli ham)
        async with ui.lock(req.chat_id):
            await ui.show(ctx.bot, req.chat_id, text, markup, edit_id=edit_id, fresh=fresh,
                          view=None if req.uid in ui.WAIT else req.view)
        if edit_id:
            ctx.notifier.forget(req.chat_id, edit_id)       # savol xabari panelga aylandi
        ui.remember(req.uid, data, text, markup, safe, ask=req.uid in ui.WAIT)

    async def run_screen(req: Req, data: str, edit_id: int) -> None:
        prefix = data.split(":")[0]
        entry = ui.SCREENS.get(prefix)
        if entry is None:
            return
        fn, need = entry
        if not req.can(need) and not (req.partner and prefix in PARTNER_SCREENS):
            await ui.toast(ctx.bot, req.chat_id, req.L("⛔ Bu amal uchun huquq yo'q", "⛔ Нет прав на это действие"))
            return
        ui.WAIT.pop(req.uid, None)
        eff = [0]
        EFFECTS.set(eff)
        CUR_CHAT.set(req.chat_id)
        try:
            res = await fn(ctx, req)
        except ui.Gone:
            await ui.toast(ctx.bot, req.chat_id, req.L("ℹ️ Bu yozuv o'chirilgan yoki birlashtirilgan",
                                                       "ℹ️ Эта запись удалена или объединена"))
            req.view, req.calls = None, 0
            res = await main_menu(ctx, req)
        except Exception:
            log.exception("Ekran xatosi: %s", data)
            res = req.L("⚠️ Xatolik, qayta urinib ko'ring", "⚠️ Ошибка, попробуйте ещё раз")
        finally:
            EFFECTS.set(None)
        await render(req, res, edit_id=edit_id, effects=eff[0])

    async def locked_input(message: Message) -> bool:
        """🔒 Panel qulflangan ega yozdi: to'g'ri kod — qulf ochiladi; boshqa har narsa — faqat «Бот сейчас не работает.»
        (xabar chatdan o'chadi — kod ham). -> qulflangan edimi."""
        uid = message.from_user.id if message.from_user else None
        if not ctx.notifier.locked(uid):
            return False
        try:
            await message.delete()
        except Exception:
            pass
        from . import lock
        if not await lock.try_unlock(ctx, uid, message.chat.id, (message.text or "").strip()):
            await lock.show_decoy(ctx, message.chat.id)
        return True

    @r.callback_query(F.message.chat.type == "private")
    async def on_cb(cb: CallbackQuery) -> None:
        uid = cb.from_user.id
        data = cb.data or ""
        try:                                               # tugma darhol «javob beradi» — ekran uni kutmaydi
            t = asyncio.ensure_future(cb.answer())
            t.add_done_callback(lambda f: f.cancelled() or f.exception())
        except Exception:
            pass
        if ctx.notifier.locked(uid):                       # 🔒 qulflangan — hech qaysi tugma ishlamaydi
            from . import lock
            await lock.show_decoy(ctx, cb.message.chat.id)
            return
        req = make_req(ctx, uid, cb.message.chat.id, data, message=cb.message)
        from .kassa import ACTOR
        ACTOR.set(uid)                                     # kassa tarixi: kim o'zgartirdi
        if not req.level:
            from . import private
            await private.on_worker_cb(ctx, cb, data)
            return
        if data.startswith("wd:"):                         # ega/admin chatidagi chek (pereslat ham): /gaz dan keyin — qaysi kunga
            from . import wchecks
            await wchecks.on_day_cb(ctx, cb, data)
            return
        if data.startswith("wg:"):                         # ega/admin /gaz i: bugun yuborilgan cheklar qaysi kunniki
            from . import wchecks
            me = wchecks.admin_person(ctx, uid, req.owner)
            if me is not None:
                await wchecks.on_gaz_day_cb(ctx, cb, data, me)
                await render(req, await main_menu(ctx, req), fresh=True)    # menyu achotlardan pastda
            return
        chat = cb.message.chat.id
        ui.touch(chat)
        before, shown = ui.VIEW.get(chat), ui.SHOW_N.get(chat, 0)
        ui.VIEW[chat] = None                               # tugma bosildi — jonli yangilanish bu panelga tegmaydi
        try:
            await _on_cb(req, uid, data, cb)
        finally:
            if ui.SHOW_N.get(chat, 0) == shown and ui.VIEW.get(chat) is None:
                ui.VIEW[chat] = before                     # ekran o'zgarmadi (faqat bildirishnoma) — qaytadi

    async def _on_cb(req: Req, uid: int, data: str, cb: CallbackQuery) -> None:
        if data == "bk" or data.startswith("bk:"):         # «‹ Orqaga» — oldingi ekran, HAMISHA yangidan
            ui.WAIT.pop(uid, None)
            prev = ui.previous(uid)
            while prev is not None and not prev["safe"]:     # qayta ochib bo'lmaydigani — o'tkazib yuboriladi
                prev = ui.previous(uid)
            data = prev["data"] if prev is not None else (data[3:] or "m")
            req = make_req(ctx, uid, cb.message.chat.id, data, message=cb.message)
        await run_screen(req, data, cb.message.message_id)

    @r.message(F.chat.type == "private", Command("start", "menu"))
    async def on_menu(message: Message) -> None:
        if await locked_input(message):
            return
        _link(ctx, message.from_user)
        req = make_req(ctx, message.from_user.id, message.chat.id)
        if not req.level:
            from . import private
            await private.on_start(ctx, message)
            return
        ui.WAIT.pop(req.uid, None)
        try:
            await message.delete()
        except Exception:
            pass
        await render(req, await main_menu(ctx, req), fresh=True)

    @r.message(F.chat.type == "private", Command("hisobot", "otchet", "report"))
    async def on_report(message: Message) -> None:
        if await locked_input(message):
            return
        req = make_req(ctx, message.from_user.id, message.chat.id, data="r:td")
        if not req.level:
            return
        if not req.can("view"):                             # 💵 faqat zp — hisobotlar yo'q, o'z menyusi
            await render(req, await main_menu(ctx, req), fresh=True)
            return
        ui.WAIT.pop(req.uid, None)
        try:
            await message.delete()
        except Exception:
            pass
        from .panel_reports import reports_menu
        await render(req, await reports_menu(ctx, req), fresh=True)

    @r.message(F.chat.type == "private", Command("ega", "owner"))
    async def on_recover(message: Message) -> None:
        """🔐 Ega akkaunti yo'qolsa: yangi akkauntdan «/ega KOD»."""
        if await locked_input(message):
            return
        from . import recovery
        u = message.from_user
        if not level_of(ctx, u.id if u else None):         # begona — «Бот сейчас не работает.» yoki kod (private)
            from . import private
            await private.on_text(ctx, message)
            return
        parts = (message.text or "").split(maxsplit=1)
        try:
            await message.delete()                          # kod chatda qolmasin
        except Exception:
            pass
        name = " ".join(x for x in (u.first_name, u.last_name) if x) or str(u.id)
        res, note = await recovery.try_code(ctx, u.id, name, parts[1] if len(parts) > 1 else "")
        replies = {"ok": "✅ Siz endi 👑 egasiz. /menu\n\nYangi tiklash kodi o'rnating: ⚙️ → 👮 Adminlar → 🔐",
                   "already": "👑 Siz allaqachon egasiz. /menu",
                   "none": "Tiklash kodi o'rnatilmagan.",
                   "limit": "⛔ Bugun urinishlar tugadi. Ertaga qayta urinib ko'ring.",
                   "bad": "⚠️ Kod noto'g'ri."}
        try:
            await message.answer(replies.get(res, "⚠️"))
        except Exception:
            pass
        if note:                                            # boshqa egalarga xabar (🔒 qulflanganiga — ochilganda)
            await ctx.notifier._send_many([oid for oid in ctx.notifier.owner_ids() if oid != u.id], note)

    @r.message(F.chat.type == "private", Command("id"))
    async def on_id(message: Message) -> None:
        if await locked_input(message):
            return
        if not level_of(ctx, message.from_user.id if message.from_user else None):
            from . import private                          # begona va xodimga ID ko'rsatilmaydi (xavfsizlik)
            await private.on_text(ctx, message)
            return
        await message.answer(f"🆔 <code>{message.from_user.id}</code>", parse_mode="HTML")

    @r.edited_message(F.chat.type == "private")
    async def on_private_edit(message: Message) -> None:
        """🔗 chek xabari tahrirlandi: xodimniki — private; ega/adminniki — faqat havolali chek bo'lsa (wchecks)."""
        uid = message.from_user.id if message.from_user else None
        req = make_req(ctx, uid, message.chat.id)
        if req.level:
            from . import wchecks
            me = wchecks.admin_person(ctx, uid, req.owner)
            if me is not None and not ctx.notifier.locked(uid):
                try:
                    await wchecks.on_edit(ctx, message, me, links_only=True)
                except Exception:
                    log.exception("Ega/admin cheki (tahrir)")
            return
        from . import private
        await private.on_edit(ctx, message)

    @r.message(F.chat.type == "private")
    async def on_message(message: Message) -> None:
        if await locked_input(message):
            return
        ui.touch(message.chat.id)
        uid = message.from_user.id if message.from_user else None
        _link(ctx, message.from_user)
        req = make_req(ctx, uid, message.chat.id, text=(message.text or message.caption or "").strip(), message=message)
        if not req.level:
            from . import private
            await private.on_text(ctx, message)
            return
        state = ui.WAIT.get(uid)
        from .kassa import ACTOR
        ACTOR.set(uid)
        if state is None and req.text:                     # ega/admin ham RD da ishlasa: 🔗 havolali chek, /gaz, /delete
            from . import wchecks                          # va pereslat qilingan xodim cheki (o'sha xodimga)
            me = wchecks.admin_person(ctx, uid, req.owner)
            try:
                if await wchecks.on_admin_message(ctx, message, me):
                    # menyu darhol pastga tushadi, havolalar tepada qoladi (egasi, 2026-11-04)
                    await render(req, await main_menu(ctx, req), fresh=True)
                    return
            except Exception:
                log.exception("Ega/admin cheki")
        if state is None and req.text and req.can("full"):  # hisobot / jarima shu yerga yozilsa — qabul qilinadi
            from . import kassa_flow
            try:
                res = await kassa_flow.private_entry(ctx, req, message)
            except Exception:
                log.exception("Shaxsiy chatdagi hisobot")
                res = None
            if res is not None:
                try:
                    await message.delete()
                except Exception:
                    pass
                await render(req, res, effects=1)
                return
        if message.forward_origin is not None and state is None:
            await render(req, forward_info(req, message), effects=1)
            return
        if state is None:
            try:
                await message.delete()
            except Exception:
                pass
            if re.fullmatch(r"[\d\s\-]{5,15}", req.text or "") and 5 <= len(re.sub(r"\D", "", req.text)) <= 6:
                await ui.toast(ctx.bot, req.chat_id, req.L(          # kirish kodi — lekin kirish boshlanmagan
                    "⚠️ Kod kutilmayotgan edi. Akkaunt ulash: ⚙️ Sozlamalar → 🔑 Asosiy akkaunt → 📲 Ulash",
                    "⚠️ Код не ожидался. Подключение: ⚙️ Настройки → 🔑 Основной аккаунт → 📲 Подключить"), 8)
            await render(req, await main_menu(ctx, req), fresh=True)
            return
        entry = ui.INPUTS.get(state["act"])
        if entry is None:
            ui.WAIT.pop(uid, None)
            return
        fn, need = entry
        if not req.can(need):                              # huquqi shu orada o'zgargan — jim yo'qolmasin (2026-11-02)
            ui.WAIT.pop(uid, None)
            await ui.toast(ctx.bot, req.chat_id, req.L(
                "⛔ Huquqingiz o'zgargan — bu yozilmadi. Kerak bo'lsa, qaytadan kiriting.",
                "⛔ Ваши права изменились — не записано. Если нужно, введите заново."), 8)
            return
        try:
            res = await fn(ctx, req, **state["data"])
        except ui.Gone:
            ui.WAIT.pop(uid, None)
            res = await main_menu(ctx, req)
        except Exception:
            log.exception("Kiritish xatosi: %s", state["act"])
            res = req.L("⚠️ Xatolik, qayta urinib ko'ring", "⚠️ Ошибка, попробуйте ещё раз")
        try:
            await message.delete()                          # chat toza: kiritilgan xabar (kod, parol ham) o'chadi
        except Exception:
            pass
        if isinstance(res, str):                           # xato — yana kutamiz
            await ui.toast(ctx.bot, req.chat_id, res, 6)
            return
        if ui.WAIT.get(uid) is state:
            ui.WAIT.pop(uid, None)
        await render(req, res, effects=0 if (req.calls >= 1 or req.view_set) else 1)

    return r


def forward_info(r: Req, message: Message):
    """Boshqa chatdan yuborilgan xabar — ID ni ko'rsatish (sozlash uchun)."""
    o = message.forward_origin
    kind = getattr(o, "type", "")
    if kind == "user":
        u = o.sender_user
        name = " ".join(x for x in (u.first_name, u.last_name) if x)
        text = f"👤 <b>{h(name)}</b>{' @' + h(u.username) if u.username else ''}\nID: <code>{u.id}</code>"
    elif kind in ("chat", "channel"):
        c = getattr(o, "sender_chat", None) or getattr(o, "chat", None)
        text = f"👥 <b>{h(c.title or '')}</b>\nID: <code>{c.id}</code>"
    else:
        text = r.L("🙈 Yuboruvchi o'z akkauntini yashirgan.", "🙈 Отправитель скрыл аккаунт.")
    return text, kb([(r.L("⌂ Menyu", "⌂ Меню"), "m")])
