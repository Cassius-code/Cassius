"""▶️ Start (egasi, 2026-12-22: «ertalab turib "matnni tashlab smenani boshla" desam — CRM'ga kirib javob
kutayotganlarni yopib chiqsa; CRM'da javob berish vaqti uzog'i bilan 20 daqiqa»; «"Ishni boshlash" emas — "Start"
turgan bo'lsin; matn tashlab qo'yilgan bo'lsa — shuni yuboradi, yo'q bo'lsa — matn so'raydi yoki shablon. Bor bo'lsa —
boshlayveradi, yo'q bo'lsa — so'raydi»).

▶️ Start bosilsa: CRM'da smena boshlanadi (pauzada bo'lsa — davom etadi), keyin javob kutayotgan hamma lidga (CRM «Ждут ответа»
yoki o'qilmagani bor) egasining javobi ketadi — matni (🎲 variantlar ham) yoki CRM'dagi shabloni. FD'dagi va bugun
RD'ga o'tgan yangi lidga — yo'q. Bot chatlarni ochmaydi, faqat belgi va sonlarga qaraydi. Yuborish — 📱 APK eshigidagi
ish bilan bir xil (⏰ Rejalar'da ko'rinadi, natija — 👌 bilan o'chadigan qisqa xabar).

Javob saqlanadi: matn — shifrlangan, shablon — faqat raqami va turi (nomi saqlanmaydi). ✏️ — javobni almashtirish."""
from __future__ import annotations

import asyncio
import logging

from . import ui
from . import variants as V
from .crm import NO_PIN, CrmError, seal_text, unseal_text
from .crm_push import MARKS
from .door import MAX_LIMIT, Fail
from .panel_crm import (CRM_FIX, KIND_ICON, PREVIEW_WAIT, TPL_PAGE, _acc_name, _crm_err, _ready, all_sections,
                        pin_asker, sec_label)
from .ui import Req, card, h, kb, nav, on_input, screen, title

log = logging.getLogger(__name__)

PEND: dict[int, dict] = {}                 # egasi -> {"text": …} yoki {"tpl": katalog qatori} — faqat xotirada
PICK: dict[int, list] = {}                 # egasi -> shablon bo'limlari (tanlash paytida)
SHIFT_WAIT = 200                           # smena tugmasi: PIN so'ralsa — egasi yozguncha (3 daqiqa) kutiladi
NOW_UZ = {"on": ("▶️ ishda — o'zgarmaydi", "▶️ на смене — без изменений"),
          "paused": ("⏸ pauzada → ▶️ davom etadi", "⏸ на паузе → ▶️ продолжится"),
          "off": ("⏹ boshlanmagan → ▶️ boshlanadi", "⏹ не начата → ▶️ начнётся"),
          "": ("▶️ boshlanadi (pauzada bo'lsa — davom etadi)", "▶️ начнётся (если на паузе — продолжится)")}


def _key(uid: int, what: str) -> str:
    return f"work_{what}:{uid}"


def _last_text(ctx, uid: int) -> str:
    return unseal_text(ctx.db.get(_key(uid, "text")) or "")


def _saved(ctx, uid: int) -> dict | None:
    """Saqlangan Start javobi: {"text": …} yoki {"tpl": {"id", "kind", "title": ""}} (nomi — saqlanmaydi)."""
    raw = (ctx.db.get(_key(uid, "tpl")) or "").strip()
    if raw:
        tid, _s, kind = raw.partition(":")
        return {"tpl": {"id": tid, "kind": kind or "text", "title": ""}}
    t = _last_text(ctx, uid)
    return {"text": t} if t else None


def start_row(ctx, r: Req) -> list:
    """📣 dagi qator: ▶️ Start (+ ✏️ javobni almashtirish — javob saqlangan bo'lsa)."""
    row = [(r.L("▶️ Start — javob kutayotganlarga", "▶️ Старт — ждущим ответа"), "xw")]
    if _saved(ctx, r.uid) is not None:
        row = [(r.L("▶️ Start", "▶️ Старт"), "xw"), (r.L("✏️ Start javobi", "✏️ Ответ для Старта"), "xw:e")]
    return row


def _head(r: Req) -> str:
    return title("▶️", "START", r.L("smena + javob kutayotganlarga javob", "смена + ответ ждущим ответа"))


