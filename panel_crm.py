"""🌐 CRM Push paneli (egasi, 2026-12-08): Push — CRM orqali, xabar — CRM'dagi alohida «PUSH» papkasidagi shablon
(video, ovoz, кружок, rasm, fayl yoki matn — egasi botga yuboradi, bot CRM'ga qo'shadi). Kimga — botdagi Push
qoidalari (🌅 / ☀️ / 🌙). 📎 — oddiy shablon tanlangan papkaga («Мои»). Lidlarning xabarlari o'qilmaydi."""
from __future__ import annotations

import asyncio
import io
import json
import logging
import re
import time
from datetime import datetime

from . import people as P
from . import ui
from .crm import NO_PIN, PUSH_FOLDER, CrmError
from .ui import Req, card, h, kb, nav, on_input, screen, title

log = logging.getLogger("panel_crm")

MAX_MEDIA = 20 * 1024 * 1024                    # Telegram bot API shundan kattasini yuklab bermaydi
KIND_UZ = {"voice": "🎤 ovozli", "round": "⭕ кружок", "video": "🎬 video", "photo": "🖼 rasm", "file": "📄 fayl",
           "text": "✏️ matn"}
KIND_RU = {"voice": "🎤 голосовое", "round": "⭕ кружок", "video": "🎬 видео", "photo": "🖼 фото", "file": "📄 файл",
           "text": "✏️ текст"}
SLOT_ICON = {"morning": "🌅", "day": "☀️", "evening": "🌙"}
PENDING: dict[int, dict] = {}                    # egasi → yuborgan media/matn (nom kutilmoqda); faqat xotirada
_PIN_LOCK: dict[int, asyncio.Lock] = {}          # bir vaqtda faqat bitta PIN so'raladi (bir nechta akkaunt bo'lsa)


def _kind(r: Req, k: str) -> str:
    return (KIND_RU if r.lang == "ru" else KIND_UZ).get(k, k)


def _accounts(ctx, r: Req) -> list[tuple[int, str, bool]]:
    """(akkaunt, nomi, ulanganmi): asosiy akkaunt (-1) va Push akkauntlar."""
    from .accounts import MAIN
    ub = ctx.userbot
    out = [(MAIN, r.L("🔑 Asosiy akkaunt", "🔑 Основной аккаунт") + (f" {ub.me_label}" if getattr(ub, "me_label", "") else ""),
            ub is not None and getattr(ub, "state", "") == "online")]
    for a in ctx.db.all("SELECT * FROM accounts WHERE paused=0 ORDER BY id"):
        acc = ctx.pool.sender(a["id"]) if ctx.pool is not None else None
        out.append((a["id"], f"📲 {a['name']} {a['label']}".strip(), acc is not None and getattr(acc, "state", "") == "online"))
    return out


def _acc_name(ctx, r: Req, acc_id: int) -> str:
    return next((n for a, n, _o in _accounts(ctx, r) if a == acc_id), f"#{acc_id}")


def _push_label(r: Req, p) -> str:
    return f"№{p['id']} · {_kind(r, p['kind'])}" + (f" · «{h(p['title'])}»" if p["title"] else "")


def pin_asker(ctx, chat: int, uid: int, lang: str, who: str):
    """CRM PIN so'rasa — egasi shu chatga yozadi (xabar darhol o'chadi, PIN saqlanmaydi), 3 daqiqa kutiladi."""
    from .panel_settings import PIN_WAIT
    L = (lambda uz, ru: ru if lang == "ru" else uz)

    async def ask_pin(note: str) -> str | None:
        async with _PIN_LOCK.setdefault(uid, asyncio.Lock()):
            fut = asyncio.get_running_loop().create_future()
            PIN_WAIT[uid] = fut
            ui.WAIT[uid] = {"act": "xpin", "data": {}, "back": "xc"}
            await ctx.bot.send_message(chat, (f"⚠️ {note}\n" if note else "") + L(
                f"🔢 CRM ({who}) yangi qurilma uchun PIN so'radi. 6 xonali CRM PIN'ini shu chatga yozing — xabaringiz "
                "darhol o'chadi, PIN saqlanmaydi. 3 daqiqa kutaman.",
                f"🔢 CRM ({who}) просит PIN для нового устройства. Напишите сюда 6-значный PIN CRM — сообщение сразу "
                "удалится, PIN не сохраняется. Жду 3 минуты."))
            try:
                return await asyncio.wait_for(fut, 180)
            except asyncio.TimeoutError:
                return None
            finally:
                PIN_WAIT.pop(uid, None)
                if (ui.WAIT.get(uid) or {}).get("act") == "xpin":
                    ui.WAIT.pop(uid, None)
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
    return ui.join(title("🌐", "CRM PUSH"), "", card([
        r.L("⏳ PIN yuborildi — tekshirilmoqda. Xabaringiz o'chirildi, PIN saqlanmaydi.",
            "⏳ PIN отправлен — проверяю. Ваше сообщение удалено, PIN не сохраняется.")])), kb(nav(r, "xc"))


