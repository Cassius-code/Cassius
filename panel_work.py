"""▶️ Start (egasi, 2026-12-22: «ertalab turib "matnni tashlab smenani boshla" desam — CRM'ga kirib javob
kutayotganlarni yopib chiqsa; CRM'da javob berish vaqti uzog'i bilan 20 daqiqa»; 2026-12-25: «Start bosilganda matn
so'rasin, matn yuborgach "shuncha lidga ketadi, rozimisiz?" degan yozuv chiqsin — adashib bosib yuboribman, 5 tasiga
"ofisga keldim" deb ketibdi soat 2 da. Matnni yuborib bo'lgach o'chirib yuborsin, eslab qolmasin, har safar yangisini
so'rasin va ehtiyot rejimida yuborsin»).

▶️ Start bosilsa: javob so'raladi — matn (🎲 variantlar ham) yoki CRM'dagi 📎 shablon. Hech narsa saqlanmaydi.
Javob yozilgach: CRM'da smena boshlanadi (pauzada bo'lsa — davom etadi) va «N ta lidga ketadi — rozimisiz?» kartasi
chiqadi. Faqat ✅ bosilsa — javob kutayotgan lidlarga (⚙️ Push 🏷 statuslaridagi; FD'dagi, bugun RD'ga o'tgan yangi va
Хайрол/Клоун/Мариновка statusidagiga — yo'q) 🐢 ehtiyot tezlikda (har lidga 3–5 soniya) ketadi. ✖️ yoki 10 daqiqa
bosilmasa — hech narsa ketmaydi. Ish tugagach matn bazadan ham o'chiriladi. Bot chatlarni ochmaydi, faqat belgi va
sonlarga qaraydi. Yuborish — 📱 APK eshigidagi ish bilan bir xil (⏰ Rejalar'da ko'rinadi, natija — 👌 bilan o'chadigan
qisqa xabar)."""
from __future__ import annotations

import asyncio
import logging

from . import ui
from . import variants as V
from .crm import CrmError
from .crm_push import MARKS
from .door import MAX_LIMIT, Fail
from .panel_crm import (CRM_FIX, KIND_ICON, TPL_PAGE, _acc_name, _crm_err, _ready, all_sections, pin_asker,
                        sec_label)
from .ui import Req, card, h, kb, nav, on_input, screen, title

log = logging.getLogger(__name__)

PEND: dict[int, dict] = {}                 # egasi -> {"text": …} yoki {"tpl": katalog qatori} — faqat xotirada
CONF: dict[int, dict] = {}                 # egasi -> {"plan", "n"} — «rozimisiz?» kartasi (xotirada)
PICK: dict[int, list] = {}                 # egasi -> shablon bo'limlari (tanlash paytida)
SHIFT_WAIT = 200                           # smena tugmasi: PIN so'ralsa — egasi yozguncha (3 daqiqa) kutiladi
SPEED = "slow"                             # 🐢 ehtiyot: har lidga 3–5 soniya (egasi, 2026-12-25)
STATE_UZ = {"on": ("▶️ ishda edi — o'zgarmadi", "▶️ уже на смене — без изменений"),
            "paused": ("⏸ pauzada edi → ▶️ davom etdi", "⏸ была пауза → ▶️ продолжена"),
            "off": ("▶️ boshlandi", "▶️ начата")}
_WIPED: set = set()                        # eski saqlangan Start javobi o'chirildi (bir marta)


def _wipe(ctx) -> None:
    """Ilgari ▶️ Start javobi eslab qolinardi — endi yo'q: qolgani bir marta o'chiriladi."""
    if id(ctx.db) in _WIPED:
        return
    _WIPED.add(id(ctx.db))
    ctx.db.run("DELETE FROM settings WHERE key LIKE 'work_text:%' OR key LIKE 'work_tpl:%'")
    cache = getattr(ctx.db, "_cache", None)
    if isinstance(cache, dict):
        for k in [k for k in cache if k.startswith(("work_text:", "work_tpl:"))]:
            cache.pop(k, None)


def start_row(ctx, r: Req) -> list:
    """Bosh menyudagi qator: ▶️ Start."""
    return [(r.L("▶️ Start — javob kutayotganlarga", "▶️ Старт — ждущим ответа"), "xw")]


def _head(r: Req) -> str:
    return title("▶️", "START", r.L("smena + javob kutayotganlarga javob", "смена + ответ ждущим ответа"))


def _forget(ctx, uid: int) -> None:
    """Yozilgan javob va «rozimisiz?» kartasi — unutiladi (✅ dan keyin, ✖️ da, yangi ▶️ Start'da)."""
    PEND.pop(uid, None)
    c = CONF.pop(uid, None)
    if c is not None:
        ctx.door.plans.pop(c["plan"], None)


