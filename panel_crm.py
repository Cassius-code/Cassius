"""📣 Push paneli — CRM orqali (egasi, 2026-12-08). Push xabari — CRM'dagi alohida «PUSH» papkasidagi shablon (video,
ovoz, кружок, rasm, fayl yoki matn — egasi botga yuboradi, bot CRM'ga qo'shadi). Kimga — eski Push qoidalari: lid
qachon yozgani (🌅 / ☀️ / 🌙, davr, baza, jim turish, takror), 🏷 lid statuslari tugma bilan. Akkaunt — bitta.
📎 — oddiy shablon tanlangan papkaga («Мои»). Lidlarning xabarlari o'qilmaydi."""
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
from .crm import LIST_MAX, NO_PIN, PUSH_FOLDER, CrmError
from .push import MIN_REPEAT
from .timeutil import parse_date, parse_minutes, parse_number
from .ui import Req, card, h, kb, nav, on_input, screen, title

log = logging.getLogger("panel_crm")

MAX_MEDIA = 20 * 1024 * 1024                    # Telegram bot API shundan kattasini yuklab bermaydi
PREVIEW_WAIT = 60                               # ✅ Boshlashdan oldingi hisob CRM'dan shuncha soniyada kelmasa — xato
KIND_UZ = {"voice": "🎤 ovozli", "round": "⭕ кружок", "video": "🎬 video", "photo": "🖼 rasm", "file": "📄 fayl",
           "text": "✏️ matn"}
KIND_RU = {"voice": "🎤 голосовое", "round": "⭕ кружок", "video": "🎬 видео", "photo": "🖼 фото", "file": "📄 файл",
           "text": "✏️ текст"}
SLOT_ICON = {"morning": "🌅", "day": "☀️", "evening": "🌙"}
SLOT_NAME = {"morning": ("🌅 Ertalabki push", "🌅 Утренний пуш"), "day": ("☀️ Kunduzgi push", "☀️ Дневной пуш"),
             "evening": ("🌙 Kechki push", "🌙 Вечерний пуш")}
SLOT_GO = {"morning": ("🌅 Ertalabkiga o'tish", "🌅 На утренний"), "day": ("☀️ Kunduzgiga o'tish", "☀️ На дневной"),
           "evening": ("🌙 Kechkiga o'tish", "🌙 На вечерний")}
SPEED_UZ = {"fast": "tez 1–2 s", "normal": "oddiy 2–3 s", "slow": "ehtiyot 3–5 s"}
SPEED_RU = {"fast": "быстро 1–2 с", "normal": "обычно 2–3 с", "slow": "осторожно 3–5 с"}
DRIPS = (("", "Hammasi birdan", "Всё сразу"), ("5/5", "5 daqiqada 5 ta", "5 шт. за 5 мин"),
         ("7/10", "10 daqiqada 7 ta", "7 шт. за 10 мин"), ("8/10", "10 daqiqada 8 ta", "8 шт. за 10 мин"))
PERIODS = (("7", "7 kun", "7 дней"), ("14", "14 kun", "14 дней"), ("30", "30 kun", "30 дней"),
           ("60", "60 kun", "60 дней"), ("all", "Hammasi", "Все"))
DATE_RE = r"\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.\d{2,4}"
PENDING: dict[int, dict] = {}                    # egasi → yuborgan media/matn (nom kutilmoqda); faqat xotirada
STAT: dict[int, list] = {}                       # kim → ekrandagi CRM statuslari (tugmada — tartib raqami)
TFOLD: dict[int, list] = {}                      # kim → ekrandagi papkalar (tugmada — tartib raqami)
_PIN_LOCK: dict[int, asyncio.Lock] = {}          # bir vaqtda faqat bitta PIN so'raladi
_TLOCK = asyncio.Lock()                          # shablonlar navbat bilan (yangi papka ikki marta ochilmasin)
FOLDER_MAX = 40                                  # CRM'da papka nomi shuncha belgigacha


def _kind(r: Req, k: str) -> str:
    return (KIND_RU if r.lang == "ru" else KIND_UZ).get(k, k)


def _accounts(ctx, r: Req) -> list[tuple[int, str, bool]]:
    """(akkaunt, nomi, ulanganmi): botga ulangan akkauntlar (-1 — birinchi ulangani; egasi: «asosiy akk degan gap
    keremas» — nomi shunchaki akkaunt)."""
    from .accounts import MAIN
    ub = ctx.userbot
    out = [(MAIN, "📲 " + (getattr(ub, "me_label", "") or r.L("Akkaunt", "Аккаунт")),
            ub is not None and getattr(ub, "state", "") == "online")]
    for a in ctx.db.all("SELECT * FROM accounts WHERE paused=0 ORDER BY id"):
        acc = ctx.pool.sender(a["id"]) if ctx.pool is not None else None
        out.append((a["id"], f"📲 {a['name']} {a['label']}".strip(), acc is not None and getattr(acc, "state", "") == "online"))
    return out


def _acc_name(ctx, r: Req, acc_id: int) -> str:
    return next((n for a, n, _o in _accounts(ctx, r) if a == acc_id), f"#{acc_id}")


def _acc_line(ctx, r: Req) -> str:
    acc = ctx.crm_pusher.account()
    for a, name, online in _accounts(ctx, r):
        if a == acc:
            name = name.removeprefix("📲 ")
            return f"{'🟢' if online else '🔴'} {h(name)}" + ("" if online else r.L(" — ulanmagan", " — не подключён"))
    return r.L("⚠️ tanlanmagan — ⚙️ → 📲 Akkaunt", "⚠️ не выбран — ⚙️ → 📲 Аккаунт")