# ───────────────────────── bosh sahifa
@screen("xc", "full")
async def home(ctx, r: Req):
    cp, db = ctx.crm_pusher, ctx.db
    ui.view(r, "xc")
    bot = db.get("crm_bot")
    cur = cp.current()
    on = set(cp.accounts())
    lines = [r.L("Push CRM orqali: xabar — CRM'dagi alohida «PUSH» papkasidagi shablon, kimga — Push qoidalari "
                 "(🌅/☀️/🌙). Lidlarning xabarlari o'qilmaydi.",
                 "Пуш через CRM: сообщение — шаблон из отдельной папки «PUSH» в CRM, кому — по правилам Пуша "
                 "(🌅/☀️/🌙). Переписка лидов не читается."), "",
             f"🤖 {r.L('CRM boti', 'Бот CRM')}: " + (f"<b>@{h(bot)}</b>" if bot else r.L("⚠️ ko'rsatilmagan", "⚠️ не указан")),
             f"📚 {r.L('Hozirgi Push', 'Текущий Пуш')}: " + (
                 f"<b>{_push_label(r, cur)}</b> — {r.L('oldi', 'получили')}: {cp.got_count(cur['id'])}"
                 if cur is not None else r.L("⚠️ yo'q — «➕ Yangi Push»", "⚠️ нет — «➕ Новый Пуш»"))]
    for acc, name, online in _accounts(ctx, r):
        if acc not in on:
            continue
        n = cp.limit(acc)
        has = cur is not None and cp.tpl(cur["id"], acc)
        lines.append(f"{'🟢' if online else '🔴'} {h(name)} · " + (r.L(f"{n} ta", f"{n} шт") if n else r.L("hammasi", "все"))
                     + ("" if cur is None or has else r.L(" · ⚠️ shablon yo'q", " · ⚠️ нет шаблона")))
    if not on:
        lines.append(r.L("⚠️ Hech bir akkaunt yoqilmagan — «📲 Akkauntlar».",
                         "⚠️ Ни один аккаунт не включён — «📲 Аккаунты»."))
    if cp.running:
        lines += ["", f"⏳ {r.L('Push ketyapti', 'Идёт Пуш')} — <b>{h(cp.progress_text or '…')}</b>"]
    else:
        last = db.one("SELECT * FROM crm_runs ORDER BY id DESC LIMIT 1")
        if last is not None:
            lines += ["", _run_line(ctx, r, last)]
    rows = []
    if cp.running:
        rows.append([(r.L("⏹ To'xtatish", "⏹ Остановить"), "xx")])
    else:
        rows.append([(r.L("🌅 Ertalabki", "🌅 Утренний"), "xs:morning"), (r.L("☀️ Kunduzgi", "☀️ Дневной"), "xs:day"),
                     (r.L("🌙 Kechki", "🌙 Вечерний"), "xs:evening")])
    rows += ui.grid([(r.L("➕ Yangi Push", "➕ Новый Пуш"), "xn"), (r.L("📚 Push'lar", "📚 Пуши"), "xl"),
                     (r.L("📲 Akkauntlar", "📲 Аккаунты"), "xa"), (r.L("🤖 CRM boti", "🤖 Бот CRM"), "xb"),
                     (r.L("🧾 Natija", "🧾 Результат"), "xh"), (r.L("📎 Shablon qo'shish", "📎 Добавить шаблон"), "xt")])
    rows.append(nav(r, "u"))
    return ui.join(title("🌐", "CRM PUSH"), "", card(lines)), kb(*rows)


def _run_line(ctx, r: Req, row) -> str:
    when = datetime.fromtimestamp(row["started_ts"], ctx.tz).strftime("%d.%m %H:%M")
    st = {"done": "✅", "stopped": "⏹", "running": "⏳", "interrupted": "⚠️"}.get(row["status"], "")
    out = (f"{st} {when} · {SLOT_ICON.get(row['slot'], '')} №{row['push_id']} · "
           f"{r.L('yuborildi', 'отправлено')} {row['sent']}/{row['total']}" + (f" · ✖️ {row['failed']}" if row["failed"] else ""))
    try:
        note = json.loads(row["note"] or "{}")
    except ValueError:
        note = {}
    for acc, v in note.items():
        if v.get("why"):
            out += f"\n   {h(_acc_name(ctx, r, int(acc)))}: ⚠️ {h(v['why'])}"
    return out