@screen("xw", "full")
async def work(ctx, r: Req):
    _wipe(ctx)
    a = r.args
    if a and a[0] == "ok":
        return await _send(ctx, r)
    if a and a[0] == "no":
        return await _cancel(ctx, r)
    if a and a[0] == "go":                                 # 🔄 qayta urinish (yozilgan javob bilan)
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
    _forget(ctx, r.uid)                                    # har safar — yangi javob
    ui.ask(r, "xwt", "m")
    lines = [r.L("▶️ Start bosilsa:", "По ▶️ Старт:"),
             r.L("1) CRM'da smena boshlanadi (pauzada bo'lsangiz — davom etadi);",
                 "1) в CRM начнётся смена (если на паузе — продолжится);"),
             r.L("2) bot nechta lid javob kutayotganini aytadi va «rozimisiz?» deb so'raydi — ✅ bosmaguningizcha "
                 "hech kimga hech narsa ketmaydi.",
                 "2) бот скажет, сколько лидов ждут ответа, и спросит «согласны?» — пока не нажмёте ✅, никому "
                 "ничего не уйдёт."),
             "",
             r.L("<b>Javobni yozing</b> — qanday yozsangiz, aynan shunday ketadi (🎲 <code>1) 2) 3)</code> yoki "
                 "<code>---</code> bilan bir nechta matn — har lidga tasodifiy biri). Yoki 📎 shablon tanlang.",
                 "<b>Напишите ответ</b> — уйдёт ровно как написан (🎲 несколько текстов через <code>1) 2) 3)</code> или "
                 "<code>---</code> — каждому случайный). Или выберите 📎 шаблон."),
             r.L("<i>Bot javobni eslab qolmaydi: yuborilgach o'chiriladi, keyingi safar yana so'raydi.</i>",
                 "<i>Бот не запоминает ответ: после отправки он удаляется, в следующий раз бот спросит снова.</i>")]
    return ui.join(_head(r), "", card(lines)), kb(
        [(r.L("📎 Shablon tanlash", "📎 Выбрать шаблон"), "xw:p")],
        [(r.L("✖️ Bekor qilish", "✖️ Отмена"), "m")])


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


def _what(r: Req, w: dict, n: int = 70) -> str:
    if "tpl" in w:
        t = w["tpl"]
        return f"📎 {KIND_ICON.get(t['kind'], '📄')} " + (f"«{h(t['title'])}»" if t.get("title") else
                                                          r.L("CRM shabloni", "шаблон CRM"))
    k = len(V.build(w["text"]))
    return f"✏️ <i>«{h(_short(w['text'], n))}»</i>" + (r.L(f" · 🎲 {k} xil — har lidga tasodifiy biri",
                                                            f" · 🎲 {k} вариантов — каждому случайный") if k > 1 else "")


def _body(ctx, w: dict) -> dict:
    """Javob kutayotganlar — faqat ⚙️ Push sozlamalaridagi 🏷 statuslarda (belgilanmagan bo'lsa — hammasi); Хайрол,
    Клоун, Мариновка statusiga hech qachon (egasi, 2026-12-22). 🐢 ehtiyot tezlik, ish tugagach matn unutiladi."""
    sts = [v for v in ctx.crm_pusher.statuses() if v not in MARKS]
    who = {"lists": ["waiting"] + [f"status:{v}" for v in sts]}
    extra = {"who": who, "limit": MAX_LIMIT, "speed": SPEED, "forget": True}          # hammasiga
    if "tpl" in w:
        return {"action": "template", "template_id": w["tpl"]["id"], **extra}
    return {"action": "text", "text": w["text"], **extra}


async def _menu(ctx, r: Req, msg: str):
    await ui.toast(ctx.bot, r.chat_id, msg)
    from .panel import main_menu                           # ▶️ Start — bosh menyuda (egasi, 2026-12-22)
    ui.view(r, "m")
    r.args = []
    return await main_menu(ctx, r)


