"""📱 APK (AI yordamchi) — telefonni botga ulash va ⏰ Rejalar (APK'dan qo'yilgan ishlar). Eshikning o'zi — door.py."""
from __future__ import annotations

import os
from datetime import datetime

from . import ui
from .door import STATUS_UZ, fmt_code
from .ui import Req, card, h, kb, nav, screen, title


def _door(ctx):
    return getattr(ctx, "door", None)


def _ago(ctx, ts: int) -> str:
    return datetime.fromtimestamp(ts, ctx.tz).strftime("%d.%m %H:%M") if ts else "—"


@screen("xa", "full")
async def apk(ctx, r: Req):
    d = _door(ctx)
    if d is None:
        return r.L("⚠️ APK eshigi ishlamayapti", "⚠️ Вход для APK не работает"), kb(nav(r, "s"))
    a = r.args
    if a and a[0] == "code":
        code = d.new_code(r.uid)
        return ui.join(title("🔑", r.L("ULASH KODI", "КОД ПОДКЛЮЧЕНИЯ")), "", card([
            f"<code>{fmt_code(code)}</code>",
            r.L("APK'da: AI yordamchi → ⚙️ → «Botga ulash» → shu kodni yozing.",
                "В APK: AI-помощник → ⚙️ → «Подключить к боту» → введите этот код."),
            r.L("⏱ 10 daqiqa amal qiladi va bir marta ishlaydi. Hech kimga bermang.",
                "⏱ Действует 10 минут и один раз. Никому не передавайте.")])), kb(nav(r, "xa"))
    note = ""
    if len(a) >= 2 and a[0] == "rm":
        dev = ctx.db.one("SELECT * FROM door_devices WHERE id=? AND uid=? AND revoked=0", (a[1], r.uid))
        if dev is None:
            note = r.L("ℹ️ Bu telefon allaqachon uzilgan", "ℹ️ Этот телефон уже отключён")
        elif len(a) >= 3 and a[2] == "y":
            d.revoke(a[1])
            await ctx.notifier.resolve(f"da:{a[1]}")
            note = r.L(f"🗑 {h(dev['name'])} uzildi — endi bot bilan ishlay olmaydi",
                       f"🗑 {h(dev['name'])} отключён — больше не может работать с ботом")
        else:
            return ui.join(title("🗑", r.L("TELEFONNI UZISH", "ОТКЛЮЧИТЬ ТЕЛЕФОН")), "", card([
                r.L(f"<b>{h(dev['name'])}</b> uzilsinmi? Shu telefondagi AI yordamchi bot orqali hech narsa qila olmaydi "
                    "(qaytadan ulash — yangi kod bilan). Qo'yilgan ishlar bekor bo'lmaydi — ⏰ Rejalar'da.",
                    f"Отключить <b>{h(dev['name'])}</b>? AI-помощник на этом телефоне больше ничего не сможет через "
                    "бота (подключить снова — новым кодом). Поставленные задачи не отменяются — в ⏰ Планах.")])), \
                kb([(r.L("🗑 Ha, uzilsin", "🗑 Да, отключить"), f"xa:rm:{a[1]}:y")], nav(r, "xa"))
    devs = d.devices(r.uid)
    lines = [r.L("AI yordamchi telefondagi APK'da. Siz unga yozasiz yoki gapirasiz, u karta ko'rsatadi, siz bitta ✅ "
                 "bosasiz. CRM ishini (📣 Push, lidlarga matn, belgilangan vaqtda) shu bot bajaradi — vaqti kelganda "
                 "o'zi, qayta so'ramaydi, Push'ning hamma qoidalari bilan.",
                 "AI-помощник — в APK на телефоне. Вы пишете или говорите, он показывает карточку, вы жмёте один ✅. "
                 "Работу в CRM (📣 Пуш, текст лидам, к нужному времени) делает этот бот — сам в нужное время, без "
                 "повторных вопросов, со всеми правилами Пуша.")]
    if devs:
        lines.append("")
        lines.append(r.L("<b>Ulangan telefonlar:</b>", "<b>Подключённые телефоны:</b>"))
        lines += [f"• {h(x['name'])} — " + r.L(f"ulangan {_ago(ctx, x['created_ts'])} · oxirgi {_ago(ctx, x['last_ts'])}",
                                               f"с {_ago(ctx, x['created_ts'])} · последний раз {_ago(ctx, x['last_ts'])}")
                  for x in devs]
    else:
        lines.append(r.L("<i>Hali telefon ulanmagan — «🔑 Ulash kodi» bosing.</i>",
                         "<i>Телефон ещё не подключён — нажмите «🔑 Код подключения».</i>"))
    dom = (os.environ.get("RAILWAY_PUBLIC_DOMAIN") or "").strip()
    lines.append("")
    lines.append(f"🌐 {r.L('Bot manzili', 'Адрес бота')}: <code>https://{h(dom)}</code>" if dom else
                 r.L("⚠️ Bot manzili hali ochilmagan — APK ulana olmaydi", "⚠️ Адрес бота ещё не открыт — APK не "
                     "подключится"))
    n = d.pending(r.uid)
    rows = [[(r.L("🔑 Ulash kodi", "🔑 Код подключения"), "xa:code"),
             (r.L("⏰ Rejalar", "⏰ Планы") + (f" · {n}" if n else ""), "xr")]]
    rows += [[(f"🗑 {x['name'][:24]}", f"xa:rm:{x['id']}")] for x in devs]
    rows.append(nav(r, "s"))
    parts = [title("📱", r.L("APK — AI YORDAMCHI", "APK — AI-ПОМОЩНИК")), "", card(lines)]
    if note:
        parts.append(card([note]))
    return ui.join(*parts), kb(*rows)