# ───────────────────────── 🤖 CRM boti
@screen("xb", "full")
async def bot_ask(ctx, r: Req):
    ui.ask(r, "xbot", "xc")
    cur = ctx.db.get("crm_bot")
    return ui.join(title("🤖", r.L("CRM BOTI", "БОТ CRM")), "", card([
        r.L("CRM ochiladigan botning username'ini yozing, masalan <code>@crm2048bot</code>.",
            "Напишите username бота, в котором открывается CRM, например <code>@crm2048bot</code>.")]
        + ([r.L(f"Hozir: @{h(cur)}", f"Сейчас: @{h(cur)}")] if cur else []))), ui.cancel_kb(r, "xc")


@on_input("xbot", "full")
async def bot_set(ctx, r: Req):
    u = P.norm_username((r.text or "").strip())
    if not u or not P.valid_username(u):
        return r.L("⚠️ Username noto'g'ri — masalan @crm2048bot", "⚠️ Неверный username — например @crm2048bot")
    ctx.db.set("crm_bot", u)
    ui.WAIT.pop(r.uid, None)
    if ctx.crm is not None:
        await ctx.crm.close()
    return await home(ctx, r)


# ───────────────────────── 📲 akkauntlar
@screen("xa", "full")
async def accounts(ctx, r: Req):
    cp, db = ctx.crm_pusher, ctx.db
    a = r.args
    if len(a) >= 2 and a[1] == "t":
        acc = int(a[0])
        db.set(f"crm_on:{acc}", "0" if db.get(f"crm_on:{acc}") == "1" else "1")
        ui.view(r, "xa")
    elif len(a) >= 2 and a[1] == "n":
        acc = int(a[0])
        ui.ask(r, "xlim", "xa", acc=acc)
        return ui.join(title("📲", r.L("NECHTA LIDGA", "СКОЛЬКИМ ЛИДАМ")), "", card([
            r.L(f"{h(_acc_name(ctx, r, acc))}: bitta Push'da nechta lidga yuborilsin? Son yozing (0 — ⚙️ Push "
                "sozlamasidagi umumiy son yoki hammasi).",
                f"{h(_acc_name(ctx, r, acc))}: скольким лидам за один Пуш? Напишите число (0 — общее число из ⚙️ "
                "настроек Пуша или все).")])), ui.cancel_kb(r, "xa")
    elif len(a) >= 2 and a[1] == "k":
        acc = int(a[0])
        _check_job(ctx, r, acc)
        ui.view(r, "xa")
        await ui.toast(ctx.bot, r.chat_id, r.L("⏳ CRM'ga kirib ko'ryapman…", "⏳ Пробую войти в CRM…"))
    on = set(cp.accounts())
    lines = [r.L("Push qaysi akkauntlar orqali ketadi (har biri o'z CRM chatlariga). Akkaunt CRM'ga ruxsat berilgan "
                 "xodim akkaunti bo'lishi kerak.",
                 "Через какие аккаунты идёт Пуш (каждый — своим чатам в CRM). Аккаунт должен иметь доступ к CRM.")]
    rows = []
    for acc, name, online in _accounts(ctx, r):
        n = cp.limit(acc)
        lines.append(f"{'🟢' if online else '🔴'} {h(name)} · {ui.onoff(r, acc in on)}"
                     + (f" · {r.L(f'{n} ta', f'{n} шт') if n else r.L('hammasi', 'все')}" if acc in on else ""))
        rows.append([(("✅ " if acc in on else "⚪ ") + name[:28], f"xa:{acc}:t")])
        if acc in on:
            rows.append([(r.L("🔢 Soni", "🔢 Число"), f"xa:{acc}:n"),
                         (r.L("🔐 Kirishni tekshirish", "🔐 Проверить вход"), f"xa:{acc}:k")])
    rows.append(nav(r, "xc"))
    return ui.join(title("📲", r.L("CRM PUSH AKKAUNTLARI", "АККАУНТЫ CRM ПУША")), "", card(lines)), kb(*rows)


@on_input("xlim", "full")
async def limit_set(ctx, r: Req, acc: int):
    t = (r.text or "").strip()
    if not t.isdigit() or int(t) > 5000:
        return r.L("⚠️ 0 dan 5000 gacha son yozing", "⚠️ Напишите число от 0 до 5000")
    ctx.db.set(f"crm_limit:{acc}", int(t))
    ui.WAIT.pop(r.uid, None)
    r.args = []
    return await accounts(ctx, r)