def _push_label(r: Req, p) -> str:
    return f"№{p['id']} · {_kind(r, p['kind'])}" + (f" · «{h(p['title'])}»" if p["title"] else "")


def menu_lines(ctx, r: Req) -> list[str]:
    """Bosh menyu uchun (jonli — faqat bazadan): hozirgi Push, ketayotgani yoki oxirgi natija, CRM akkaunti."""
    cp = ctx.crm_pusher
    cur = cp.current()
    out = [f"📣 {r.L('Push', 'Пуш')} — " + (f"<b>{_push_label(r, cur)}</b>" if cur is not None else
                                           r.L("yo'q (📣 Push → ➕ Yangi Push)", "нет (📣 Пуш → ➕ Новый Пуш)"))]
    if cp.running:
        out.append(f"⏳ {r.L('Yuborilmoqda', 'Идёт рассылка')} — <b>{h(cp.progress_text or '…')}</b>")
    else:
        last = ctx.db.one("SELECT * FROM crm_runs ORDER BY id DESC LIMIT 1")
        if last is not None:
            out.append("🧾 " + _run_line(ctx, r, last).split("\n")[0])
    out.append(f"📲 {r.L('Akkaunt', 'Аккаунт')} — {_acc_line(ctx, r)}")
    if not ctx.db.get("crm_bot"):
        out.append(r.L("⚠️ CRM boti ko'rsatilmagan — 📣 Push → ⚙️ → 🤖 CRM boti",
                       "⚠️ Бот CRM не указан — 📣 Пуш → ⚙️ → 🤖 Бот CRM"))
    return out


def _statuses_text(ctx, r: Req) -> str:
    sel = ctx.crm_pusher.statuses()
    return ", ".join(h(v) for v in sel.values()) if sel else r.L("hammasi", "все")


def _period_text(ctx, r: Req) -> str:
    from .panel_push import period_text
    return period_text(ctx, r)


def _base_text(ctx, r: Req) -> str:
    from .panel_push import dstr
    d = dstr(ctx.db.get("push_base_from") or "2026-08-28")
    return r.L(f"{d} dan", f"с {d}")


def _drip_text(ctx, r: Req) -> str:
    n, m = ctx.pusher.drip()
    return r.L(f"{m} daqiqada {n} tadan", f"по {n} каждые {m} мин") if n else r.L("o'chiq (hammasi birdan)",
                                                                                  "выкл (всё сразу)")


def _speed_text(ctx, r: Req) -> str:
    sp = ctx.db.get("push_speed")
    return (SPEED_RU if r.lang == "ru" else SPEED_UZ).get(sp, sp)


def _ready(ctx, r: Req) -> str | None:
    """CRM bilan ishlashdan oldin: bot va akkaunt bormi (bo'lmasa — nima qilish kerak)."""
    if not ctx.db.get("crm_bot"):
        return r.L("⚠️ Avval ⚙️ Sozlamalar → «🤖 CRM boti»ni yozing", "⚠️ Сначала ⚙️ Настройки → «🤖 Бот CRM»")
    acc = ctx.crm_pusher.account()
    if not any(a == acc and online for a, _n, online in _accounts(ctx, r)):
        return r.L("⚠️ CRM akkaunti ulanmagan — ⚙️ Sozlamalar → «📲 Akkaunt»",
                   "⚠️ Аккаунт CRM не подключён — ⚙️ Настройки → «📲 Аккаунт»")
    return None


def pin_asker(ctx, chat: int, uid: int, lang: str, who: str):
    """CRM PIN so'rasa — egasi shu chatga yozadi (xabar darhol o'chadi, PIN saqlanmaydi), 3 daqiqa kutiladi."""
    from .panel_settings import PIN_WAIT
    L = (lambda uz, ru: ru if lang == "ru" else uz)

    async def ask_pin(note: str) -> str | None:
        async with _PIN_LOCK.setdefault(uid, asyncio.Lock()):
            fut = asyncio.get_running_loop().create_future()
            PIN_WAIT[uid] = fut
            ui.WAIT[uid] = {"act": "xpin", "data": {}, "back": "u"}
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
    return ui.join(title("📣", r.L("PUSH", "ПУШ")), "", card([
        r.L("⏳ PIN yuborildi — tekshirilmoqda. Xabaringiz o'chirildi, PIN saqlanmaydi.",
            "⏳ PIN отправлен — проверяю. Ваше сообщение удалено, PIN не сохраняется.")])), kb(nav(r, "u"))