def job_line(ctx, r: Req, job) -> str:
    d = _door(ctx)
    spec = d.spec(job)
    if job["action"] == "shift":                         # ⏸/▶️/⏹ smena — lid yo'q
        when = d.when_text(job["at_ts"]) if job["status"] == "scheduled" else _ago(ctx, job["at_ts"])
        out = f"{STATUS_UZ.get(job['status'], '')} №{job['id']} · {when} · {h(d.what_text(spec) if spec else '')}"
        if job["status"] not in ("scheduled", "running", "done") and job["note"] and job["note"] != "cancel":
            out += f"\n    ⚠️ {h(job['note'][:80])}"
        return out
    what = (f"📣 {job['push_id']}-Push" if job["action"] == "push" else
            h(d.what_text(spec)) if job["action"] == "template" and spec else
            "✏️ «" + h((spec.get("text") or "").replace("\n", " ")[:30]) + "…»")
    if spec:
        who = h(d.who_text(spec)) if spec.get("codes") or "sts" in spec else ""
    else:
        who = ""
    when = d.when_text(job["at_ts"]) if job["status"] == "scheduled" else _ago(ctx, job["at_ts"])
    out = f"{STATUS_UZ.get(job['status'], '')} №{job['id']} · {when} · {what}"
    if job["status"] == "scheduled":
        out += f"\n    {who} · " + r.L(f"{spec.get('limit', '?')} tagacha", f"до {spec.get('limit', '?')}")
    elif job["status"] == "running":
        acc = ctx.crm_pusher.account(job["uid"])
        prog = (ctx.crm_pusher._runs.get(acc) or {}).get("progress", "")
        out += " · " + r.L("yuborilmoqda", "идёт") + (f" <b>{h(prog)}</b>" if prog else "")
    else:
        out += " · " + r.L(f"ketdi {job['sent']}", f"отправлено {job['sent']}")
        if job["note"] and job["note"] != "cancel":
            out += f"\n    ⚠️ {h(job['note'][:80])}"
    return out


@screen("xr", "full")
async def plans(ctx, r: Req):
    d = _door(ctx)
    if d is None:
        return r.L("⚠️ APK eshigi ishlamayapti", "⚠️ Вход для APK не работает"), kb(nav(r))
    a = r.args
    note = ""
    if len(a) >= 2 and a[0] == "c" and a[1].isdigit():
        jid = int(a[1])
        job = ctx.db.one("SELECT * FROM door_jobs WHERE id=? AND uid=?", (jid, r.uid))
        if job is None or job["status"] not in ("scheduled", "running"):
            note = r.L("ℹ️ Bu ish allaqachon tugagan", "ℹ️ Эта задача уже завершена")
        elif len(a) >= 3 and a[2] == "y":
            old = d.cancel(r.uid, jid)
            note = (r.L(f"✖️ №{jid} bekor qilindi", f"✖️ №{jid} отменена") if old == "scheduled" else
                    r.L(f"⏹ №{jid} to'xtatilmoqda — hozirgi liddan keyin", f"⏹ №{jid} останавливается — после "
                        "текущего лида"))
        else:
            return ui.join(title("✖️", r.L("ISHNI BEKOR QILISH", "ОТМЕНА ЗАДАЧИ")), "", card([
                job_line(ctx, r, job), "",
                r.L("Bekor qilinsinmi? Hali ketmaganlarga hech narsa ketmaydi.",
                    "Отменить? Тем, кому ещё не ушло, ничего не уйдёт.")])), \
                kb([(r.L("✖️ Ha, bekor", "✖️ Да, отменить"), f"xr:c:{jid}:y")], nav(r, "xr"))
    ui.view(r, "xr")
    jobs = d.jobs(r.uid, 15)
    lines = [r.L("APK'dan qo'yilgan ishlar. Vaqti kelganda o'zi bajariladi, ro'yxat o'sha paytda qayta tuziladi "
                 "(shu orada javob yozgan lidga ketmaydi).",
                 "Задачи из APK. Выполняются сами в нужное время, список собирается заново в тот момент "
                 "(ответившим за это время не уйдёт).")]
    if jobs:
        lines.append("")
        lines += [job_line(ctx, r, j) for j in jobs]
    else:
        lines.append(r.L("<i>Hozircha ish yo'q.</i>", "<i>Пока задач нет.</i>"))
    rows = [[(r.L(f"✖️ №{j['id']} bekor", f"✖️ №{j['id']} отменить"), f"xr:c:{j['id']}")]
            for j in jobs if j["status"] in ("scheduled", "running")]
    rows.append([(r.L("📱 APK", "📱 APK"), "xa")])
    rows.append(nav(r))
    parts = [title("⏰", r.L("REJALAR", "ПЛАНЫ")), "", card(lines)]
    if note:
        parts.append(card([note]))
    return ui.join(*parts), kb(*rows)