def _check_job(ctx, r: Req, acc: int) -> None:
    chat, lang, uid, name = r.chat_id, r.lang, r.uid, _acc_name(ctx, r, acc)
    L = (lambda uz, ru: ru if lang == "ru" else uz)

    async def job():
        try:
            s = ctx.crm.session(acc, pin_asker(ctx, chat, uid, lang, name))
            folder = await s.ensure_folder(PUSH_FOLDER)
            tpls = await s.templates(folder)
            rows = await s.chats("all")
            text = L(f"✅ {name}: CRM'ga kirildi. «{folder}» papkasida {len(tpls)} ta shablon, ro'yxatda {len(rows)} ta chat.",
                     f"✅ {name}: вход в CRM есть. В папке «{folder}» шаблонов: {len(tpls)}, чатов в списке: {len(rows)}.")
        except CrmError as exc:
            text = L(f"⚠️ {name}: CRM — {exc}", f"⚠️ {name}: CRM — {exc}")
        except Exception as exc:
            log.exception("CRM kirishni tekshirish")
            text = L(f"⚠️ {name}: CRM ({type(exc).__name__})", f"⚠️ {name}: CRM ({type(exc).__name__})")
        await ctx.bot.send_message(chat, text)
    ui.bg(job())


# ───────────────────────── ➕ yangi Push (media yoki matn → nom → har akkauntning «PUSH» papkasiga)
@screen("xn", "full")
async def new_ask(ctx, r: Req):
    if not ctx.crm_pusher.accounts():
        return r.L("⚠️ Avval «📲 Akkauntlar»da akkaunt yoqing", "⚠️ Сначала включите аккаунт в «📲 Аккаунты»")
    if not ctx.db.get("crm_bot"):
        return r.L("⚠️ Avval «🤖 CRM boti»ni yozing", "⚠️ Сначала укажите «🤖 Бот CRM»")
    ui.ask(r, "xnew", "xc")
    return ui.join(title("➕", r.L("YANGI PUSH", "НОВЫЙ ПУШ")), "", card([
        r.L("Yuboring: 🎤 ovozli, ⭕ кружок, 🎬 video, 🖼 rasm, fayl (20 MB gacha) yoki matn. Media ostidagi yozuv — izoh.",
            "Пришлите: 🎤 голосовое, ⭕ кружок, 🎬 видео, 🖼 фото, файл (до 20 МБ) или текст. Подпись к медиа — текст."),
        r.L(f"Bot uni CRM'dagi alohida «{PUSH_FOLDER}» papkasiga shablon qilib qo'shadi (oddiy shablonlarga "
            "aralashmaydi) — yoqilgan har akkauntda. Bu yangi raqamli Push bo'ladi.",
            f"Бот добавит его шаблоном в отдельную папку «{PUSH_FOLDER}» в CRM (не смешивается с обычными шаблонами) — "
            "в каждом включённом аккаунте. Это будет новый Пуш с номером.")])), ui.cancel_kb(r, "xc")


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


@on_input("xnew", "full")
async def new_got(ctx, r: Req):
    p = await _take(ctx, r)
    if isinstance(p, str):
        return p
    PENDING[r.uid] = p
    ui.ask(r, "xtitle", "xc")
    return ui.join(title("➕", r.L("YANGI PUSH", "НОВЫЙ ПУШ")), "", card([
        r.L(f"Qabul qilindi: {_kind(r, p['kind'])}.", f"Принято: {_kind(r, p['kind'])}."),
        r.L("CRM'dagi nomini yozing (80 belgigacha) yoki <code>-</code> — bot o'zi nom beradi.",
            "Напишите название для CRM (до 80 символов) или <code>-</code> — бот назовёт сам.")])), ui.cancel_kb(r, "xc")