# ───────────────────────── 📣 bosh sahifa (jonli yangilanadi — faqat bazadan, CRM'ga so'rov yo'q)
@screen("u", "full")
async def home(ctx, r: Req):
    cp, db = ctx.crm_pusher, ctx.db
    ui.view(r, "u")
    cur = cp.current()
    acc = cp.account()
    if cur is None:
        now_push = [r.L("<i>Push yo'q — «➕ Yangi Push» bosing va video, ovoz yoki matn yuboring.</i>",
                        "<i>Пуша нет — нажмите «➕ Новый Пуш» и пришлите видео, голосовое или текст.</i>")]
    else:
        now_push = [f"📚 <b>{_push_label(r, cur)}</b>",
                    r.L(f"Oldi: <b>{cp.got_count(cur['id'])}</b> ta lid — ularga bu Push boshqa ketmaydi",
                        f"Получили: <b>{cp.got_count(cur['id'])}</b> — им этот Пуш больше не уйдёт")]
        if not cp.tpl(cur["id"], acc):
            now_push.append(r.L("⚠️ Bu akkauntda shu Push shabloni yo'q — «➕ Yangi Push» bilan qayta qo'shing",
                                "⚠️ В этом аккаунте нет шаблона этого Пуша — добавьте заново «➕ Новый Пуш»"))
    n = cp.limit()
    rules = [f"🏷 {r.L('Statuslar', 'Статусы')} — <b>{_statuses_text(ctx, r)}</b>",
             f"🗓 {r.L('Davr', 'Период')} — {_period_text(ctx, r)} · 📅 {_base_text(ctx, r)}",
             f"🔢 {r.L('Bir martada', 'За раз')} — <b>{n or r.L('hammasiga', 'всем')}</b> · ⚡ {_speed_text(ctx, r)}"
             + (f" · ⏱ {_drip_text(ctx, r)}" if ctx.pusher.drip()[0] else ""),
             f"📲 {_acc_line(ctx, r)}"]
    if not db.get("crm_bot"):
        rules.append(r.L("⚠️ CRM boti ko'rsatilmagan — ⚙️ Sozlamalar → «🤖 CRM boti»",
                         "⚠️ Бот CRM не указан — ⚙️ Настройки → «🤖 Бот CRM»"))
    parts = [title("📣", r.L("PUSH", "ПУШ"), r.L("issiq lidlarga xabar · CRM orqali", "сообщение горячим лидам · через CRM")),
             "", card(now_push), card(rules)]
    if cp.running:
        parts.append(card([f"⏳ {r.L('Yuborilmoqda', 'Идёт рассылка')} — <b>{h(cp.progress_text or '…')}</b>",
                           r.L("<i>Raqamlar shu yerda o'zi yangilanadi. Menyuga o'tsangiz ham Push davom etadi.</i>",
                               "<i>Цифры обновляются здесь сами. Можно уйти в меню — рассылка продолжится.</i>")]))
    else:
        last = db.one("SELECT * FROM crm_runs ORDER BY id DESC LIMIT 1")
        if last is not None:
            parts.append(card([_run_line(ctx, r, last)]))
    rows = []
    if cp.running:
        rows.append([(r.L("⏹ To'xtatish", "⏹ Остановить"), "xx")])
    else:
        rows.append([(r.L("🌅 Ertalabki", "🌅 Утренний"), "xs:morning"), (r.L("☀️ Kunduzgi", "☀️ Дневной"), "xs:day"),
                     (r.L("🌙 Kechki", "🌙 Вечерний"), "xs:evening")])
    rows += ui.grid([(r.L("➕ Yangi Push", "➕ Новый Пуш"), "xn"), (r.L("📚 Push'lar", "📚 Пуши"), "xl"),
                     (r.L("🏷 Statuslar", "🏷 Статусы"), "xst"), (r.L("⚙️ Sozlamalar", "⚙️ Настройки"), "xo"),
                     (r.L("📎 Shablon qo'shish", "📎 Добавить шаблон"), "xt"), (r.L("🧾 Natija", "🧾 Результат"), "xh")])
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
    out = (f"{st} {when} · {SLOT_ICON.get(row['slot'], '')} №{row['push_id']} · "
           f"{r.L('yuborildi', 'отправлено')} <b>{row['sent']}</b>/{row['total']}"
           + (f" · ✖️ {row['failed']}" if row["failed"] else ""))
    try:
        note = json.loads(row["note"] or "{}")
    except ValueError:
        note = {}
    for v in note.values():
        if isinstance(v, dict) and v.get("why"):
            out += f"\n⚠️ {h(v['why'])}"
    return out


