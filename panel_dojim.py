"""⏱ Avto-dojim paneli (egasi, 2026-12-09) — bosh menyuda alohida bo'lim. Qoida: egasining matni → N daqiqa →
📎 shablon → javob bo'lmasa M daqiqa → matn. Yaratish — qadamma-qadam (matn → vaqt → shablon → 2-matn → vaqt), keyin
har qismini kartadan o'zgartirsa bo'ladi. Ishlashi — crm_dojim.py."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime

from . import ui
from .crm import NO_PIN
from .crm_dojim import FAST, FOLDER, MIN_TRIG, SLOW, hit, norm, parse_delay
from .panel_crm import (CRM_FIX, KIND_ICON, NAMES_WAIT, PREVIEW_WAIT, TNAME, TPL_PAGE, Brief, _acc_line, _crm_err,
                        _ready, _tpl_kind, all_sections, sec_label)
from .timeutil import day_start
from .ui import Req, card, h, kb, nav, on_input, screen, title

log = logging.getLogger("panel_dojim")

WIZ: dict[int, int] = {}                          # kim → yaratilayotgan qoida (qadamma-qadam)
PICK: dict[int, dict] = Brief(600)                # kim → shablon tanlash ro'yxati (tugmada — tartib raqami)
T2: dict[str, str] = Brief(60)                    # 2-matn shabloni → matni (bazada yo'q: CRM'dan, bir daqiqaga)
NAMES_TRY = [-1e9]
SOON = 20                                         # bosh menyu: nom unutilishiga shuncha qolganda — fonda yangilanadi
MENU_MAX = 5                                      # bosh menyuda shuncha qoida
_BG: list = [None]                                # fonda nom yangilash (bittadan ortiq emas)
Q1 = ((5, 10), (10, 20), (20, 40))
Q2 = (30, 60, 120)


def LOOP_ERR(r: Req) -> str:
    """Bot yuboradigan narsa egasining matnini o'z ichiga olsa — bot uni egasining matni deb o'ylab, qayta-qayta yuborishi
    mumkin."""
    return r.L("⚠️ Bu yerda sizning matningiz bo'lmasin — bot uni o'zingiz yozgan deb o'ylab, qayta yuborib qo'yadi. "
               "Boshqacha yozing yoki boshqasini tanlang.",
               "⚠️ Здесь не должно быть вашего текста — бот примет это за ваше сообщение и отправит заново. "
               "Напишите иначе или выберите другой.")


def _mins(r: Req, lo: int, hi: int | None = None) -> str:
    return (f"{lo}–{hi}" if hi is not None and hi != lo else f"{lo}") + " " + r.L("daq", "мин")


def _short(s: str, n: int = 32) -> str:
    s = " ".join((s or "").split())
    return h(s[:n] + "…") if len(s) > n else h(s)


async def _names(ctx, rules, force: bool = False, soon: bool = False) -> bool:
    """Shablon nomi va 2-matn bazada saqlanmaydi (egasi, 2026-12-09: «sen va server nomini ko'rmasin») — CRM'dan
    olinib, faqat xotirada turadi. soon — unutilishiga oz qolganlari ham (bosh menyu nom yo'qolib-chiqib turmasin).
    -> 2-matnlar CRM'dan olindimi."""
    need1 = any(x["tid"] and (x["tid"] not in TNAME or soon and TNAME.left(x["tid"]) < SOON) for x in rules)
    need2 = any(x["tid2"] and (x["tid2"] not in T2 or soon and T2.left(x["tid2"]) < SOON) for x in rules)
    if not (need1 or need2) or ctx.crm is None or not ctx.db.get("crm_bot") or ctx.crm.client_of(ctx.crm_pusher.account()) is None:
        return not need2
    if not force and time.monotonic() - NAMES_TRY[0] < (30 if soon else 60):   # CRM javob bermasa — ekran har safar kutmasin
        return False
    NAMES_TRY[0] = time.monotonic()
    if need1:
        try:
            await asyncio.wait_for(all_sections(ctx), NAMES_WAIT)   # nomlar TNAME'ga tushadi
        except Exception as exc:
            log.info("Avto-dojim: shablon nomlari olinmadi (%s)", type(exc).__name__)
    if not need2:
        return True
    tok = NO_PIN.set(True)
    try:
        for t in await asyncio.wait_for(ctx.crm.session(ctx.crm_pusher.account()).templates(FOLDER), NAMES_WAIT):
            T2[t["id"]] = t["ru"] or t["uz"]
        return True
    except Exception as exc:
        log.info("Avto-dojim: 2-matnlar olinmadi (%s)", type(exc).__name__)
        return False
    finally:
        NO_PIN.reset(tok)


def _tname(r: Req, x, n: int = 24) -> str:
    name = TNAME.get(x["tid"])
    return f"{KIND_ICON.get(x['tpl_kind'], '📄')} " + (f"«{_short(name, n)}»" if name else r.L("shablon", "шаблон"))


def _wait(r: Req, sec: int) -> str:
    return f"{sec // 60} {r.L('daq', 'мин')}" if sec >= 60 else f"{sec} {r.L('son', 'сек')}"


def _t2(r: Req, x, n: int = 24) -> str:
    t = T2.get(x["tid2"])
    return f"«{_short(t, n)}»" if t else r.L("matn", "текст")


def summary(r: Req, x) -> str:
    """«matn» → ⏱ 10–20 daq → 🎬 «shablon» → javob bo'lmasa ⏱ 60 daq → ✏️ «matn»"""
    out = f"«{_short(x['trig'])}» → ⏱ {_mins(r, x['d1_lo'], x['d1_hi'])} → "
    out += _tname(r, x) if x["tid"] else r.L("⚠️ shablon tanlanmagan", "⚠️ шаблон не выбран")
    if x["tid2"]:
        out += r.L(" → javob bo'lmasa ", " → нет ответа ") + f"⏱ {_mins(r, x['d2'])} → ✏️ {_t2(r, x)}"
    return out


def _state(ctx, r: Req, x) -> str:
    if x["off"]:
        return "⏸"
    return "✅" if ctx.dojim.ready(x, ctx.crm_pusher.account()) else "⚠️"


def _hm(ctx, ts: int) -> str:
    t = datetime.fromtimestamp(ts, ctx.tz)
    return f"{t:%H:%M}" if ts >= day_start(ctx.dojim.clock(), ctx.tz) else f"{t:%d.%m %H:%M}"


def _outcome(ctx, r: Req, p) -> str:
    """Oxirgi ko'rilgan matningizdan keyin nima bo'ldi / bo'ladi."""
    st = p["state"]
    if st == "wait1":
        return r.L(f"⏳ shablon {_hm(ctx, p['due1'])} da ketadi", f"⏳ шаблон уйдёт в {_hm(ctx, p['due1'])}")
    if st == "wait2":
        return r.L(f"✅ shablon ketdi · ⏳ matn {_hm(ctx, p['due2'])} da", f"✅ шаблон ушёл · ⏳ текст в {_hm(ctx, p['due2'])}")
    if st == "done":
        return r.L("✅ ketdi", "✅ отправлено")
    if st == "answered":
        return r.L("✅ shablon ketdi · 💬 javob yozildi", "✅ шаблон ушёл · 💬 ответили")
    if st == "failed":
        return r.L("✖️ yuborilmadi", "✖️ не отправлено") + (f" ({_short(p['why'], 60)})" if p["why"] else "")
    return "⏹ " + (_short(p["why"], 60) if p["why"] else r.L("to'xtatildi", "остановлено"))


async def menu_lines(ctx, r: Req) -> list[str]:
    """Bosh menyu (egasi, 2026-12-09: «shu kodi bilan nima ketishi ham ko'rinib tursin, bot xabarimni ko'rdimi yo'qmi
    bilmayapman»): har matningiz → nima ketadi, bugun nechta ko'rdi, oxirgisi bilan nima bo'ldi. Jonli yangilanadi."""
    dj = getattr(ctx, "dojim", None)
    if dj is None:
        return []
    rules = dj.rules()
    if not rules:
        return [r.L("⏱ Avto-dojim — qoida yo'q (⏱ Avto-dojim → ➕ Yangi qoida)",
                    "⏱ Авто-дожим — правил нет (⏱ Авто-дожим → ➕ Новое правило)")]
    acc = ctx.crm_pusher.account()
    shown = rules[:MENU_MAX]
    bg = _BG[0]
    if bg is None or bg.done():                           # nom yo'q yoki unutilay deb qolgan — fonda CRM'dan
        _BG[0] = bg = asyncio.create_task(_names(ctx, shown, soon=True))
    try:
        await asyncio.wait_for(asyncio.shield(bg), 2)     # menyu kutib qolmasin: ulgurmasa — keyingi yangilanishda
    except Exception:
        pass
    now = int(dj.clock())
    every = FAST if any(dj.ready(x, acc) for x in rules) else SLOW
    if ctx.crm is None or not ctx.db.get("crm_bot") or ctx.crm.client_of(acc) is None:
        head = r.L("⚠️ CRM ulanmagan — bot matningizni ko'rmaydi", "⚠️ CRM не подключена — бот не видит ваш текст")
    elif dj.last_error:
        head = f"⚠️ CRM: {_short(dj.last_error, 80)}"
    elif not dj.last_ok:
        head = r.L("⏳ hali tekshirmadi", "⏳ ещё не проверял")
    elif now - dj.last_ok > every * 2 + 60:
        head = r.L(f"⚠️ {_hm(ctx, dj.last_ok)} dan beri tekshirmadi", f"⚠️ не проверял с {_hm(ctx, dj.last_ok)}")
    else:
        head = r.L(f"🟢 har daqiqada tekshiradi · oxirgi tekshiruv {_hm(ctx, dj.last_ok)}",
                   f"🟢 проверяет каждую минуту · последняя проверка {_hm(ctx, dj.last_ok)}") if every == FAST else \
            r.L(f"🟢 tekshirdi {_hm(ctx, dj.last_ok)}", f"🟢 проверил {_hm(ctx, dj.last_ok)}")
    out = [f"⏱ {r.L('Avto-dojim', 'Авто-дожим')} — {head}"]
    today = day_start(now, ctx.tz)
    for n, x in enumerate(shown, 1):
        out.append(f"{n}. {_state(ctx, r, x)} {summary(r, x)}")
        if x["off"]:
            continue
        seen = ctx.db.scalar("SELECT COUNT(*) FROM dojim_chats WHERE acc_id=? AND rule_id=? AND t0>=?",
                             (acc, x["id"], today))
        last = ctx.db.one("SELECT * FROM dojim_chats WHERE acc_id=? AND rule_id=? ORDER BY t0 DESC LIMIT 1",
                          (acc, x["id"]))
        if not seen:
            out.append("    👁 " + r.L("bugun hali ko'rmadi", "сегодня ещё не видел"))
        else:
            out.append("    👁 " + r.L(f"bugun ko'rdi: <b>{seen}</b>", f"сегодня видел: <b>{seen}</b>")
                       + (f" · {r.L('oxirgi matningiz', 'ваш последний текст')} {_hm(ctx, last['t0'])} — "
                          f"{_outcome(ctx, r, last)}"
                          if last is not None else ""))
    if len(rules) > MENU_MAX:
        out.append(r.L(f"… yana {len(rules) - MENU_MAX} ta — ⏱ Avto-dojim", f"… ещё {len(rules) - MENU_MAX} — ⏱ Авто-дожим"))
    return out


@screen("xd", "full")
async def dojim_home(ctx, r: Req):
    a = r.args
    if a and a[0] == "n":
        err = _ready(ctx, r)
        if err:
            return err
        WIZ[r.uid] = 0
        return _ask_trig(r, 0)
    if len(a) >= 2 and a[0] == "r" and a[1].isdigit():
        return await _card(ctx, r, int(a[1]), a[2] if len(a) >= 3 else "")
    if len(a) >= 3 and a[0] == "pf" and a[1].isdigit() and a[2].isdigit():
        return await _pick_items(ctx, r, int(a[1]), int(a[2]), int(a[3]) if len(a) >= 4 and a[3].isdigit() else 0)
    if len(a) >= 3 and a[0] == "pt" and a[1].isdigit() and a[2].isdigit():
        return await _picked(ctx, r, int(a[1]), int(a[2]))
    if len(a) >= 3 and a[0] in ("q1", "q2") and a[1].isdigit():
        return await (delay1_in if a[0] == "q1" else delay2_in)(ctx, r, a[1], a[2])
    ui.view(r, "xd")
    WIZ.pop(r.uid, None)
    dj, acc = ctx.dojim, ctx.crm_pusher.account()
    rules = dj.rules()
    await _names(ctx, rules)
    head = title("⏱", r.L("AVTO-DOJIM", "АВТО-ДОЖИМ"), r.L("matningizdan keyin bot o'zi davom ettiradi",
                                                         "после вашего текста бот продолжит сам"))
    how = [r.L("1) Siz CRM'da lidga o'z matningizni yozasiz.", "1) Вы пишете лиду в CRM свой текст."),
           r.L("2) Bot N daqiqadan keyin tanlagan shabloningizni yuboradi.",
               "2) Через N минут бот отправляет выбранный шаблон."),
           r.L("3) Lid javob bermasa — M daqiqadan keyin yana matningiz ketadi.",
               "3) Не ответил — через M минут уходит ещё ваш текст."),
           r.L("Matningizdan keyin o'zingiz yana yozsangiz — bot shu lidga hech narsa yubormaydi.",
               "Если после вашего текста вы напишете ещё — бот этому лиду ничего не отправит."),
           r.L("<i>Bot faqat chatlar ro'yxatidagi oxirgi xabarni matningiz bilan solishtiradi — boshqa hech narsa "
               "o'qilmaydi va saqlanmaydi. FD'dagi lidga hech narsa ketmaydi.</i>",
               "<i>Бот только сравнивает последнее сообщение в списке чатов с вашим текстом — больше ничего не "
               "читается и не сохраняется. Лиду в FD ничего не уходит.</i>")]
    st = dj.stats(acc)
    status = []
    if dj.last_error:
        status += [f"⚠️ CRM: {h(dj.last_error)}", r.L(*CRM_FIX)]
    elif dj.last_ok:
        status.append(r.L("🟢 Ishlayapti", "🟢 Работает") + " · " + r.L("oxirgi tekshiruv", "последняя проверка")
                      + f" {datetime.fromtimestamp(dj.last_ok, ctx.tz):%H:%M}")
    status.append(r.L(f"⏳ Kutilmoqda: <b>{st['wait']}</b> lid · Bugun: shablon <b>{st['sent1']}</b>, matn "
                      f"<b>{st['sent2']}</b>, javob berdi <b>{st['answered']}</b>",
                      f"⏳ Ждут: <b>{st['wait']}</b> · Сегодня: шаблон <b>{st['sent1']}</b>, текст <b>{st['sent2']}</b>, "
                      f"ответили <b>{st['answered']}</b>"))
    if st["failed"]:
        status.append(r.L(f"✖️ Yuborilmadi: {st['failed']}", f"✖️ Не отправлено: {st['failed']}")
                      + (f" — {h(dj.last_fail(acc))}" if dj.last_fail(acc) else ""))
    status.append(f"📲 {_acc_line(ctx, r)}")
    lines = [f"{n}. {_state(ctx, r, x)} {summary(r, x)}" for n, x in enumerate(rules, 1)] or \
        [r.L("Hali qoida yo'q — «➕ Yangi qoida».", "Правил пока нет — «➕ Новое правило».")]
    rows = [[(f"{n}. {_state(ctx, r, x)} «{(' '.join(x['trig'].split()))[:26]}»", f"xd:r:{x['id']}")]
            for n, x in enumerate(rules, 1)]
    rows.append([(r.L("➕ Yangi qoida", "➕ Новое правило"), "xd:n")])
    rows.append(nav(r))
    return ui.join(head, "", card(how), card(status), card(lines)), kb(*rows)


# ───────────────────────── qoida kartasi
async def _card(ctx, r: Req, rid: int, act: str = "", note: str = ""):
    dj = ctx.dojim
    x = dj.rule(rid)
    if x is None:
        return r.L("⚠️ Qoida topilmadi", "⚠️ Правило не найдено")
    if act == "t":
        ctx.db.run("UPDATE dojim_rules SET off=? WHERE id=?", (0 if x["off"] else 1, rid))
        if not x["off"]:
            dj.stop_rule(rid, "qoida to'xtatildi")
        ui.view(r, f"xd:r:{rid}")
        x = dj.rule(rid)
    elif act == "m":
        return _ask_trig(r, rid)
    elif act == "d1":
        return _ask_d1(r, rid)
    elif act == "p":
        return await _pick_folders(ctx, r, rid)
    elif act == "m2":
        return _ask_t2(r, rid)
    elif act == "d2":
        return _ask_d2(r, rid)
    elif act in ("x2", "x2w"):                         # 2-qadam kerak emas
        await _drop_t2(ctx, x)
        ctx.db.run("UPDATE dojim_rules SET text2='', tid2='' WHERE id=?", (rid,))
        dj.db.run("UPDATE dojim_chats SET state='done', why='2-qadam olib tashlandi' WHERE rule_id=? AND state='wait2'",
                  (rid,))
        WIZ.pop(r.uid, None)
        ui.view(r, f"xd:r:{rid}")
        x = dj.rule(rid)
        note = r.L("✅ Qoida tayyor — endi ishlaydi.", "✅ Правило готово — работает.") if act == "x2w" else note
    elif act == "del":
        return ui.join(title("🗑", r.L("O'CHIRISH", "УДАЛЕНИЕ")), "", card([
            r.L(f"Qoida «{_short(x['trig'])}» o'chirilsinmi? Kutilayotgan lidlarga endi hech narsa ketmaydi.",
                f"Удалить правило «{_short(x['trig'])}»? Ждущим лидам больше ничего не уйдёт.")])), \
            kb([(r.L("🗑 Ha, o'chirilsin", "🗑 Да, удалить"), f"xd:r:{rid}:dy"), (r.L("✖️ Yo'q", "✖️ Нет"), f"xd:r:{rid}")])
    elif act == "dy":
        dj.stop_rule(rid, "qoida o'chirildi")
        await _drop_t2(ctx, x)
        ctx.db.run("DELETE FROM dojim_rules WHERE id=?", (rid,))
        ui.view(r, "xd")
        r.args = []
        return await dojim_home(ctx, r)
    acc = ctx.crm_pusher.account()
    await _names(ctx, [x])
    lines = [f"💬 {r.L('Matningiz', 'Ваш текст')}: <i>{h(x['trig'][:300])}</i>",
             f"⏱ {r.L('Keyin', 'Через')}: <b>{_mins(r, x['d1_lo'], x['d1_hi'])}</b>"
             + (r.L(" (tasodifiy)", " (случайно)") if x["d1_hi"] != x["d1_lo"] else ""),
             f"📎 {r.L('Shablon', 'Шаблон')}: " + (f"<b>{_tname(r, x, 200)}</b>"
                                                if x["tid"] else r.L("⚠️ tanlanmagan", "⚠️ не выбран"))
             + (r.L(f" · oxirgi qismi ~{_wait(r, x['tpl_wait'])} keyin", f" · последняя часть через ~"
                    f"{_wait(r, x['tpl_wait'])}") if x["tid"] and x["tpl_wait"] else ""),
             (f"✏️ {r.L('Javob bo‘lmasa', 'Нет ответа')} — <b>{_mins(r, x['d2'])}</b> "
              + r.L("dan keyin", "спустя") + f": <i>{_t2(r, x, 300)}</i>") if x["tid2"] else
             r.L("✏️ 2-qadam yo'q (javob bo'lmasa — hech narsa)", "✏️ 2-го шага нет (без ответа — ничего)"),
             f"{r.L('Holat', 'Состояние')}: " + ("⏸ " + r.L("to'xtatilgan", "на паузе") if x["off"] else
                                                "✅ " + r.L("ishlayapti", "работает") if dj.ready(x, acc) else
                                                "⚠️ " + r.L("hali tayyor emas", "ещё не готово"))]
    if x["acc_id"] != acc:
        lines.append(r.L("⚠️ Qoida boshqa akkaunt uchun yaratilgan — shablonni qaytadan tanlang.",
                         "⚠️ Правило создано для другого аккаунта — выберите шаблон заново."))
    if len(norm(x["trig"])) < MIN_TRIG:
        lines.append(r.L(f"⚠️ Matn juda qisqa — kamida {MIN_TRIG} harf.", f"⚠️ Текст слишком короткий — от {MIN_TRIG} букв."))
    wait = ctx.db.scalar("SELECT COUNT(*) FROM dojim_chats WHERE rule_id=? AND state IN ('wait1','wait2')", (rid,))
    if wait:
        lines.append(r.L(f"⏳ Hozir kutilmoqda: {wait} lid", f"⏳ Сейчас ждут: {wait}"))
    rows = [[(r.L("✏️ Matn", "✏️ Текст"), f"xd:r:{rid}:m"), (r.L("⏱ Vaqt", "⏱ Время"), f"xd:r:{rid}:d1")],
            [(r.L("📎 Shablon", "📎 Шаблон"), f"xd:r:{rid}:p"), (r.L("💬 2-matn", "💬 2-й текст"), f"xd:r:{rid}:m2")]]
    if x["tid2"]:
        rows.append([(r.L("⏱ 2-vaqt", "⏱ 2-е время"), f"xd:r:{rid}:d2"),
                     (r.L("✖️ 2-qadamsiz", "✖️ Без 2-го шага"), f"xd:r:{rid}:x2")])
    rows.append([(r.L("▶️ Yoqish", "▶️ Включить") if x["off"] else r.L("⏸ To'xtatish", "⏸ Пауза"), f"xd:r:{rid}:t"),
                 (r.L("🗑 O'chirish", "🗑 Удалить"), f"xd:r:{rid}:del")])
    rows.append(nav(r, "xd"))
    return ui.join(title("⏱", r.L(f"QOIDA {rid}", f"ПРАВИЛО {rid}"), r.L("Avto-dojim", "Авто-дожим")), "",
                   card([note]) if note else "", card(lines)), kb(*rows)


async def _drop_t2(ctx, x) -> None:
    """Eski 2-qadam matni CRM'dan o'chiriladi (bo'lmasa — mayli)."""
    if not x["tid2"]:
        return
    T2.pop(x["tid2"], None)
    tok = NO_PIN.set(True)
    try:
        await asyncio.wait_for(ctx.crm.session(ctx.crm_pusher.account()).tpl_off(x["tid2"]), PREVIEW_WAIT)
    except Exception as exc:
        log.info("Avto-dojim: eski matn shabloni o'chmadi (%s)", type(exc).__name__)
    finally:
        NO_PIN.reset(tok)


# ───────────────────────── savollar
def _ask_trig(r: Req, rid: int):
    ui.ask(r, "xdtrig", f"xd:r:{rid}" if rid else "xd", rid=str(rid))
    return ui.join(title("💬", r.L("MATNINGIZ", "ВАШ ТЕКСТ"), r.L("1-qadam · bot shuni taniydi", "шаг 1 · бот узнаёт его")),
                   "", card([r.L("CRM'da lidga yozadigan matningizni shu yerga yozing — aynan qanday yozsangiz, shunday "
                                 f"(kamida {MIN_TRIG} harf). Shu matn ketgan lidga bot keyingi qadamlarni o'zi yuboradi.",
                                 "Напишите сюда текст, который пишете лиду в CRM, — в точности как пишете "
                                 f"(от {MIN_TRIG} букв). Лиду, получившему этот текст, бот сам отправит следующие шаги."),
                             r.L("<i>Bir xil boshlanadigan matnlar ham taniladi: ro'yxatda xabarning boshi ko'rinadi.</i>",
                                 "<i>Узнаются и тексты с тем же началом: в списке видно начало сообщения.</i>")])), \
        ui.cancel_kb(r, f"xd:r:{rid}" if rid else "xd")


def _ask_d1(r: Req, rid: int):
    ui.ask(r, "xdd1", f"xd:r:{rid}", rid=str(rid))
    return ui.join(title("⏱", r.L("QACHON SHABLON", "КОГДА ШАБЛОН"), r.L("2-qadam", "шаг 2")), "", card([
        r.L("Matningizdan necha daqiqa keyin shablon ketsin? Oraliq yozsangiz (<code>10-20</code>) — har lidga "
            "tasodifiy vaqt, bitta son (<code>15</code>) — aniq shuncha.",
            "Через сколько минут после вашего текста отправить шаблон? Диапазон (<code>10-20</code>) — каждому лиду "
            "случайно, одно число (<code>15</code>) — ровно столько.")])), \
        kb(*ui.grid([(_mins(r, lo, hi), f"xd:q1:{rid}:{lo}-{hi}") for lo, hi in Q1], 3),
           [(r.L("✖️ Bekor qilish", "✖️ Отмена"), f"xd:r:{rid}")])


def _ask_t2(r: Req, rid: int, wizard: bool = False):
    ui.ask(r, "xdt2", f"xd:r:{rid}", rid=str(rid))
    rows = [[(r.L("⏭ Kerak emas — tayyor", "⏭ Не нужно — готово"), f"xd:r:{rid}:x2w")]] if wizard else []
    rows.append([(r.L("✖️ Bekor qilish", "✖️ Отмена"), f"xd:r:{rid}")])
    return ui.join(title("💬", r.L("JAVOB BO'LMASA", "ЕСЛИ НЕТ ОТВЕТА"), r.L("4-qadam · ixtiyoriy", "шаг 4 · по желанию")),
                   "", card([r.L("Shablondan keyin lid javob bermasa — qanday matn yuborilsin? Yozing: lidga aynan shunday "
                                 "ketadi (tarjimasiz).", "Если после шаблона лид не ответит — какой текст отправить? "
                                 "Напишите: лиду уйдёт ровно так (без перевода).")])), kb(*rows)


def _ask_d2(r: Req, rid: int):
    ui.ask(r, "xdd2", f"xd:r:{rid}", rid=str(rid))
    return ui.join(title("⏱", r.L("QACHON MATN", "КОГДА ТЕКСТ"), r.L("5-qadam", "шаг 5")), "", card([
        r.L("Shablondan necha daqiqa keyin (javob bo'lmasa) matn ketsin? Masalan <code>60</code>.",
            "Через сколько минут после шаблона (если нет ответа) отправить текст? Например <code>60</code>.")])), \
        kb(*ui.grid([(_mins(r, m), f"xd:q2:{rid}:{m}") for m in Q2], 3),
           [(r.L("✖️ Bekor qilish", "✖️ Отмена"), f"xd:r:{rid}")])


# ───────────────────────── javoblar
@on_input("xdtrig", "full")
async def trig_in(ctx, r: Req, rid: str = "0"):
    text = (r.text or "").strip()
    if r.message is not None and not r.message.text:
        return r.L("⚠️ Matnni yozing (media emas)", "⚠️ Напишите текст (не медиа)")
    if len(norm(text)) < MIN_TRIG or len(text) > 1000:
        return r.L(f"⚠️ Matn {MIN_TRIG}–1000 belgi bo'lsin", f"⚠️ Текст — от {MIN_TRIG} до 1000 символов")
    n = int(rid) if str(rid).isdigit() else 0
    old = ctx.dojim.rule(n) if n else None
    if old is not None and old["tid2"]:
        if old["tid2"] not in T2 and not await _names(ctx, [old], force=True):
            return r.L("⚠️ CRM'dan 2-matnni olib bo'lmadi (tekshirish uchun kerak) — birozdan keyin qayta yozing",
                       "⚠️ Не удалось получить 2-й текст из CRM (нужен для проверки) — напишите ещё раз чуть позже")
        if hit(text, T2.get(old["tid2"], "")):
            return LOOP_ERR(r)
    ui.WAIT.pop(r.uid, None)
    if old is not None:
        ctx.db.run("UPDATE dojim_rules SET trig=? WHERE id=?", (text, n))
        return await _card(ctx, r, n, note=r.L("✅ Matn saqlandi", "✅ Текст сохранён"))
    n = int(ctx.db.run("INSERT INTO dojim_rules(trig, acc_id, created_ts) VALUES(?,?,?)",
                       (text, ctx.crm_pusher.account(), int(time.time()))).lastrowid)
    WIZ[r.uid] = n
    return _ask_d1(r, n)


@on_input("xdd1", "full")
async def delay1_in(ctx, r: Req, rid: str = "0", raw: str | None = None):
    d = parse_delay(raw if raw is not None else r.text)
    if d is None:
        return r.L("⚠️ Masalan: 10-20 yoki 15 (daqiqa)", "⚠️ Например: 10-20 или 15 (минут)")
    n = int(rid) if str(rid).isdigit() else 0
    if ctx.dojim.rule(n) is None:
        return r.L("⚠️ Qoida topilmadi", "⚠️ Правило не найдено")
    ui.WAIT.pop(r.uid, None)
    ctx.db.run("UPDATE dojim_rules SET d1_lo=?, d1_hi=? WHERE id=?", (d[0], d[1], n))
    if WIZ.get(r.uid) == n and not ctx.dojim.rule(n)["tid"]:   # qadamma-qadam: endi shablon
        return await _pick_folders(ctx, r, n)
    return await _card(ctx, r, n, note=r.L("✅ Vaqt saqlandi", "✅ Время сохранено"))


@on_input("xdt2", "full")
async def text2_in(ctx, r: Req, rid: str = "0"):
    text = (r.text or "").strip()
    if r.message is not None and not r.message.text:
        return r.L("⚠️ Matnni yozing (media emas)", "⚠️ Напишите текст (не медиа)")
    if not text or len(text) > 4000:
        return r.L("⚠️ Matn 1–4000 belgi bo'lsin", "⚠️ Текст — 1–4000 символов")
    n = int(rid) if str(rid).isdigit() else 0
    x = ctx.dojim.rule(n)
    if x is None:
        return r.L("⚠️ Qoida topilmadi", "⚠️ Правило не найдено")
    if hit(x["trig"], text):
        return LOOP_ERR(r)
    tok = NO_PIN.set(True)
    try:
        s = ctx.crm.session(ctx.crm_pusher.account())
        folder = await asyncio.wait_for(s.ensure_folder(FOLDER), PREVIEW_WAIT)
        name = f"Dojim {n} · " + " ".join(text.split())[:60]
        tid = await asyncio.wait_for(s.add_template(folder, name, "text", None, "", text), PREVIEW_WAIT)
    except Exception as exc:
        return _crm_err(r, exc) + r.L(" — matn CRM'ga qo'shilmadi, qayta yozing", " — текст не добавлен в CRM, напишите ещё раз")
    finally:
        NO_PIN.reset(tok)
    await _drop_t2(ctx, x)
    ctx.db.run("UPDATE dojim_rules SET text2='', tid2=? WHERE id=?", (tid, n))
    T2[tid] = text
    ui.WAIT.pop(r.uid, None)
    if WIZ.get(r.uid) == n:
        return _ask_d2(r, n)
    return await _card(ctx, r, n, note=r.L("✅ Matn saqlandi", "✅ Текст сохранён"))


@on_input("xdd2", "full")
async def delay2_in(ctx, r: Req, rid: str = "0", raw: str | None = None):
    d = parse_delay(raw if raw is not None else r.text)
    if d is None:
        return r.L("⚠️ Masalan: 60 (daqiqa)", "⚠️ Например: 60 (минут)")
    n = int(rid) if str(rid).isdigit() else 0
    if ctx.dojim.rule(n) is None:
        return r.L("⚠️ Qoida topilmadi", "⚠️ Правило не найдено")
    ui.WAIT.pop(r.uid, None)
    ctx.db.run("UPDATE dojim_rules SET d2=? WHERE id=?", (d[0], n))
    done = WIZ.pop(r.uid, None) == n
    ui.view(r, f"xd:r:{n}")
    return await _card(ctx, r, n, note=r.L("✅ Qoida tayyor — endi ishlaydi.", "✅ Правило готово — работает.") if done
                       else r.L("✅ Vaqt saqlandi", "✅ Время сохранено"))


# ───────────────────────── 📎 shablon tanlash (CRM'dagi hamma shablon: 👤 meniki, 👥 jamoa, 🌐 umumiy, 📁 papkalar)
async def _pick_folders(ctx, r: Req, rid: int):
    try:
        secs = await all_sections(ctx)
    except Exception as exc:
        return ui.join(title("📎", r.L("SHABLON", "ШАБЛОН")), "", card([_crm_err(r, exc), r.L(*CRM_FIX)])), \
            kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), f"xd:r:{rid}:p")], nav(r, f"xd:r:{rid}"))
    secs = [x for x in secs if x[2]]
    PICK[r.uid] = {"rid": rid, "secs": secs}
    ui.view(r, f"xd:r:{rid}:p")
    rows = ui.grid([(f"{sec_label(r, k, n)[:26]} · {len(items)}", f"xd:pf:{rid}:{i}")
                    for i, (k, n, items) in enumerate(secs)])
    rows.append([(r.L("✖️ Bekor qilish", "✖️ Отмена"), f"xd:r:{rid}")])
    lines = [r.L("Matningizdan keyin qaysi shablon ketsin? Bo'limni tanlang — CRM'dagi hamma shablon shu yerda: "
                 "👤 sizniki, 👥 jamoaniki, 🌐 umumiy, 📁 papkalar.",
                 "Какой шаблон отправить после вашего текста? Выберите раздел — здесь все шаблоны CRM: "
                 "👤 ваши, 👥 команды, 🌐 общие, 📁 папки.") if secs else
             r.L("CRM'da shablon topilmadi — 📎 Shablonlar'da qo'shing.", "В CRM нет шаблонов — добавьте в 📎 Шаблоны.")]
    if any(t["kind"] == "chain" for _k, _n, items in secs for t in items):
        lines.append(r.L("<i>⛓ Zanjir tanlansa — 2-matn uchun vaqt zanjirning oxirgi qismidan keyin hisoblanadi.</i>",
                         "<i>⛓ Если выбрать цепочку — время 2-го текста считается после её последней части.</i>"))
    return ui.join(title("📎", r.L("QAYSI SHABLON", "КАКОЙ ШАБЛОН"), r.L("3-qadam · bo'limni tanlang",
                                                                      "шаг 3 · выберите раздел")), "", card(lines)), \
        kb(*rows)