@on_input("xtitle", "full")
async def new_title(ctx, r: Req):
    p = PENDING.pop(r.uid, None)
    if p is None:
        ui.WAIT.pop(r.uid, None)
        return r.L("⚠️ Avval media yoki matn yuboring — «➕ Yangi Push»", "⚠️ Сначала пришлите медиа или текст — «➕ Новый Пуш»")
    raw = (r.text or "").strip()
    cp = ctx.crm_pusher
    nid = (ctx.db.scalar("SELECT COALESCE(MAX(id), 0) FROM crm_pushes") or 0) + 1
    auto = f"Push №{nid} · {datetime.fromtimestamp(time.time(), ctx.tz):%d.%m}"
    name = auto if raw in ("", "-", "—") else raw[:80]
    pid = cp.create(name, p["kind"], bool(p["text"]))
    ui.WAIT.pop(r.uid, None)
    chat, lang, uid = r.chat_id, r.lang, r.uid
    L = (lambda uz, ru: ru if lang == "ru" else uz)
    accs = cp.accounts()

    async def job():
        done, bad = [], []
        for acc in accs:
            who = _acc_name(ctx, r, acc)
            try:
                s = ctx.crm.session(acc, pin_asker(ctx, chat, uid, lang, who))
                folder = await s.ensure_folder(PUSH_FOLDER)
                tid, kind = await _put(s, folder, name, p)
                if kind != p["kind"]:
                    ctx.db.run("UPDATE crm_pushes SET kind=? WHERE id=?", (kind, pid))
                cp.set_tpl(pid, acc, tid)
                done.append(who)
            except CrmError as exc:
                bad.append(f"{who}: {exc}")
            except Exception as exc:
                log.exception("CRM shablon qo'shish")
                bad.append(f"{who}: {type(exc).__name__}")
        if done:
            cp.set_current(pid)
        text = (L(f"✅ №{pid} «{name}» CRM'ga qo'shildi («{PUSH_FOLDER}» papkasi): ", f"✅ №{pid} «{name}» добавлен в CRM "
                  f"(папка «{PUSH_FOLDER}»): ") + ", ".join(done) if done else
                L(f"⚠️ №{pid} CRM'ga qo'shilmadi.", f"⚠️ №{pid} не добавлен в CRM."))
        if bad:
            text += "\n" + "\n".join("⚠️ " + b for b in bad)
        if done:
            text += "\n" + L("Bu endi hozirgi Push.", "Теперь это текущий Пуш.")
        await ctx.bot.send_message(chat, text)
    ui.bg(job())
    r.args = []
    out = await home(ctx, r)
    return ui.join(out[0], "", card([r.L("⏳ CRM'ga qo'shilmoqda — tayyor bo'lsa shu chatga xabar keladi.",
                                          "⏳ Добавляю в CRM — когда будет готово, придёт сообщение.")])), out[1]


# ───────────────────────── 📚 Push'lar
@screen("xl", "full")
async def library(ctx, r: Req):
    cp = ctx.crm_pusher
    a = r.args
    if a:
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
        lines = [f"<b>{_push_label(r, p)}</b>",
                 r.L(f"Qo'shilgan: {datetime.fromtimestamp(p['created_ts'], ctx.tz):%d.%m.%Y %H:%M}",
                     f"Добавлен: {datetime.fromtimestamp(p['created_ts'], ctx.tz):%d.%m.%Y %H:%M}"),
                 r.L(f"Olgan chatlar: {cp.got_count(p['id'])}", f"Получили чатов: {cp.got_count(p['id'])}")]
        for acc in cp.accounts():
            lines.append(f"{'✅' if cp.tpl(p['id'], acc) else '⚠️'} {h(_acc_name(ctx, r, acc))}"
                         + ("" if cp.tpl(p["id"], acc) else r.L(" — bu akkauntda shablon yo'q", " — в этом аккаунте нет шаблона")))
        rows = []
        if cur is None or cur["id"] != p["id"]:
            rows.append([(r.L("✅ Hozirgi qilish", "✅ Сделать текущим"), f"xl:{p['id']}:c")])
        else:
            lines.append(r.L("✅ Hozirgi Push", "✅ Текущий Пуш"))
        rows.append([(r.L("🗄 Ro'yxatdan olib tashlash", "🗄 Убрать из списка"), f"xl:{p['id']}:a")])
        rows.append(nav(r, "xl"))
        return ui.join(title("📚", r.L("PUSH", "ПУШ")), "", card(lines)), kb(*rows)
    cur = cp.current()
    items = cp.pushes()[:20]
    lines = [r.L("Har Push — raqam: bitta raqam bitta chatga ikki marta ketmaydi. Ro'yxatdan olib tashlansa ham CRM'dagi "
                 "shablon o'chmaydi.",
                 "Каждый Пуш — номер: один номер одному чату дважды не уйдёт. Убранный из списка шаблон в CRM не удаляется.")]
    if not items:
        lines.append(r.L("Hali Push yo'q — «➕ Yangi Push».", "Пушей пока нет — «➕ Новый Пуш»."))
    rows = [[(("✅ " if cur is not None and cur["id"] == p["id"] else "") + f"№{p['id']} · {_kind(r, p['kind'])} · "
              f"{p['title'][:24]}", f"xl:{p['id']}")] for p in items]
    rows.append(nav(r, "xc"))
    return ui.join(title("📚", r.L("PUSH'LAR", "ПУШИ")), "", card(lines)), kb(*rows)