# ───────────────────────── ▶️ yuborish: avval kimga ketishi ko'rsatiladi (eski Push'dagidek), keyin ✅ Boshlash
def _rule(ctx, r: Req, slot: str) -> str:
    idle = ctx.db.get_int("push_idle_minutes")
    parts = [r.L("Bugun gaplashmaganlarga.", "Тем, с кем сегодня не общались.") if slot == "morning" else "",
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
    if cur is None:
        return r.L("⚠️ Avval Push qo'shing — «➕ Yangi Push»", "⚠️ Сначала добавьте Пуш — «➕ Новый Пуш»")
    err = _ready(ctx, r)
    if err:
        return err
    if not cp.tpl(cur["id"], cp.account()):
        return r.L("⚠️ Bu akkauntda shu Push shabloni yo'q — «➕ Yangi Push» bilan qayta qo'shing",
                   "⚠️ В этом аккаунте нет шаблона этого Пуша — добавьте заново «➕ Новый Пуш»")
    if len(r.args) >= 2 and r.args[1] == "go":
        _run_job(ctx, r, slot)
        await asyncio.sleep(0)                             # Push boshlansin — ekranda darhol «yuborilmoqda»
        ui.view(r, "u")
        r.args = []
        return await home(ctx, r)
    name = r.L(*SLOT_NAME[slot])
    head = [f"<b>{name}</b> · 📚 {_push_label(r, cur)}", f"<i>{_rule(ctx, r, slot)}</i>"]
    tok = NO_PIN.set(True)                                 # ekran PIN kutib qolmasin — kerak bo'lsa ⚙️ → 🔐 da
    try:
        aud = await asyncio.wait_for(cp.preview(slot), PREVIEW_WAIT)
    except (CrmError, asyncio.TimeoutError) as exc:
        why = str(exc) if isinstance(exc, CrmError) else r.L("CRM javob bermadi", "CRM не ответил")
        return ui.join(title("🚀", r.L("PUSHNI TASDIQLANG", "ПОДТВЕРДИТЕ ПУШ")), "", card(head + ["", f"⚠️ {h(why)}",
            r.L("CRM'ga kirib bo'lmasa: ⚙️ Sozlamalar → «🔐 Kirishni tekshirish» (PIN so'ralsa — shu chatga yozasiz).",
                "Если не входит в CRM: ⚙️ Настройки → «🔐 Проверить вход» (если спросит PIN — напишете сюда).")])), \
            kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), f"xs:{slot}")], nav(r, "u"))
    finally:
        NO_PIN.reset(tok)
    n, g, s = len(aud["items"]), aud["groups"], aud["stat"]
    steps = [f"{i + 1}) {a} — <b>{b}</b>" for i, (a, b) in enumerate(
        [(r.L("bugun", "сегодня"), g["today"]), (r.L("kecha", "вчера"), g["yesterday"]),
         (r.L("shu hafta", "на этой неделе"), g["week"]), (r.L("eskiroq", "раньше"), g["older"])]) if b]
    repeat = max(MIN_REPEAT, ctx.db.get_int("push_repeat_minutes"))
    skipped = [(r.L("javob kutayotgan", "ждут ответа"), s["waiting"]),
               (r.L("davrdan tashqari", "вне периода"), s["window"]),
               (r.L("shu Push'ni olgan", "уже получали этот Пуш"), s["got_before"]),
               (r.L(f"{repeat // 60} soat ichida Push olgan", f"получали Пуш за {repeat // 60} ч"), s["repeated"]),
               (r.L("hozir gaplashayotgan", "сейчас в переписке"), s["busy"]),
               (r.L("bugun gaplashgan", "сегодня общались"), s["today"])]
    sk = ", ".join(f"{a} — {b}" for a, b in skipped if b)
    info = head + [""]
    if steps:
        info += [r.L("Oxirgi yozishmasi:", "Последняя переписка:")] + steps + [""]
    info.append(r.L(f"Jami: <b>{n}</b> · ≈ {cp.estimate_minutes(n)} daq", f"Всего: <b>{n}</b> · ≈ {cp.estimate_minutes(n)} мин")
                if n else r.L("Hozir yuboriladigan lid yo'q.", "Сейчас некому отправлять."))
    if aud["pool"] > n:
        info.append(r.L(f"Mos keladi: {aud['pool']} ta, bir martada — {n} ta (qolgani keyingi safar).",
                        f"Подходит: {aud['pool']}, за раз — {n} (остальные в следующий раз)."))
    dn, dm = ctx.pusher.drip()
    if n and dn:
        info.append(r.L(f"⏱ Bo'lib: {dm} daqiqada {dn} tadan", f"⏱ Частями: по {dn} каждые {dm} мин"))
    if sk:
        info.append(r.L("O'tkazildi: ", "Пропущено: ") + sk)
    if aud.get("capped"):
        info.append(r.L(f"⚠️ CRM ro'yxatni {LIST_MAX} tagacha beradi — undan eskilari ko'rinmadi.",
                        f"⚠️ CRM отдаёт список до {LIST_MAX} — более старые не видны."))
    rows = [[(r.L("✅ Boshlash", "✅ Начать"), f"xs:{slot}:go")]] if n else []
    rows += ui.grid([(r.L(*SLOT_GO[k]), f"xs:{k}") for k in SLOT_ICON if k != slot], 2)
    rows.append(nav(r, "u"))
    return ui.join(title("🚀", r.L("PUSHNI TASDIQLANG", "ПОДТВЕРДИТЕ ПУШ")), "", card(info)), kb(*rows)


def _run_job(ctx, r: Req, slot: str) -> None:
    cp = ctx.crm_pusher
    chat, lang, uid = r.chat_id, r.lang, r.uid
    L = (lambda uz, ru: ru if lang == "ru" else uz)

    async def job():
        res = await cp.run(slot, lambda acc: pin_asker(ctx, chat, uid, lang, _acc_name(ctx, r, acc)))
        if res.get("error"):
            return
        v = next(iter(res["stats"].values()))
        lines = [L(f"{SLOT_ICON[slot]} Push №{res['push_id']} " + ("to'xtatildi" if res["status"] == "stopped" else "tugadi")
                   + f": {v['sent']}/{v['total']}", f"{SLOT_ICON[slot]} Пуш №{res['push_id']} "
                   + ("остановлен" if res["status"] == "stopped" else "завершён") + f": {v['sent']}/{v['total']}")]
        if v["failed"]:
            lines.append(L(f"✖️ Yuborilmadi: {v['failed']}", f"✖️ Не отправлено: {v['failed']}"))
        if v["skipped"]:
            lines.append(L(f"⏭ Gaplashib qolgani uchun o'tkazildi: {v['skipped']}",
                           f"⏭ Пропущено — заговорили: {v['skipped']}"))
        if v["why"]:
            lines.append(f"⚠️ {v['why']}")
        if v.get("capped"):
            lines.append(L(f"⚠️ CRM ro'yxatni {LIST_MAX} tagacha beradi — undan eskilari ko'rinmadi.",
                           f"⚠️ CRM отдаёт список до {LIST_MAX} — более старые не видны."))
        await ctx.bot.send_message(chat, "\n".join(lines))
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
        opts += [(v, label) for v, label in sel.items() if all(v != x for x, _l in opts)]
        STAT[r.uid] = opts
    lines = [r.L("Push faqat belgilangan (✅) statusdagi lidlarga ketadi. Hech biri belgilanmasa — hammasiga.",
                 "Пуш уйдёт только лидам с отмеченными (✅) статусами. Если ничего не отмечено — всем."),
             f"{r.L('Hozir', 'Сейчас')}: <b>{_statuses_text(ctx, r)}</b>"]
    if note:
        lines += [note, r.L("CRM'ga kirib bo'lmasa: ⚙️ Sozlamalar → «🔐 Kirishni tekshirish».",
                            "Если не входит в CRM: ⚙️ Настройки → «🔐 Проверить вход».")]
    elif not opts:
        lines.append(r.L("CRM'da status topilmadi.", "В CRM статусы не найдены."))
    btn = [(("✅ " if v in sel else "⚪ ") + label[:28], f"xst:t:{i}") for i, (v, label) in enumerate(opts)]
    rows = ui.grid(btn, 2)
    if sel:
        rows.append([(r.L("♻️ Hammasiga (belgilarni olib tashlash)", "♻️ Всем (снять отметки)"), "xst:c")])
    rows.append(nav(r, "u"))
    return ui.join(title("🏷", r.L("LID STATUSLARI", "СТАТУСЫ ЛИДОВ")), "", card(lines)), kb(*rows)


