"""⏱ Avto-dojim paneli (egasi, 2026-12-09) — bosh menyuda alohida bo'lim. Qoida: egasining matni → N daqiqa →
📎 shablon → javob bo'lmasa M daqiqa → matn. Yaratish — qadamma-qadam (matn → vaqt → shablon → 2-matn → vaqt), keyin
har qismini kartadan o'zgartirsa bo'ladi. Ishlashi — crm_dojim.py."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime

from . import ui
from .crm import NO_PIN, seal_text
from .context import ACTOR, tr
from .crm_dojim import FAST, FOLDER, MIN_TRIG, SLOW, has2, hit, norm, parse_delay, text2_of, trigs
from .panel_crm import (CRM_FIX, KIND_ICON, NAMES_WAIT, PREVIEW_WAIT, TNAME, TPL_PAGE, Brief, _acc_line, _crm_err,
                        _ready, _tpl_kind, all_sections, sec_label)
from .timeutil import day_start
from .ui import Req, card, h, kb, nav, on_input, screen, title

log = logging.getLogger("panel_dojim")

WIZ: dict[int, int] = {}                          # kim → yaratilayotgan qoida (qadamma-qadam)
PICK: dict[int, dict] = Brief(600)                # kim → shablon tanlash ro'yxati (tugmada — tartib raqami)
T2: dict[str, str] = Brief(60)                    # eski: CRM'dagi DOJIM shabloni → matni (bot ko'chirguncha)
NAMES_TRY = [-1e9]
SOON = 20                                         # bosh menyu: nom unutilishiga shuncha qolganda — fonda yangilanadi
MENU_MAX = 5                                      # bosh menyuda shuncha kutayotgan lid
_BG: list = [None]                                # fonda nom yangilash (bittadan ortiq emas)
_TASKS: set = set()                               # «✅ Yuborildi» xabarlari (fonda)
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


_SOON: set = set()


async def _names_soon(ctx, rules, wait: float = 3.0) -> None:
    """Ekran nomlarni ko'pi bilan wait soniya kutadi, qolgani fonda — CRM sekin bo'lsa tugma qotib qolmasin
    (egasi, 2026-12-21: «bot sekin ishlayapti va qotishlar bor»)."""
    t = asyncio.create_task(_names(ctx, rules))
    _SOON.add(t)
    t.add_done_callback(_SOON.discard)
    try:
        await asyncio.wait_for(asyncio.shield(t), wait)
    except Exception:
        pass


async def _names(ctx, rules, force: bool = False, soon: bool = False) -> bool:
    """Shablon nomi va 2-matn bazada saqlanmaydi (egasi, 2026-12-09: «sen va server nomini ko'rmasin») — CRM'dan
    olinib, faqat xotirada turadi. soon — unutilishiga oz qolganlari ham (bosh menyu nom yo'qolib-chiqib turmasin).
    -> 2-matnlar CRM'dan olindimi."""
    need1 = any(x["tid"] and (x["tid"] not in TNAME or soon and TNAME.left(x["tid"]) < SOON) for x in rules)
    need2 = any(x["tid2"] and not x["text2"] and (x["tid2"] not in T2 or soon and T2.left(x["tid2"]) < SOON)
                for x in rules)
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
    t = text2_of(x) or T2.get(x["tid2"])
    return f"«{_short(t, n)}»" if t else r.L("matn", "текст")


def summary(r: Req, x) -> str:
    """«matn» → ⏱ 10–20 daq → 🎬 «shablon» → javob bo'lmasa ⏱ 60 daq → ✏️ «matn»"""
    out = f"«{_short(x['trig'])}» → ⏱ {_mins(r, x['d1_lo'], x['d1_hi'])} → "
    out += _tname(r, x) if x["tid"] else r.L("⚠️ shablon tanlanmagan", "⚠️ шаблон не выбран")
    if has2(x):
        out += r.L(" → javob bo'lmasa ", " → нет ответа ") + f"⏱ {_mins(r, x['d2'])} → ✏️ {_t2(r, x)}"
    return out


def _state(ctx, r: Req, x) -> str:
    if x["off"]:
        return "⏸"
    return "✅" if ctx.dojim.ready(x, ctx.crm_pusher.account()) else "⚠️"


def _hm(ctx, ts: int) -> str:
    t = datetime.fromtimestamp(ts, ctx.tz)
    return f"{t:%H:%M}" if ts >= day_start(ctx.dojim.clock(), ctx.tz) else f"{t:%d.%m %H:%M}"


def _code(dj, chat: str) -> str:
    c = dj.codes.get(chat, "")
    return f"<code>{h(c)}</code>" if c else "…"


async def menu_lines(ctx, r: Req) -> list[str]:
    """Bosh menyu — qisqa (egasi, 2026-12-09: «bosh menyuda unaqa ko'p xabar bo'lishi shart emas — shuncha ko'rdimi,
    undan keyin lid kodi, belgilangan shablon nomi va nechida yuborilishi tursa bo'ldi»). Muammo bo'lsagina ⚠️ qatori.
    Jonli yangilanadi."""
    dj = getattr(ctx, "dojim", None)
    if dj is None:
        return []
    acc = ctx.crm_pusher.account()                        # har sherik — o'z akkauntining qoidalari
    rules = {x["id"]: x for x in dj.rules() if x["acc_id"] == acc}
    if not rules:
        return []
    now = int(dj.clock())
    seen = ctx.db.scalar("SELECT COUNT(*) FROM dojim_chats WHERE acc_id=? AND t0>=?", (acc, day_start(now, ctx.tz)))
    out = [f"⏱ {r.L('Avto-dojim', 'Авто-дожим')} — " + r.L(f"bugun ko'rdi: <b>{seen}</b>", f"сегодня видел: <b>{seen}</b>")]
    every = FAST if any(dj.ready(x, acc) for x in rules.values()) else SLOW
    if ctx.crm is None or not ctx.db.get("crm_bot") or ctx.crm.client_of(acc) is None:
        out.append(r.L("⚠️ CRM ulanmagan — bot matningizni ko'rmaydi", "⚠️ CRM не подключена — бот не видит ваш текст"))
    elif dj.last_error:
        out.append(f"⚠️ CRM: {_short(dj.last_error, 80)}")
    elif dj.last_ok and now - dj.last_ok > every * 2 + 60:
        out.append(r.L(f"⚠️ {_hm(ctx, dj.last_ok)} dan beri tekshirmadi", f"⚠️ не проверял с {_hm(ctx, dj.last_ok)}"))
    wait = ctx.db.all("SELECT * FROM dojim_chats WHERE acc_id=? AND state IN ('wait1','wait2') "
                      "ORDER BY CASE state WHEN 'wait1' THEN due1 ELSE due2 END", (acc,))
    if not wait:
        return out
    used = [rules[p["rule_id"]] for p in wait[:MENU_MAX] if p["rule_id"] in rules]
    bg = _BG[0]
    if bg is None or bg.done():                           # nom yo'q yoki unutilay deb qolgan — fonda CRM'dan
        _BG[0] = bg = asyncio.create_task(_names(ctx, used, soon=True))
    if not ui.LIVE.get():                                 # jonli yangilanish CRM'ni umuman kutmaydi
        try:
            await asyncio.wait_for(asyncio.shield(bg), 1.5)   # menyu kutib qolmasin: ulgurmasa — keyingi yangilanishda
        except Exception:
            pass
    for p in wait[:MENU_MAX]:
        x = rules.get(p["rule_id"])
        if x is None:
            continue
        what = _tname(r, x) if p["state"] == "wait1" else f"✏️ {_t2(r, x)}"
        due = p["due1"] if p["state"] == "wait1" else p["due2"]
        out.append(f"• {_code(dj, p['chat'])} — {what} — " + (_hm(ctx, due) if due > now else r.L("hozir", "сейчас")))
    if len(wait) > MENU_MAX:
        out.append(r.L(f"… yana {len(wait) - MENU_MAX} ta — ⏱ Avto-dojim", f"… ещё {len(wait) - MENU_MAX} — ⏱ Авто-дожим"))
    return out


def note_key(uid: int) -> str:
    """«✅ Yuborildi» xabari shu odamga kelmasin (har kim o'zi tanlaydi; yo'q — keladi)."""
    return f"dojim_note_off:{uid}"


def on_sent(ctx, ev: dict) -> None:
    """crm_dojim yubordi — egalarga «✅ Yuborildi» (fonda: tekshiruv kutib qolmasin)."""
    task = asyncio.create_task(notify_sent(ctx, ev))
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)


async def notify_sent(ctx, ev: dict) -> None:
    """Egasi (2026-12-09): «yuborilgan — yuborildi deb xabar kelsin lid kodi bilan; OK ni bosganimda xabar o'chib
    ketsin». Shablon nomi CRM'dan (xotirada, bir daqiqa); bazada faqat kalit (`sent`)."""
    x = ev["rule"]
    cp, acc = ctx.crm_pusher, ev.get("acc")
    staff = ctx.notifier.staff_ids() if hasattr(ctx.notifier, "staff_ids") else ctx.notifier.owner_ids()
    who = [i for i in staff if acc is not None and cp.account(i) == acc]   # shu akkaunt egasi (sherik)
    if who:
        ACTOR.set(who[0])                                  # nom — shu sherikning CRM'idan (vazifaning o'z konteksti)
    try:
        await _names(ctx, [x], force=True)
    except Exception as exc:
        log.info("Avto-dojim: nom olinmadi (%s)", type(exc).__name__)
    code = f"<code>{h(ev['code'])}</code>" if ev.get("code") else ""

    def build():
        r = Req(uid=0, chat_id=0, level="full", lang="ru" if tr("uz", "ru") == "ru" else "uz")
        what = _tname(r, x, 60) if ev["step"] == 1 else f"✏️ {_t2(r, x, 60)}"
        return (f"✅ <b>{r.L('Yuborildi', 'Отправлено')}</b> · {r.L('lid', 'лид')} {code or '…'}\n{what}",
                kb([(r.L("👌 OK", "👌 OK"), f"qn:dj:{ev['key']}")]))
    ids = [i for i in who if not ctx.db.flag(note_key(i))] if who else \
        [i for i in ctx.notifier.owner_ids() if not ctx.db.flag(note_key(i))]   # egasi topilmasa — hamma egalarga
    if ids:
        await ctx.notifier.send_keyed(ids, build, key=f"dj:{ev['key']}")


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
    if a and a[0] == "nt":                                # 🔔 har kim o'zi uchun (egasi, 2026-12-09)
        ctx.db.set(note_key(r.uid), "" if ctx.db.flag(note_key(r.uid)) else "1")
    ui.view(r, "xd")
    WIZ.pop(r.uid, None)
    dj, acc = ctx.dojim, ctx.crm_pusher.account()
    rules = [x for x in dj.rules() if x["acc_id"] == acc]  # har sherik — o'z akkauntining qoidalari
    await _names_soon(ctx, rules)
    head = title("⏱", r.L("AVTO-DOJIM", "АВТО-ДОЖИМ"), r.L("matningizdan keyin bot o'zi davom ettiradi",
                                                         "после вашего текста бот продолжит сам"))
    how = [r.L("1) Siz CRM'da lidga o'z matningizni yozasiz.", "1) Вы пишете лиду в CRM свой текст."),
           r.L("2) Bot N daqiqadan keyin tanlagan shabloningizni yuboradi.",
               "2) Через N минут бот отправляет выбранный шаблон."),
           r.L("3) Lid javob bermasa — M daqiqadan keyin yana matningiz ketadi.",
               "3) Не ответил — через M минут уходит ещё ваш текст."),
           r.L("Matningizdan keyin o'zingiz yana yozsangiz — bot shu lidga hech narsa yubormaydi.",
               "Если после вашего текста вы напишете ещё — бот этому лиду ничего не отправит."),
           r.L("🌐 CRM matningizni ruschaga o'girsa — qoidaga uning ruscha ko'rinishini qo'shing (qoida → «🌐 Ruscha»).",
               "🌐 Если CRM переводит ваш текст на русский — добавьте в правило русский вид (правило → «🌐 Русский»)."),
           r.L("✅ Yuborilganda — lid kodi bilan xabar keladi; «👌 OK» bossangiz o'chadi (🔔 — har kim o'zi uchun "
               "yoqadi yoki o'chiradi).",
               "✅ Когда отправлено — придёт сообщение с кодом лида; «👌 OK» — удалится (🔔 — каждый включает или "
               "выключает для себя)."),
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
    rows.append([(r.L("🔕 Yuborildi xabari: o'chiq", "🔕 Сообщение «Отправлено»: выкл") if ctx.db.flag(note_key(r.uid)) else
                  r.L("🔔 Yuborildi xabari: yoqilgan", "🔔 Сообщение «Отправлено»: вкл"), "xd:nt")])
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
    elif act == "ru":
        return _ask_ru(r, rid)
    elif act == "rux":
        ctx.db.run("UPDATE dojim_rules SET trig_ru='' WHERE id=?", (rid,))
        ui.view(r, f"xd:r:{rid}")
        x = dj.rule(rid)
        note = r.L("✅ Ruscha ko'rinishi olib tashlandi", "✅ Русский вид убран")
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
    await _names_soon(ctx, [x])
    lines = [f"💬 {r.L('Matningiz', 'Ваш текст')}: <i>{h(x['trig'][:300])}</i>",
             f"🌐 {r.L('CRM’dagi ruscha ko‘rinishi', 'Русский вид в CRM')}: "
             + (f"<i>{h(x['trig_ru'][:300])}</i>" if x["trig_ru"] else
                r.L("yo'q (CRM matningizni ruschaga o'girsa — «🌐 Ruscha» ni bosing)",
                    "нет (если CRM переводит ваш текст на русский — нажмите «🌐 Русский»)")),
             f"⏱ {r.L('Keyin', 'Через')}: <b>{_mins(r, x['d1_lo'], x['d1_hi'])}</b>"
             + (r.L(" (tasodifiy)", " (случайно)") if x["d1_hi"] != x["d1_lo"] else ""),
             f"📎 {r.L('Shablon', 'Шаблон')}: " + (f"<b>{_tname(r, x, 200)}</b>"
                                                if x["tid"] else r.L("⚠️ tanlanmagan", "⚠️ не выбран"))
             + (r.L(f" · oxirgi qismi ~{_wait(r, x['tpl_wait'])} keyin", f" · последняя часть через ~"
                    f"{_wait(r, x['tpl_wait'])}") if x["tid"] and x["tpl_wait"] else ""),
             (f"✏️ {r.L('Javob bo‘lmasa', 'Нет ответа')} — <b>{_mins(r, x['d2'])}</b> "
              + r.L("dan keyin", "спустя") + f": <i>{_t2(r, x, 300)}</i>") if has2(x) else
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
    rows = [[(r.L("✏️ Matn", "✏️ Текст"), f"xd:r:{rid}:m"), (r.L("🌐 Ruscha", "🌐 Русский"), f"xd:r:{rid}:ru")]
            + ([(r.L("✖️ Ruschasiz", "✖️ Без русского"), f"xd:r:{rid}:rux")] if x["trig_ru"] else []),
            [(r.L("⏱ Vaqt", "⏱ Время"), f"xd:r:{rid}:d1"), (r.L("📎 Shablon", "📎 Шаблон"), f"xd:r:{rid}:p")],
            [(r.L("💬 2-matn", "💬 2-й текст"), f"xd:r:{rid}:m2")]]
    if has2(x):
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


def _ask_ru(r: Req, rid: int):
    """CRM o'zbekcha matnni ruschaga o'giradi: xabar ustida ruscha, ostida xira o'zbekcha — chatlar ro'yxatida ruschasi
    ko'rinadi va bot o'zbekchasini tanimaydi (egasi, 2026-12-09)."""
    ui.ask(r, "xdtrig", f"xd:r:{rid}", rid=str(rid), ru="1")
    return ui.join(title("🌐", r.L("RUSCHA KO'RINISHI", "РУССКИЙ ВИД"), r.L("CRM matningizni o'girsa", "если CRM переводит текст")),
                   "", card([r.L("CRM o'zbekcha matningizni ruschaga o'giradi: xabar ustida ruscha, ostida xira o'zbekcha. "
                                 "Chatlar ro'yxatida ruschasi ko'rinadi — bot o'zbekchasini tanimaydi.",
                                 "CRM переводит ваш текст на русский: сверху русский, под ним бледно — оригинал. "
                                 "В списке чатов виден русский — бот не узнаёт оригинал."),
                             r.L("CRM'dagi xabaringiz <b>ustidagi ruscha matnni</b> nusxalab shu yerga yuboring — bot "
                                 "ikkalasini ham taniydi.",
                                 "Скопируйте <b>русский текст сверху</b> вашего сообщения в CRM и пришлите сюда — бот будет "
                                 "узнавать оба.")])), ui.cancel_kb(r, f"xd:r:{rid}")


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
                   "", card([r.L("Shablondan keyin lid javob bermasa — qanday matn yuborilsin? Yozing: lidga oddiy xabar "
                                 "bo'lib, aynan shunday ketadi (tarjimasiz). CRM'da shablon yaratilmaydi.",
                                 "Если после шаблона лид не ответит — какой текст отправить? Напишите: лиду уйдёт обычным "
                                 "сообщением, ровно так (без перевода). Шаблон в CRM не создаётся.")])), kb(*rows)


def _ask_d2(r: Req, rid: int):
    ui.ask(r, "xdd2", f"xd:r:{rid}", rid=str(rid))
    return ui.join(title("⏱", r.L("QACHON MATN", "КОГДА ТЕКСТ"), r.L("5-qadam", "шаг 5")), "", card([
        r.L("Shablondan necha daqiqa keyin (javob bo'lmasa) matn ketsin? Masalan <code>60</code>.",
            "Через сколько минут после шаблона (если нет ответа) отправить текст? Например <code>60</code>.")])), \
        kb(*ui.grid([(_mins(r, m), f"xd:q2:{rid}:{m}") for m in Q2], 3),
           [(r.L("✖️ Bekor qilish", "✖️ Отмена"), f"xd:r:{rid}")])


# ───────────────────────── javoblar
@on_input("xdtrig", "full")
async def trig_in(ctx, r: Req, rid: str = "0", ru: str = ""):
    text = (r.text or "").strip()
    if r.message is not None and not r.message.text:
        return r.L("⚠️ Matnni yozing (media emas)", "⚠️ Напишите текст (не медиа)")
    if len(norm(text)) < MIN_TRIG or len(text) > 1000:
        return r.L(f"⚠️ Matn {MIN_TRIG}–1000 belgi bo'lsin", f"⚠️ Текст — от {MIN_TRIG} до 1000 символов")
    n = int(rid) if str(rid).isdigit() else 0
    old = ctx.dojim.rule(n) if n else None
    if old is not None and has2(old):
        t2 = text2_of(old)
        if not t2 and old["tid2"]:                      # eski: DOJIM shabloni — matni CRM'dan
            if old["tid2"] not in T2 and not await _names(ctx, [old], force=True):
                return r.L("⚠️ CRM'dan 2-matnni olib bo'lmadi (tekshirish uchun kerak) — birozdan keyin qayta yozing",
                           "⚠️ Не удалось получить 2-й текст из CRM (нужен для проверки) — напишите ещё раз чуть позже")
            t2 = T2.get(old["tid2"], "")
        if hit(text, t2):
            return LOOP_ERR(r)
    ui.WAIT.pop(r.uid, None)
    if old is not None and ru:
        ctx.db.run("UPDATE dojim_rules SET trig_ru=? WHERE id=?", (text, n))
        return await _card(ctx, r, n, note=r.L("✅ Ruscha ko'rinishi saqlandi — bot ikkalasini ham taniydi",
                                               "✅ Русский вид сохранён — бот узнаёт оба"))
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
    if any(hit(t, text) for t in trigs(x)):
        return LOOP_ERR(r)
    # egasi (2026-12-09): «shablon qilmasdan» — CRM'da shablon yaratilmaydi: matn bot bazasida, shifrlangan; lidga
    # oddiy xabar bo'lib, aynan shunday ketadi
    await _drop_t2(ctx, x)                              # eski DOJIM shabloni bo'lsa — CRM'dan o'chadi
    ctx.db.run("UPDATE dojim_rules SET text2=?, tid2='' WHERE id=?", (seal_text(text), n))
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
    if x is not None and any(hit(tg, s) for tg in trigs(x) for s in [t["ru"], t["uz"], *t.get("ptexts", [])] if s):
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