# ───────────────────────── ▶️ yuborish
@screen("xs", "full")
async def start(ctx, r: Req):
    cp = ctx.crm_pusher
    slot = r.args[0] if r.args and r.args[0] in SLOT_ICON else "day"
    cur = cp.current()
    if cp.running:
        return r.L("⚠️ Push allaqachon ketyapti", "⚠️ Пуш уже идёт")
    if cur is None:
        return r.L("⚠️ Avval Push qo'shing — «➕ Yangi Push»", "⚠️ Сначала добавьте Пуш — «➕ Новый Пуш»")
    accs = cp.accounts()
    if not accs:
        return r.L("⚠️ Avval «📲 Akkauntlar»da akkaunt yoqing", "⚠️ Сначала включите аккаунт в «📲 Аккаунты»")
    what = {"morning": r.L("🌅 Ertalabki — bugun gaplashmaganlarga, oxirgi xabari yangisidan eskisiga.",
                           "🌅 Утренний — тем, с кем сегодня не говорили, от свежих к старым."),
            "day": r.L("☀️ Kunduzgi — hozir gaplashayotganlardan tashqari hammaga, yangisidan eskisiga.",
                       "☀️ Дневной — всем, кроме тех, с кем говорят сейчас, от свежих к старым."),
            "evening": r.L("🌙 Kechki — ☀️ dagidek tartibda.", "🌙 Вечерний — в порядке как ☀️.")}[slot]
    if len(r.args) < 2 or r.args[1] != "go":
        lines = [what, "", f"📚 <b>{_push_label(r, cur)}</b>"]
        for acc in accs:
            n = cp.limit(acc)
            lines.append(f"• {h(_acc_name(ctx, r, acc))} — " + (r.L(f"{n} ta lidgacha", f"до {n} лидов") if n else
                                                              r.L("hammasiga", "всем"))
                         + ("" if cp.tpl(cur["id"], acc) else r.L(" · ⚠️ shablon yo'q — o'tkaziladi",
                                                                  " · ⚠️ нет шаблона — пропуск")))
        lines.append(r.L("«Ждут ответа» va o'qilmagan xabarli chatlarga yuborilmaydi.",
                         "В «Ждут ответа» и чаты с непрочитанными — не отправляется."))
        return ui.join(title(SLOT_ICON[slot], r.L("CRM PUSH — BOSHLAYMI?", "CRM ПУШ — НАЧАТЬ?")), "", card(lines)), kb(
            [(r.L("✅ Boshlash", "✅ Начать"), f"xs:{slot}:go")], nav(r, "xc"))
    chat, lang, uid = r.chat_id, r.lang, r.uid
    L = (lambda uz, ru: ru if lang == "ru" else uz)

    async def job():
        res = await cp.run(slot, lambda acc: pin_asker(ctx, chat, uid, lang, _acc_name(ctx, r, acc)))
        if res.get("error"):
            return
        sent = sum(v["sent"] for v in res["stats"].values())
        total = sum(v["total"] for v in res["stats"].values())
        lines = [L(f"{SLOT_ICON[slot]} CRM Push №{res['push_id']} " + ("to'xtatildi" if res["status"] == "stopped" else "tugadi")
                   + f": {sent}/{total}", f"{SLOT_ICON[slot]} CRM Пуш №{res['push_id']} "
                   + ("остановлен" if res["status"] == "stopped" else "завершён") + f": {sent}/{total}")]
        for acc, v in res["stats"].items():
            who = _acc_name(ctx, r, acc)
            lines.append(f"• {who}: {v['sent']}/{v['total']}" + (f" · ✖️ {v['failed']}" if v["failed"] else "")
                         + (f" · ⏭ {v['skipped']}" if v["skipped"] else "") + (f"\n   ⚠️ {v['why']}" if v["why"] else ""))
        await ctx.bot.send_message(chat, "\n".join(lines))
    ui.bg(job())
    await asyncio.sleep(0)
    r.args = []
    return await home(ctx, r)


@screen("xx", "full")
async def stop(ctx, r: Req):
    ctx.crm_pusher.stop()
    ui.view(r, "xc")
    r.args = []
    return await home(ctx, r)


# ───────────────────────── 🧾 natija
@screen("xh", "full")
async def history(ctx, r: Req):
    rows = ctx.db.all("SELECT * FROM crm_runs ORDER BY id DESC LIMIT 10")
    lines = [_run_line(ctx, r, x) for x in rows] or [r.L("Hali CRM Push bo'lmagan.", "CRM Пуша ещё не было.")]
    return ui.join(title("🧾", r.L("CRM PUSH NATIJASI", "РЕЗУЛЬТАТ CRM ПУША")), "", card(lines)), kb(nav(r, "xc"))