# ───────────────────────── ⚙️ sozlamalar (eski Push sozlamalarining o'zi + CRM ulanishi)
SET_ASK = {
    "push_limit": ("Bir martada nechta lidga? Son yozing. <code>0</code> — hammasiga.",
                   "Скольким лидам за раз? Напишите число. <code>0</code> — всем."),
    "push_idle_minutes": ("Necha daqiqa ichida gaplashganlarga (lid yoki xodim yozgan) Push yubormaslik? Masalan "
                          "<code>60</code> yoki <code>2 soat</code>.",
                          "Сколько минут после переписки (писал лид или сотрудник) не слать Пуш? Например "
                          "<code>60</code> или <code>2ч</code>."),
    "push_repeat_minutes": (f"Bir lidga Push'lar orasida necha daqiqa? (kamida {MIN_REPEAT})",
                            f"Сколько минут минимум между Пушами одному лиду? (не меньше {MIN_REPEAT})"),
    "push_base_from": ("Baza: qaysi sanadan beri yozishgan lidlarga? Masalan <code>28.08.2026</code>.",
                       "База: лидам, с кем переписка с какой даты? Например <code>28.08.2026</code>."),
    "range": ("Sana oralig'i: <code>01.10.2026 20.10.2026</code> yoki bitta sana (o'sha kundan bugungacha).",
              "Даты: <code>01.10.2026 20.10.2026</code> или одна дата (с неё по сегодня)."),
}


@screen("xo", "full")
async def settings(ctx, r: Req):
    db = ctx.db
    a = r.args
    if a and a[0] == "speed":
        order = ["slow", "normal", "fast"]
        cur = db.get("push_speed") if db.get("push_speed") in order else "normal"
        db.set("push_speed", order[(order.index(cur) + 1) % 3])
        ui.view(r, "xo")
    elif a and a[0] == "chk":
        err = _ready(ctx, r)
        if err:
            return err
        _check_job(ctx, r)
        ui.view(r, "xo")
        await ui.toast(ctx.bot, r.chat_id, r.L("⏳ CRM'ga kirib ko'ryapman…", "⏳ Пробую войти в CRM…"))
    elif a and a[0] in SET_ASK:
        ui.ask(r, "xset", "xop" if a[0] == "range" else "xo", key=a[0])
        return ui.join(title("⚙️", r.L("PUSH SOZLAMASI", "НАСТРОЙКА ПУША")), "",
                       card([r.L(*SET_ASK[a[0]])])), ui.cancel_kb(r, "xop" if a[0] == "range" else "xo")
    mins = r.L("daq", "мин")
    bot = db.get("crm_bot")
    n = ctx.crm_pusher.limit()
    lines = [f"🔢 {r.L('Bir martada', 'За раз')} — <b>{n or r.L('hammasiga', 'всем')}</b>",
             f"⚡ {r.L('Tezlik', 'Скорость')} — {_speed_text(ctx, r)}",
             f"⏱ {r.L('Bo‘lib yuborish', 'Частями')} — {_drip_text(ctx, r)}",
             f"⏳ {r.L('Jim turgan', 'Молчит')} — {db.get_int('push_idle_minutes')} {mins} "
             f"<i>({r.L('shu vaqt ichida gaplashganlarga yuborilmaydi', 'кто общался за это время — не шлём')})</i>",
             f"🔁 {r.L('Takror', 'Повтор')} — {max(MIN_REPEAT, db.get_int('push_repeat_minutes'))} {mins} "
             f"<i>({r.L('bir lidga Push‘lar orasida', 'между Пушами одному лиду')})</i>",
             f"🗓 {r.L('Davr', 'Период')} — {_period_text(ctx, r)}",
             f"📅 {r.L('Baza', 'База')} — {_base_text(ctx, r)}",
             "",
             f"🤖 {r.L('CRM boti', 'Бот CRM')} — " + (f"@{h(bot)}" if bot else r.L("⚠️ ko'rsatilmagan", "⚠️ не указан")),
             f"📲 {r.L('CRM akkaunti', 'Аккаунт CRM')} — {_acc_line(ctx, r)}"]
    btn = [(f"🔢 {r.L('Soni', 'Количество')}", "xo:push_limit"), (f"⚡ {r.L('Tezlik', 'Скорость')}", "xo:speed"),
           (f"⏱ {r.L('Bo‘lib', 'Частями')}", "xod"), (f"⏳ {r.L('Jim turgan', 'Молчит')}", "xo:push_idle_minutes"),
           (f"🔁 {r.L('Takror', 'Повтор')}", "xo:push_repeat_minutes"), (f"🗓 {r.L('Davr', 'Период')}", "xop"),
           (f"📅 {r.L('Baza', 'База')}", "xo:push_base_from"), (f"🤖 {r.L('CRM boti', 'Бот CRM')}", "xb"),
           (f"📲 {r.L('Akkaunt', 'Аккаунт')}", "xa"), (f"🔐 {r.L('Kirishni tekshirish', 'Проверить вход')}", "xo:chk")]
    return ui.join(title("⚙️", r.L("PUSH SOZLAMALARI", "НАСТРОЙКИ ПУША")), "", card(lines)), kb(*ui.grid(btn), nav(r, "u"))