@screen("xw", "full")
async def work(ctx, r: Req):
    a = r.args
    if a and a[0] == "c":
        return await _card(ctx, r)
    if a and a[0] == "go":
        return await _go(ctx, r)
    if a and a[0] == "last":                               # ↩️ oxirgi matn
        t = _last_text(ctx, r.uid)
        if t:
            PEND[r.uid] = {"text": t}
            ui.WAIT.pop(r.uid, None)
            return await _go(ctx, r)
    if not a:                                              # ▶️ Start: javob bor — darhol boshlanadi
        w = _saved(ctx, r.uid)
        if w is not None:
            err = _ready(ctx, r)
            if err:
                return err
            PEND[r.uid] = w
            ui.WAIT.pop(r.uid, None)
            return await _go(ctx, r)
    if a and a[0] == "now":
        w = _saved(ctx, r.uid)
        if w is not None:
            PEND[r.uid] = w
            ui.WAIT.pop(r.uid, None)
            return await _go(ctx, r)
    if a and a[0] == "p":
        return await _folders(ctx, r)
    if a and a[0] == "pf" and len(a) >= 2:
        return await _items(ctx, r, _int(a[1]), _int(a[2]) if len(a) >= 3 else 0)
    if a and a[0] == "pt" and len(a) >= 2:
        return await _picked(ctx, r, _int(a[1]))
    err = _ready(ctx, r)
    if err:
        return err
    ui.ask(r, "xwt", "m")
    lines = [r.L("▶️ Start bosilsa:", "По ▶️ Старт:"),
             r.L("1) CRM'da smena boshlanadi (pauzada bo'lsangiz — davom etadi);",
                 "1) в CRM начнётся смена (если на паузе — продолжится);"),
             r.L("2) javob kutayotgan hamma lidga javobingiz ketadi. FD'dagi va bugun kelgan yangi lidga — yo'q.",
                 "2) всем лидам, которые ждут ответа, уйдёт ваш ответ. Лидам в FD и новым сегодняшним — нет."),
             "",
             r.L("<b>Javobni yozing</b> — qanday yozsangiz, aynan shunday ketadi (🎲 <code>1) 2) 3)</code> yoki "
                 "<code>---</code> bilan bir nechta matn — har lidga tasodifiy biri). Yoki 📎 shablon tanlang.",
                 "<b>Напишите ответ</b> — уйдёт ровно как написан (🎲 несколько текстов через <code>1) 2) 3)</code> или "
                 "<code>---</code> — каждому случайный). Или выберите 📎 шаблон."),
             r.L("<i>Bot javobni eslab qoladi: keyingi safar ▶️ Start darhol boshlaydi. Almashtirish — ✏️ Start javobi.</i>",
                 "<i>Бот запомнит ответ: в следующий раз ▶️ Старт начнёт сразу. Сменить — ✏️ Ответ для Старта.</i>")]
    w = _saved(ctx, r.uid)
    rows = []
    if w is not None:
        lines += ["", r.L("Hozirgi javob:", "Сейчас ответ:") + " " + _what(r, w)]
        rows.append([(r.L("▶️ Shu javob bilan boshlash", "▶️ Начать с этим ответом"), "xw:now")])
    rows.append([(r.L("📎 Shablon tanlash", "📎 Выбрать шаблон"), "xw:p")])
    rows.append([(r.L("✖️ Bekor qilish", "✖️ Отмена"), "m")])
    return ui.join(_head(r), "", card(lines)), kb(*rows)


@on_input("xwt", "full")
async def got_text(ctx, r: Req):
    text = (r.text or "").strip()
    if not text or not V.build(text):
        return r.L("⚠️ Matn bo'sh — javobni yozing", "⚠️ Текст пустой — напишите ответ")
    ui.WAIT.pop(r.uid, None)
    PEND[r.uid] = {"text": text}
    return await _go(ctx, r)


def _int(x) -> int:
    try:
        return int(x)
    except (TypeError, ValueError):
        return -1


def _short(t: str, n: int = 70) -> str:
    t = " ".join((t or "").split())
    return t if len(t) <= n else t[:n - 1] + "…"


def _what(r: Req, w: dict) -> str:
    if "tpl" in w:
        t = w["tpl"]
        return f"📎 {KIND_ICON.get(t['kind'], '📄')} " + (f"«{h(t['title'])}»" if t.get("title") else
                                                          r.L("CRM shabloni", "шаблон CRM"))
    n = len(V.build(w["text"]))
    return f"✏️ <i>«{h(_short(w['text']))}»</i>" + (r.L(f" · 🎲 {n} xil — har lidga tasodifiy biri",
                                                         f" · 🎲 {n} вариантов — каждому случайный") if n > 1 else "")