async def _pick_items(ctx, r: Req, rid: int, i: int, page: int = 0):
    p = PICK.get(r.uid)
    if p is None or p["rid"] != rid or not 0 <= i < len(p["secs"]):
        return await _pick_folders(ctx, r, rid)
    k, n, items = p["secs"][i]
    p.update(items=items)
    pages = max(1, -(-len(items) // TPL_PAGE))
    page = min(max(0, page), pages - 1)
    rows = [[(("📌 " if t.get("pin") else "") + KIND_ICON.get(t["kind"], "📄") + " " + (t["title"][:30] or "—"),
              f"xd:pt:{rid}:{j}")] for j, t in enumerate(items) if j // TPL_PAGE == page]
    if pages > 1:
        rows.append(([("◀", f"xd:pf:{rid}:{i}:{page - 1}")] if page else [])
                    + [(f"{page + 1}/{pages}", f"xd:pf:{rid}:{i}:{page}")]
                    + ([("▶", f"xd:pf:{rid}:{i}:{page + 1}")] if page < pages - 1 else []))
    rows.append([(r.L("‹ Bo'limlar", "‹ Разделы"), f"xd:r:{rid}:p"), (r.L("✖️ Bekor qilish", "✖️ Отмена"), f"xd:r:{rid}")])
    ic, _sp, nm = sec_label(r, k, n).partition(" ")
    return ui.join(title(ic, h(nm), r.L("shablonni tanlang", "выберите шаблон")), "", card([
        r.L(f"Shablonlar: {len(items)}", f"Шаблонов: {len(items)}")])), kb(*rows)


async def _picked(ctx, r: Req, rid: int, j: int):
    p = PICK.get(r.uid)
    if p is None or p["rid"] != rid or not 0 <= j < len(p.get("items") or []):
        return await _pick_folders(ctx, r, rid)
    t = p["items"][j]
    x = ctx.dojim.rule(rid)
    if x is not None and any(hit(x["trig"], s) for s in [t["ru"], t["uz"], *t.get("ptexts", [])] if s):
        return LOOP_ERR(r)
    texts = (t["kind"] != "voice" and bool((t["ru"] or t["uz"]).strip())) or bool(t.get("ptexts"))
    ctx.db.run("UPDATE dojim_rules SET tid=?, tpl_title='', tpl_kind=?, tpl_texts=?, tpl_wait=?, acc_id=? WHERE id=?",
               (t["id"], t["kind"], 1 if texts else 0, int(t.get("wait") or 0) if t["kind"] == "chain" else 0,
                ctx.crm_pusher.account(), rid))
    TNAME[t["id"]] = t["title"]
    PICK.pop(r.uid, None)
    ui.view(r, f"xd:r:{rid}")
    if WIZ.get(r.uid) == rid:
        return _ask_t2(r, rid, wizard=True)
    return await _card(ctx, r, rid, note=r.L(f"✅ Shablon: {_tpl_kind(r, t)} «{h(t['title'])}»",
                                             f"✅ Шаблон: {_tpl_kind(r, t)} «{h(t['title'])}»"))