@on_input("xset", "full")
async def setting_in(ctx, r: Req, key: str):
    db, text = ctx.db, (r.text or "").strip()
    if key == "push_limit":
        v = parse_number(text)
        if v is None or not 0 <= v <= 5000:
            return r.L("⚠️ 0 dan 5000 gacha son yozing", "⚠️ Напишите число от 0 до 5000")
        db.set(key, str(int(v)))
    elif key in ("push_idle_minutes", "push_repeat_minutes"):
        try:
            v = parse_minutes(text)
        except ValueError:
            return r.L("⚠️ Masalan: 60 yoki 2 soat", "⚠️ Например: 60 или 2ч")
        db.set(key, str(max(MIN_REPEAT, v) if key == "push_repeat_minutes" else v))
    elif key in ("push_base_from", "range"):
        found = re.findall(DATE_RE, text)
        try:
            a = parse_date(found[0]) if found else None
            b = parse_date(found[1]) if key == "range" and len(found) > 1 else None
        except ValueError:
            a = None
        if a is None or (b is not None and b < a):
            return r.L("⚠️ Masalan: 28.08.2026", "⚠️ Например: 28.08.2026") if key == "push_base_from" else \
                r.L("⚠️ Masalan: 01.10.2026 20.10.2026", "⚠️ Например: 01.10.2026 20.10.2026")
        if key == "range":
            db.set("push_range_from", a.isoformat())
            db.set("push_range_to", b.isoformat() if b else "")
            db.set("push_days", "0")
        else:
            db.set("push_base_from", a.isoformat())
            ub = ctx.userbot                               # eski sozlama bilan bir xil: Telegram bazasi ham qayta yig'iladi
            if ub is not None and getattr(ub, "state", "") == "online" and not getattr(ub, "deep_running", False):
                ui.bg(ub.deep_scan())
    else:
        ui.WAIT.pop(r.uid, None)
        return None
    ui.WAIT.pop(r.uid, None)
    r.args = []
    return await (period(ctx, r) if key == "range" else settings(ctx, r))


@screen("xod", "full")
async def drip(ctx, r: Req):
    """⏱ Bo'lib yuborish: N ta, keyin tanaffus (eski Push'dagi sozlamaning o'zi)."""
    db = ctx.db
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
    db = ctx.db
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


# ───────────────────────── 📲 CRM akkaunti (bitta) va 🤖 CRM boti
@screen("xa", "full")
async def account(ctx, r: Req):
    cp = ctx.crm_pusher
    if len(r.args) >= 2 and r.args[0] == "s" and r.args[1].lstrip("-").isdigit():
        acc = int(r.args[1])
        if any(a == acc for a, _n, _o in _accounts(ctx, r)):
            cp.set_account(acc)
        ui.view(r, "xa")
    cur = cp.account()
    lines = [r.L("Push va shablonlar shu akkaunt orqali ketadi: CRM shu akkauntda ochiladi (xodim telefonda ochgandek).",
                 "Пуш и шаблоны идут через этот аккаунт: CRM открывается в нём (как у сотрудника в телефоне)."),
             f"{r.L('Hozir', 'Сейчас')}: <b>{_acc_line(ctx, r)}</b>"]
    rows = [[(("✅ " if a == cur else "⚪ ") + ("🟢 " if online else "🔴 ") + name[:40], f"xa:s:{a}")]
            for a, name, online in _accounts(ctx, r)]
    rows.append(nav(r, "xo"))
    return ui.join(title("📲", r.L("CRM AKKAUNTI", "АККАУНТ CRM")), "", card(lines)), kb(*rows)


@screen("xb", "full")
async def bot_ask(ctx, r: Req):
    ui.ask(r, "xbot", "xo")
    cur = ctx.db.get("crm_bot")
    return ui.join(title("🤖", r.L("CRM BOTI", "БОТ CRM")), "", card([
        r.L("CRM ochiladigan botning username'ini yozing, masalan <code>@crm2048bot</code>.",
            "Напишите username бота, в котором открывается CRM, например <code>@crm2048bot</code>.")]
        + ([r.L(f"Hozir: @{h(cur)}", f"Сейчас: @{h(cur)}")] if cur else []))), ui.cancel_kb(r, "xo")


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
    return await settings(ctx, r)