def _body(ctx, w: dict) -> dict:
    """Javob kutayotganlar — faqat ⚙️ Push sozlamalaridagi 🏷 statuslarda (belgilanmagan bo'lsa — hammasi); Хайрол,
    Клоун, Мариновка statusiga hech qachon (egasi, 2026-12-22)."""
    sts = [v for v in ctx.crm_pusher.statuses() if v not in MARKS]
    who = {"lists": ["waiting"] + [f"status:{v}" for v in sts]}
    if "tpl" in w:
        return {"action": "template", "template_id": w["tpl"]["id"], "who": who, "limit": MAX_LIMIT}
    return {"action": "text", "text": w["text"], "who": who, "limit": MAX_LIMIT}     # hammasiga


async def _card(ctx, r: Req):
    """Karta: smena qanday bo'ladi, nima ketadi, hozir nechta lid javob kutyapti (CRM ko'rsatsa)."""
    w = PEND.get(r.uid)
    if w is None:
        r.args = []
        return await work(ctx, r)
    ui.view(r, "xw:c")
    acc = ctx.crm_pusher.account()
    tok = NO_PIN.set(True)                                 # karta PIN kutib qolmasin
    state, count = "", None
    try:
        state = await asyncio.wait_for(ctx.crm.session(acc).shift(), PREVIEW_WAIT)
        if state == "on":                                  # smena ochiq — CRM ro'yxatni beradi
            plan = await asyncio.wait_for(ctx.door.plan(r.uid, "bot", _body(ctx, w)), PREVIEW_WAIT)
            count = plan["card"]["count"]
            ctx.door.plans.pop(plan["plan_id"], None)
    except Exception as exc:                               # noqa: BLE001 — karta baribir ko'rsatiladi
        log.info("▶️ karta: %s", type(exc).__name__)
    finally:
        NO_PIN.reset(tok)
    lines = [f"1) {r.L('CRM smenasi', 'Смена в CRM')}: <b>{r.L(*NOW_UZ.get(state, NOW_UZ['']))}</b>",
             f"2) {r.L('Javob kutayotganlarga', 'Ждущим ответа')}: {_what(r, w)}"]
    if count is not None:
        lines.append(r.L(f"   Hozir javob kutyapti: <b>{count}</b> ta lid", f"   Сейчас ждут ответа: <b>{count}</b>"))
    else:
        lines.append(r.L("   Nechta lid ekani — smena boshlangach aniqlanadi.",
                         "   Сколько лидов — станет ясно, когда начнётся смена."))
    lines += [r.L("   FD'dagi va bugun RD'ga o'tgan yangi lidga — yo'q. Orada siz javob bergan lidga — yo'q.",
                  "   Лидам в FD и новым, сегодня переведённым в RD, — нет. Кому вы уже ответили — нет."),
              "", r.L("<i>Natija — qisqa xabar bilan (👌 bosilsa o'chadi).</i>",
                      "<i>Итог — коротким сообщением (👌 — удалить).</i>")]
    return ui.join(_head(r), "", card(lines)), kb(
        [(r.L("✅ Boshlash", "✅ Начать"), "xw:go")],
        [(r.L("✏️ Boshqa javob", "✏️ Другой ответ"), "xw"), (r.L("✖️ Bekor qilish", "✖️ Отмена"), "m")])