# ───────────────────────── 📎 oddiy shablon (egasi, 2026-12-08): papka tanlanadi yoki yangi nom yoziladi (bot ochadi);
# video, ovoz, кружок … yuboriladi yoki pereslat qilinadi, nomi yoziladi — shu nom bilan qo'shiladi, keyingisi kutiladi.
# «Мои» — faqat o'sha akkaunt ko'radi. Kimga: menga, sherigimga yoki ikkalamizga (yoqilgan akkauntlar, belgilab).
TOFF: dict[int, set] = {}                         # kim → qaysi akkauntlarga qo'shilmaydi (qolgan yoqilganlarga — ha)
TFOLD: dict[int, list] = {}                       # kim → ekrandagi papkalar (tugmada — tartib raqami)
_TLOCK = asyncio.Lock()                           # shablonlar navbat bilan (yangi papka ikki marta ochilmasin)
FOLDER_MAX = 40                                   # CRM'da papka nomi shuncha belgigacha


def _tsel(ctx, uid: int) -> list[int]:
    off = TOFF.get(uid, set())
    return [a for a in ctx.crm_pusher.accounts() if a not in off]


def _tready(ctx, r: Req) -> str | None:
    if not ctx.db.get("crm_bot"):
        return r.L("⚠️ Avval «🤖 CRM boti»ni yozing", "⚠️ Сначала укажите «🤖 Бот CRM»")
    if not ctx.crm_pusher.accounts():
        return r.L("⚠️ Avval «📲 Akkauntlar»da akkaunt yoqing", "⚠️ Сначала включите аккаунт в «📲 Аккаунты»")
    return None


def _who(ctx, r: Req) -> str:
    return ", ".join(h(_acc_name(ctx, r, a)) for a in _tsel(ctx, r.uid))


def _ask_media(ctx, r: Req, folder: str, label: str, note: str = ""):
    ui.ask(r, "xtpl", "xt", folder=folder, label=label)
    return ui.join(title("📎", r.L("SHABLON QO'SHISH", "ДОБАВИТЬ ШАБЛОН")), "", card(
        ([note, ""] if note else []) + [
            f"📁 <b>{h(label)}</b> · 👤 {_who(ctx, r)}",
            r.L("Yuboring yoki pereslat qiling: 🎤 ovozli, ⭕ кружок, 🎬 video, 🖼 rasm, fayl (20 MB gacha) yoki matn. "
                "Keyin nomini so'rayman — shablon shu nom bilan qo'shiladi.",
                "Пришлите или перешлите: 🎤 голосовое, ⭕ кружок, 🎬 видео, 🖼 фото, файл (до 20 МБ) или текст. "
                "Потом спрошу название — шаблон добавится с этим названием.")])), kb(
        [(r.L("📁 Boshqa papka", "📁 Другая папка"), "xt"), (r.L("✅ Tayyor", "✅ Готово"), "xc")])


@screen("xt", "full")
async def tpl_home(ctx, r: Req):
    err = _tready(ctx, r)
    if err:
        return err
    a = r.args
    if len(a) >= 2 and a[0] == "a":
        acc = int(a[1])
        TOFF[r.uid] = TOFF.get(r.uid, set()) ^ {acc}
        ui.view(r, "xt")
    elif a and a[0] in ("f", "n"):
        if not _tsel(ctx, r.uid):
            return r.L("⚠️ Kamida bitta akkauntni belgilang", "⚠️ Отметьте хотя бы один аккаунт")
        if a[0] == "n":
            ui.ask(r, "xfold", "xt")
            return ui.join(title("📎", r.L("YANGI PAPKA", "НОВАЯ ПАПКА")), "", card([
                r.L(f"Papka nomini yozing ({FOLDER_MAX} belgigacha). CRM'da bo'lmasa — bot ochadi.",
                    f"Напишите название папки (до {FOLDER_MAX} символов). Если в CRM её нет — бот создаст.")])), \
                ui.cancel_kb(r, "xt")
        names = TFOLD.get(r.uid) or []
        i = int(a[1]) if len(a) >= 2 and a[1].isdigit() else -1
        if not 0 <= i < len(names):
            return r.L("⚠️ Ro'yxat eskirgan — qaytadan oching", "⚠️ Список устарел — откройте заново")
        return _ask_media(ctx, r, *names[i])
    sel = _tsel(ctx, r.uid)
    lines = [r.L("Oddiy shablon (Push emas) — CRM'da «Мои»: faqat qo'shilgan akkaunt ko'radi. Kimga qo'shilsin — "
                 "belgilang, keyin papkani tanlang yoki yangisini yozing.",
                 "Обычный шаблон (не Пуш) — в CRM «Мои»: видит только аккаунт, куда добавлен. Отметьте, кому "
                 "добавить, потом выберите папку или напишите новую.")]
    rows = []
    for acc, name, _o in _accounts(ctx, r):
        if acc in ctx.crm_pusher.accounts():
            rows.append([(("✅ " if acc in sel else "⚪ ") + name[:30], f"xt:a:{acc}")])
    folders: list[tuple[str, str]] = []
    tok = NO_PIN.set(True)                               # ekran PIN kutib qolmasin — kerak bo'lsa 📲 → 🔐 da
    try:
        for acc in sel:
            try:
                for f in await ctx.crm.session(acc).folders():
                    key = f.get("name") or ""
                    if f.get("team") or key.upper() == PUSH_FOLDER or key in (k for k, _l in folders):
                        continue
                    folders.append((key, f.get("label") or key or "Шаблоны"))
            except CrmError as exc:
                lines.append(f"⚠️ {h(_acc_name(ctx, r, acc))}: {h(exc)} — "
                             + r.L("«📲 Akkauntlar» → «🔐 Kirishni tekshirish»", "«📲 Аккаунты» → «🔐 Проверить вход»"))
    finally:
        NO_PIN.reset(tok)
    if not any(k == "" for k, _l in folders):
        folders.insert(0, ("", "Шаблоны"))
    TFOLD[r.uid] = folders
    rows += ui.grid([("📁 " + label[:28], f"xt:f:{i}") for i, (_k, label) in enumerate(folders)])
    rows.append([(r.L("✏️ Yangi papka", "✏️ Новая папка"), "xt:n")])
    rows.append(nav(r, "xc"))
    return ui.join(title("📎", r.L("SHABLON QO'SHISH", "ДОБАВИТЬ ШАБЛОН")), "", card(lines)), kb(*rows)