def _check_job(ctx, r: Req) -> None:
    acc = ctx.crm_pusher.account()
    chat, lang, uid, name = r.chat_id, r.lang, r.uid, _acc_name(ctx, r, acc)
    L = (lambda uz, ru: ru if lang == "ru" else uz)

    async def job():
        try:
            s = ctx.crm.session(acc, pin_asker(ctx, chat, uid, lang, name))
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
        except CrmError as exc:
            text = f"⚠️ {name}: CRM — {exc}"
        except Exception as exc:
            log.exception("CRM kirishni tekshirish")
            text = f"⚠️ {name}: CRM ({type(exc).__name__})"
        await ctx.bot.send_message(chat, text)
    ui.bg(job())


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
        r.L("Bu yangi raqamli Push bo'ladi.", "Это будет новый Пуш с номером.")])), ui.cancel_kb(r, "u")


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
    ui.ask(r, "xtitle", "u")
    return ui.join(title("➕", r.L("YANGI PUSH", "НОВЫЙ ПУШ")), "", card([
        r.L(f"Qabul qilindi: {_kind(r, p['kind'])}.", f"Принято: {_kind(r, p['kind'])}."),
        r.L("CRM'dagi nomini yozing (80 belgigacha) yoki <code>-</code> — bot o'zi nom beradi.",
            "Напишите название для CRM (до 80 символов) или <code>-</code> — бот назовёт сам.")])), ui.cancel_kb(r, "u")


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
    acc = cp.account()
    who = _acc_name(ctx, r, acc)

    async def job():
        try:
            s = ctx.crm.session(acc, pin_asker(ctx, chat, uid, lang, who))
            folder = await s.ensure_folder(PUSH_FOLDER)
            tid, kind = await _put(s, folder, name, p)
        except CrmError as exc:
            await ctx.bot.send_message(chat, L(f"⚠️ №{pid} CRM'ga qo'shilmadi: {exc}", f"⚠️ №{pid} не добавлен в CRM: {exc}"))
            return
        except Exception as exc:
            log.exception("CRM Push shabloni")
            await ctx.bot.send_message(chat, L(f"⚠️ №{pid} CRM'ga qo'shilmadi ({type(exc).__name__})",
                                               f"⚠️ №{pid} не добавлен в CRM ({type(exc).__name__})"))
            return
        if kind != p["kind"]:
            ctx.db.run("UPDATE crm_pushes SET kind=? WHERE id=?", (kind, pid))
        cp.set_tpl(pid, acc, tid)
        cp.set_current(pid)
        await ctx.bot.send_message(chat, L(f"✅ №{pid} «{name}» CRM'ga qo'shildi («{PUSH_FOLDER}» papkasi). Bu endi "
                                           "hozirgi Push.", f"✅ №{pid} «{name}» добавлен в CRM (папка «{PUSH_FOLDER}»). "
                                           "Теперь это текущий Пуш."))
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
    acc = cp.account()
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
        lines = [f"<b>{_push_label(r, p)}</b>",
                 r.L(f"Qo'shilgan: {datetime.fromtimestamp(p['created_ts'], ctx.tz):%d.%m.%Y %H:%M}",
                     f"Добавлен: {datetime.fromtimestamp(p['created_ts'], ctx.tz):%d.%m.%Y %H:%M}"),
                 r.L(f"Olgan: <b>{cp.got_count(p['id'])}</b> ta lid", f"Получили: <b>{cp.got_count(p['id'])}</b>"),
                 r.L("✅ CRM'da bor («PUSH» papkasi)", "✅ Есть в CRM (папка «PUSH»)") if has else
                 r.L("⚠️ Bu akkauntda shablon yo'q — yuborib bo'lmaydi", "⚠️ В этом аккаунте нет шаблона — не отправить")]
        rows = []
        if cur is None or cur["id"] != p["id"]:
            rows.append([(r.L("✅ Hozirgi qilish", "✅ Сделать текущим"), f"xl:{p['id']}:c")])
        else:
            lines.append(r.L("📣 Hozirgi Push — 🌅/☀️/🌙 shuni yuboradi", "📣 Текущий Пуш — 🌅/☀️/🌙 отправят его"))
        rows.append([(r.L("🗄 Ro'yxatdan olib tashlash", "🗄 Убрать из списка"), f"xl:{p['id']}:a")])
        rows.append(nav(r, "xl"))
        return ui.join(title("📚", r.L("PUSH", "ПУШ")), "", card(lines)), kb(*rows)
    cur = cp.current()
    items = cp.pushes()[:20]
    lines = [r.L("Har Push — raqam: bitta raqam bitta lidga ikki marta ketmaydi. 👥 — nechta lid olgan. Bosing — shu "
                 "Push hozirgi bo'ladi. Ro'yxatdan olib tashlansa ham CRM'dagi shablon o'chmaydi.",
                 "Каждый Пуш — номер: один номер одному лиду дважды не уйдёт. 👥 — сколько лидов получили. Нажмите — "
                 "этот Пуш станет текущим. Убранный из списка шаблон в CRM не удаляется.")]
    if not items:
        lines.append(r.L("Hali Push yo'q — «➕ Yangi Push».", "Пушей пока нет — «➕ Новый Пуш»."))
    rows = [[(("✅ " if cur is not None and cur["id"] == p["id"] else "") + f"№{p['id']} · {_kind(r, p['kind'])} · "
              f"{p['title'][:20]} · 👥 {cp.got_count(p['id'])}", f"xl:{p['id']}")] for p in items]
    rows.append([(r.L("➕ Yangi Push", "➕ Новый Пуш"), "xn")])
    rows.append(nav(r, "u"))
    return ui.join(title("📚", r.L("PUSH'LAR", "ПУШИ")), "", card(lines)), kb(*rows)


# ───────────────────────── 🧾 natija
@screen("xh", "full")
async def history(ctx, r: Req):
    rows = ctx.db.all("SELECT * FROM crm_runs ORDER BY id DESC LIMIT 10")
    lines = [_run_line(ctx, r, x) for x in rows] or [r.L("Hali Push bo'lmagan.", "Пуша ещё не было.")]
    return ui.join(title("🧾", r.L("PUSH NATIJASI", "РЕЗУЛЬТАТ ПУША")), "", card(["\n\n".join(lines)])), kb(nav(r, "u"))