async def _go(ctx, r: Req):
    """✅: smena (CRM tugmasi bilan bir xil) → javob kutayotganlarga yuborish ishi (hozir)."""
    w = PEND.pop(r.uid, None)
    if w is None:
        r.args = []
        return await work(ctx, r)
    if "text" in w:                                        # keyingi safar — ▶️ Start darhol
        ctx.db.set(_key(r.uid, "text"), seal_text(w["text"]))
        ctx.db.set(_key(r.uid, "tpl"), "")
    else:                                                  # shablon — faqat raqami va turi
        ctx.db.set(_key(r.uid, "tpl"), f"{w['tpl']['id']}:{w['tpl'].get('kind') or ''}")
    cp = ctx.crm_pusher
    acc = cp.account()
    sess = ctx.crm.session(acc, pin_asker(ctx, r.chat_id, r.uid, r.lang, _acc_name(ctx, r, acc)))
    fail = None
    try:
        state = await asyncio.wait_for(sess.shift(), SHIFT_WAIT)
        if state != "on":
            state = await asyncio.wait_for(sess.shift_act("resume" if state == "paused" else "start"), SHIFT_WAIT)
        if state != "on":
            fail = r.L("CRM smenani boshlamadi — CRM'ning o'zida «Начать смену» bosing",
                       "CRM не начал смену — нажмите «Начать смену» в самой CRM")
    except (CrmError, asyncio.TimeoutError, OSError) as exc:
        fail = _crm_err(r, exc)
    if fail is not None:
        PEND[r.uid] = w
        return ui.join(_head(r), "", card([f"⚠️ {fail}", r.L(*CRM_FIX)])), kb(
            [(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), "xw:go")], nav(r, "m"))
    try:
        plan = await asyncio.wait_for(ctx.door.plan(r.uid, "bot", _body(ctx, w)), SHIFT_WAIT)
    except Fail as exc:
        return ui.join(_head(r), "", card([r.L("▶️ Smena boshlandi.", "▶️ Смена начата."), f"⚠️ {h(exc.message)}"])), \
            kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), "xw")], nav(r, "m"))
    except (CrmError, asyncio.TimeoutError) as exc:
        return ui.join(_head(r), "", card([r.L("▶️ Smena boshlandi.", "▶️ Смена начата."), f"⚠️ {_crm_err(r, exc)}"])), \
            kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), "xw")], nav(r, "m"))
    n = plan["card"]["count"]
    if n:
        ctx.door.confirm(r.uid, "bot", plan["plan_id"])
        msg = r.L(f"▶️ Smena boshlandi · 💬 {n} ta lidga javob ketyapti", f"▶️ Смена начата · 💬 ответ уходит {n} лидам")
    else:
        ctx.door.plans.pop(plan["plan_id"], None)
        msg = r.L("▶️ Smena boshlandi · 💬 hozir javob kutayotgan lid yo'q", "▶️ Смена начата · 💬 сейчас никто не ждёт ответа")
    await ui.toast(ctx.bot, r.chat_id, msg)
    from .panel import main_menu                           # ▶️ Start — bosh menyuda (egasi, 2026-12-22)
    ui.view(r, "m")
    r.args = []
    return await main_menu(ctx, r)


# ───────────────────────── 📎 shablon (CRM'dagi hamma shablon — ⏱ Avto-dojim'dagi kabi bo'limlar)
async def _folders(ctx, r: Req):
    ui.WAIT.pop(r.uid, None)
    try:
        secs = [x for x in await all_sections(ctx) if x[2]]
    except Exception as exc:                               # noqa: BLE001
        return ui.join(_head(r), "", card([_crm_err(r, exc), r.L(*CRM_FIX)])), \
            kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), "xw:p")], nav(r, "xw"))
    PICK[r.uid] = secs
    ui.view(r, "xw:p")
    rows = ui.grid([(f"{sec_label(r, k, n)[:26]} · {len(items)}", f"xw:pf:{i}") for i, (k, n, items) in enumerate(secs)])
    rows.append([(r.L("‹ Orqaga", "‹ Назад"), "xw")])
    return ui.join(_head(r), "", card([r.L("Qaysi shablon ketsin? Bo'limni tanlang.", "Какой шаблон отправить? "
                                           "Выберите раздел.") if secs else
                                       r.L("CRM'da shablon topilmadi.", "В CRM нет шаблонов.")])), kb(*rows)


async def _items(ctx, r: Req, i: int, page: int):
    secs = PICK.get(r.uid)
    if not secs or not 0 <= i < len(secs):
        return await _folders(ctx, r)
    k, n, items = secs[i]
    pages = max(1, -(-len(items) // TPL_PAGE))
    page = min(max(0, page), pages - 1)
    rows = [[(KIND_ICON.get(t["kind"], "📄") + " " + (t["title"][:30] or "—"), f"xw:pt:{i * 10000 + j}")]
            for j, t in enumerate(items) if j // TPL_PAGE == page]
    if pages > 1:
        rows.append(([("◀", f"xw:pf:{i}:{page - 1}")] if page else []) + [(f"{page + 1}/{pages}", f"xw:pf:{i}:{page}")]
                    + ([("▶", f"xw:pf:{i}:{page + 1}")] if page < pages - 1 else []))
    rows.append([(r.L("‹ Bo'limlar", "‹ Разделы"), "xw:p")])
    return ui.join(_head(r), "", card([sec_label(r, k, n)])), kb(*rows)


async def _picked(ctx, r: Req, code: int):
    secs = PICK.get(r.uid)
    i, j = divmod(code, 10000) if code >= 0 else (-1, -1)
    if not secs or not 0 <= i < len(secs) or not 0 <= j < len(secs[i][2]):
        return await _folders(ctx, r)
    PICK.pop(r.uid, None)
    t = secs[i][2][j]
    PEND[r.uid] = {"tpl": {"id": t["id"], "kind": t.get("kind") or "", "title": t.get("title") or ""}}
    return await _go(ctx, r)