@on_input("xfold", "full")
async def tpl_folder(ctx, r: Req):
    name = re.sub(r"\s+", " ", (r.text or "")).strip()
    if not name or len(name) > FOLDER_MAX:
        return r.L(f"⚠️ Nom 1–{FOLDER_MAX} belgi bo'lsin", f"⚠️ Название — 1–{FOLDER_MAX} символов")
    if name.upper() == PUSH_FOLDER:
        return r.L("⚠️ «PUSH» — Push papkasi, boshqa nom yozing", "⚠️ «PUSH» — папка Пуша, напишите другое")
    return _ask_media(ctx, r, name, name)


@on_input("xtpl", "full")
async def tpl_got(ctx, r: Req, folder: str = "", label: str = ""):
    p = await _take(ctx, r)
    if isinstance(p, str):
        return p
    PENDING[r.uid] = p
    ui.ask(r, "xtname", "xt", folder=folder, label=label)
    return ui.join(title("📎", r.L("SHABLON QO'SHISH", "ДОБАВИТЬ ШАБЛОН")), "", card([
        f"📁 <b>{h(label)}</b> · {_kind(r, p['kind'])}",
        r.L("Shablon nomini yozing (80 belgigacha).", "Напишите название шаблона (до 80 символов).")])), \
        ui.cancel_kb(r, "xt")


@on_input("xtname", "full")
async def tpl_name(ctx, r: Req, folder: str = "", label: str = ""):
    name = re.sub(r"\s+", " ", (r.text or "")).strip()[:80]
    if not name:
        return r.L("⚠️ Shablon nomini yozing", "⚠️ Напишите название шаблона")
    p = PENDING.pop(r.uid, None)
    if p is None:
        return _ask_media(ctx, r, folder, label)
    accs = _tsel(ctx, r.uid)
    chat, lang, uid = r.chat_id, r.lang, r.uid
    L = (lambda uz, ru: ru if lang == "ru" else uz)

    async def job():
        done, bad = [], []
        async with _TLOCK:
            for acc in accs:
                who = _acc_name(ctx, r, acc)
                try:
                    s = ctx.crm.session(acc, pin_asker(ctx, chat, uid, lang, who))
                    await _put(s, await s.ensure_folder(folder), name, p)
                    done.append(who)
                except CrmError as exc:
                    bad.append(f"{who}: {exc}")
                except Exception as exc:
                    log.exception("CRM oddiy shablon")
                    bad.append(f"{who}: {type(exc).__name__}")
        text = (L(f"✅ «{name}» → 📁 {label}: ", f"✅ «{name}» → 📁 {label}: ") + ", ".join(done) if done else
                L(f"⚠️ «{name}» CRM'ga qo'shilmadi.", f"⚠️ «{name}» не добавлен в CRM."))
        if bad:
            text += "\n" + "\n".join("⚠️ " + b for b in bad)
        await ctx.bot.send_message(chat, text)
    ui.bg(job())
    return _ask_media(ctx, r, folder, label, r.L(f"⏳ «{h(name)}» qo'shilmoqda — tayyor bo'lsa xabar keladi. Keyingisini "
                                                 "yuboring.", f"⏳ «{h(name)}» добавляется — придёт сообщение. "
                                                 "Присылайте следующий."))