# ───────────────────────── 📎 oddiy shablon (egasi, 2026-12-08): papka → pereslat → nom → tayyor. CRM'da «Мои» —
# faqat 📲 CRM akkaunti ko'radi. Nom yozilgach keyingisi kutiladi.
def _ask_media(ctx, r: Req, folder: str, label: str, note: str = ""):
    ui.ask(r, "xtpl", "xt", folder=folder, label=label)
    return ui.join(title("📎", r.L("SHABLON QO'SHISH", "ДОБАВИТЬ ШАБЛОН")), "", card(
        ([note, ""] if note else []) + [
            f"📁 <b>{h(label)}</b>",
            r.L("Yuboring yoki pereslat qiling: 🎤 ovozli, ⭕ кружок, 🎬 video, 🖼 rasm, fayl (20 MB gacha) yoki matn. "
                "Keyin nomini so'rayman — shablon shu nom bilan qo'shiladi.",
                "Пришлите или перешлите: 🎤 голосовое, ⭕ кружок, 🎬 видео, 🖼 фото, файл (до 20 МБ) или текст. "
                "Потом спрошу название — шаблон добавится с этим названием.")])), kb(
        [(r.L("📁 Boshqa papka", "📁 Другая папка"), "xt"), (r.L("✅ Tayyor", "✅ Готово"), "u")])


@screen("xt", "full")
async def tpl_home(ctx, r: Req):
    err = _ready(ctx, r)
    if err:
        return err
    a = r.args
    if a and a[0] == "n":
        ui.ask(r, "xfold", "xt")
        return ui.join(title("📎", r.L("YANGI PAPKA", "НОВАЯ ПАПКА")), "", card([
            r.L(f"Papka nomini yozing ({FOLDER_MAX} belgigacha). CRM'da bo'lmasa — bot ochadi.",
                f"Напишите название папки (до {FOLDER_MAX} символов). Если в CRM её нет — бот создаст.")])), \
            ui.cancel_kb(r, "xt")
    if len(a) >= 2 and a[0] == "f":
        names = TFOLD.get(r.uid) or []
        i = int(a[1]) if a[1].isdigit() else -1
        if not 0 <= i < len(names):
            return r.L("⚠️ Ro'yxat eskirgan — qaytadan oching", "⚠️ Список устарел — откройте заново")
        return _ask_media(ctx, r, *names[i])
    lines = [r.L("Oddiy shablon (Push emas) — xodim chatda ishlatadigan. CRM'da «Мои»: faqat CRM akkaunti ko'radi.",
                 "Обычный шаблон (не Пуш) — для работы в чате. В CRM «Мои»: видит только аккаунт CRM."),
             r.L("1) Papkani tanlang yoki yangisini yozing.\n2) Video, ovoz, кружок, rasm yoki matn yuboring "
                 "(pereslat ham bo'ladi).\n3) Nomini yozing — tayyor.",
                 "1) Выберите папку или напишите новую.\n2) Пришлите видео, голосовое, кружок, фото или текст "
                 "(можно переслать).\n3) Напишите название — готово.")]
    folders: list[tuple[str, str]] = []
    tok = NO_PIN.set(True)                               # ekran PIN kutib qolmasin — kerak bo'lsa ⚙️ → 🔐 da
    try:
        for f in await asyncio.wait_for(ctx.crm.session(ctx.crm_pusher.account()).folders(), PREVIEW_WAIT):
            key = f.get("name") or ""
            if f.get("team") or key.upper() == PUSH_FOLDER or any(key == k for k, _l in folders):
                continue
            folders.append((key, f.get("label") or key or "Шаблоны"))
    except (CrmError, asyncio.TimeoutError) as exc:
        lines.append("⚠️ " + (h(exc) if isinstance(exc, CrmError) else r.L("CRM javob bermadi", "CRM не ответил"))
                     + " — " + r.L("⚙️ Sozlamalar → «🔐 Kirishni tekshirish»", "⚙️ Настройки → «🔐 Проверить вход»"))
    finally:
        NO_PIN.reset(tok)
    if not any(k == "" for k, _l in folders):
        folders.insert(0, ("", "Шаблоны"))
    TFOLD[r.uid] = folders
    rows = ui.grid([("📁 " + label[:28], f"xt:f:{i}") for i, (_k, label) in enumerate(folders)])
    rows.append([(r.L("✏️ Yangi papka", "✏️ Новая папка"), "xt:n")])
    rows.append(nav(r, "u"))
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
    acc = ctx.crm_pusher.account()
    chat, lang, uid = r.chat_id, r.lang, r.uid
    who = _acc_name(ctx, r, acc)
    L = (lambda uz, ru: ru if lang == "ru" else uz)

    async def job():
        async with _TLOCK:
            try:
                s = ctx.crm.session(acc, pin_asker(ctx, chat, uid, lang, who))
                await _put(s, await s.ensure_folder(folder), name, p)
                text = L(f"✅ «{name}» → 📁 {label} — CRM'ga qo'shildi.", f"✅ «{name}» → 📁 {label} — добавлен в CRM.")
            except CrmError as exc:
                text = L(f"⚠️ «{name}» CRM'ga qo'shilmadi: {exc}", f"⚠️ «{name}» не добавлен в CRM: {exc}")
            except Exception as exc:
                log.exception("CRM oddiy shablon")
                text = L(f"⚠️ «{name}» CRM'ga qo'shilmadi ({type(exc).__name__})",
                         f"⚠️ «{name}» не добавлен в CRM ({type(exc).__name__})")
        await ctx.bot.send_message(chat, text)
    ui.bg(job())
    return _ask_media(ctx, r, folder, label, r.L(f"⏳ «{h(name)}» qo'shilmoqda — tayyor bo'lsa xabar keladi. Keyingisini "
                                                 "yuboring.", f"⏳ «{h(name)}» добавляется — придёт сообщение. "
                                                 "Присылайте следующий."))