async def _go(ctx, r: Req):
    """Javob yozildi: smena (CRM tugmasi bilan bir xil) → nechta lid → «rozimisiz?» kartasi. Hali hech narsa ketmaydi."""
    w = PEND.get(r.uid)
    if w is None:
        r.args = []
        return await work(ctx, r)
    cp = ctx.crm_pusher
    acc = cp.account()
    sess = ctx.crm.session(acc, pin_asker(ctx, r.chat_id, r.uid, r.lang, _acc_name(ctx, r, acc)))
    fail, was = None, ""
    try:
        was = state = await asyncio.wait_for(sess.shift(), SHIFT_WAIT)
        if state != "on":
            state = await asyncio.wait_for(sess.shift_act("resume" if state == "paused" else "start"), SHIFT_WAIT)
        if state != "on":
            fail = r.L("CRM smenani boshlamadi — CRM'ning o'zida «Начать смену» bosing",
                       "CRM не начал смену — нажмите «Начать смену» в самой CRM")
    except (CrmError, asyncio.TimeoutError, OSError) as exc:
        fail = _crm_err(r, exc)
    retry = kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), "xw:go")], [(r.L("✖️ Bekor qilish", "✖️ Отмена"), "xw:no")])
    if fail is not None:
        return ui.join(_head(r), "", card([f"⚠️ {fail}", r.L(*CRM_FIX)])), retry
    done = r.L("▶️ Smena boshlandi.", "▶️ Смена начата.")
    try:
        plan = await asyncio.wait_for(ctx.door.plan(r.uid, "bot", _body(ctx, w)), SHIFT_WAIT)
    except Fail as exc:
        return ui.join(_head(r), "", card([done, f"⚠️ {h(exc.message)}"])), retry
    except (CrmError, asyncio.TimeoutError) as exc:
        return ui.join(_head(r), "", card([done, f"⚠️ {_crm_err(r, exc)}"])), retry
    n = plan["card"]["count"]
    if not n:
        ctx.door.plans.pop(plan["plan_id"], None)
        _forget(ctx, r.uid)
        return await _menu(ctx, r, r.L("▶️ Smena ishda · 💬 hozir javob kutayotgan lid yo'q — hech narsa ketmadi",
                                       "▶️ Смена идёт · 💬 сейчас никто не ждёт ответа — ничего не отправлено"))
    old = CONF.pop(r.uid, None)
    if old is not None:
        ctx.door.plans.pop(old["plan"], None)
    CONF[r.uid] = {"plan": plan["plan_id"], "n": n}                   # javob matni bu yerda saqlanmaydi
    PEND.pop(r.uid, None)
    ui.view(r, "xw:c")
    lines = [f"1) {r.L('CRM smenasi', 'Смена в CRM')}: <b>{r.L(*STATE_UZ.get(was, STATE_UZ['off']))}</b>",
             f"2) {r.L('Javob kutyapti', 'Ждут ответа')}: <b>{n}</b> {r.L('ta lid', 'лид(ов)')}",
             f"3) {r.L('Ketadi', 'Уйдёт')}: {_what(r, w, 300)}",
             r.L("🐢 Ehtiyot rejimi — har lidga 3–5 soniyada bittadan.",
                 "🐢 Осторожный режим — по одному лиду каждые 3–5 секунд."),
             r.L("FD'dagi, bugun RD'ga o'tgan yangi va Хайрол/Клоун/Мариновка statusidagi lidlarga — yo'q.",
                 "Лидам в FD, новым сегодняшним в RD и со статусом Хайрол/Клоун/Мариновка — нет."),
             "",
             r.L(f"<b>{n} ta lidga ketadi. Rozimisiz?</b>", f"<b>Уйдёт {n} лидам. Согласны?</b>"),
             r.L("<i>10 daqiqa ichida ✅ bosilmasa — hech narsa ketmaydi.</i>",
                 "<i>Если не нажать ✅ за 10 минут — ничего не уйдёт.</i>")]
    return ui.join(_head(r), "", card(lines)), kb(
        [(r.L(f"✅ Ha, {n} ta lidga yuborish", f"✅ Да, отправить {n} лидам"), "xw:ok")],
        [(r.L("✖️ Yo'q, yubormaslik", "✖️ Нет, не отправлять"), "xw:no")])


async def _send(ctx, r: Req):
    """✅ Ha: ish boshlanadi (🐢 ehtiyot). Javob xotiradan o'chadi; bazadagi nusxasi ish tugagach o'chiriladi."""
    c = CONF.pop(r.uid, None)
    PEND.pop(r.uid, None)
    if c is None:
        return await _menu(ctx, r, r.L("⏳ Karta eskirdi — hech narsa ketmadi. ▶️ Start'ni qaytadan bosing",
                                       "⏳ Карточка устарела — ничего не ушло. Нажмите ▶️ Старт заново"))
    try:
        ctx.door.confirm(r.uid, "bot", c["plan"])
    except Fail as exc:
        return await _menu(ctx, r, f"⚠️ {exc.message} — " + r.L("hech narsa ketmadi", "ничего не ушло"))
    n = c["n"]
    return await _menu(ctx, r, r.L(f"💬 {n} ta lidga javob ketyapti · 🐢 ehtiyot", f"💬 ответ уходит {n} лидам · 🐢 осторожно"))


async def _cancel(ctx, r: Req):
    """✖️ Yo'q: hech narsa ketmaydi, yozilgan javob unutiladi (smena — o'zgarmaydi)."""
    _forget(ctx, r.uid)
    ui.WAIT.pop(r.uid, None)
    return await _menu(ctx, r, r.L("✖️ Yuborilmadi — javob o'chirildi", "✖️ Не отправлено — ответ удалён"))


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
