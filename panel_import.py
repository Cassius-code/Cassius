"""📥 Guruhdan shablonlarni CRM'ga ko'chirish (egasi, 2026-12-09: «menda bo'limlar ajratilgan guruh bor, u yerda
shablonlar bor — unga botni qo'shib, u yerdagi shablonlarni CRM'ga ko'chirish kerak va har biriga nom berish kerak»).

* Egasi botni guruhga qo'shadi — bot shu guruhni eslab qoladi va egaga «📥 ko'chirish» tugmasini yuboradi
  (📎 Shablonlar → 📥 Guruhdan ham bor).
* Bot guruh tarixini o'qiy olmaydi (Telegram bot'ga eski xabarlarni bermaydi), shuning uchun guruhni botga ulangan
  akkauntlardan biri o'qiydi — o'sha akkaunt guruhda a'zo bo'lishi kerak.
* Har bo'lim (topic) — CRM'da o'sha nomli papka; har xabar (🎤 ovoz, ⭕ кружок, 🎬 video, 🖼 rasm, 📄 fayl, ✏️ matn) —
  shablon. Nom: ⚡ avtomatik (xabar ostidagi yozuvning birinchi qatori yoki «Bo'lim 3») yoki ✍️ birma-bir — bot har
  birining o'zini (ovoz, video, rasm…) egaga yuboradi, egasi ko'rib-eshitib nom yozadi yoki taklifni bosadi. Keyin ✏️
  bilan o'zgartirsa bo'ladi.
* Ko'chirilgani eslab qolinadi — qayta bosilsa faqat yangilari ko'chadi. 🔁 ikkinchi egasining CRM'iga ham (kim qo'shsa — ikkalasiga).
"""
from __future__ import annotations

import asyncio
import logging
import re
import time

from . import ui
from .crm import NO_PIN, PUSH_FOLDER, CrmError
from .crm_dojim import FOLDER as DOJIM_FOLDER
from .panel_crm import (BIN_MAX, CRM_FIX, FOLDER_MAX, _TLOCK, _acc_name, _accounts, _crm_err, _kind, _mnote,
                        _put, _ready, mirror_add, pin_asker)
from .ui import Req, card, h, kb, nav, on_input, screen, title

log = logging.getLogger("panel_import")

SCAN_MAX = 3000                 # guruhdan shuncha xabargacha o'qiladi
SCAN_WAIT = 120
NAME_WAIT = 30 * 60             # ✍️ birma-bir: nom shuncha kutiladi, keyin to'xtaydi
EDIT_GAP = 1.5                  # jarayon paneli shuncha soniyada bir yangilanadi
SCAN: dict[int, dict] = {}      # kim → o'qilgan guruh {gid, title, acc, topics: [{id, title, on, msgs}]}
JOB: dict[str, object] = {}     # hozirgi ko'chirish (bittadan): uid, stop, fut


def groups(ctx) -> list:
    return ctx.db.all("SELECT * FROM bot_groups WHERE left_ts=0 ORDER BY ts DESC")


def note_group(db, chat, added: bool) -> None:
    """group.py: bot guruhga qo'shildi yoki chiqarildi."""
    if added:
        db.run("INSERT OR REPLACE INTO bot_groups(chat_id, title, forum, ts, left_ts) VALUES(?,?,?,?,0)",
               (chat.id, chat.title or "", 1 if getattr(chat, "is_forum", False) else 0, int(time.time())))
    else:
        db.run("UPDATE bot_groups SET left_ts=? WHERE chat_id=?", (int(time.time()), chat.id))


# ───────────────────────── guruhni o'qish (akkaunt orqali; faqat ko'rinish: turi, hajmi, yozuvi)
def _kind_of(m) -> str | None:
    from telethon.tl.types import MessageMediaWebPage
    if getattr(m, "action", None) is not None:
        return None                                      # xizmat xabari
    if m.voice:
        return "voice"
    if m.video_note:
        return "round"
    if m.video or m.gif:
        return "video"
    if m.photo:
        return "photo"
    if m.audio:
        return "voice"
    if m.document and not m.sticker:
        return "file"
    if (m.media is None or isinstance(m.media, MessageMediaWebPage)) and (m.message or "").strip():
        return "text"
    return None                                          # stiker, so'rovnoma va h.k. — shablon emas


def _topic_of(m) -> int:
    rt = getattr(m, "reply_to", None)
    if rt is not None and getattr(rt, "forum_topic", False):
        return rt.reply_to_top_id or rt.reply_to_msg_id or 1
    return 1                                             # «General»


def suggest(kind: str, text: str, label: str, n: int) -> str:
    """Taklif qilinadigan nom: yozuvning birinchi qatori (matn — boshi), bo'lmasa «Bo'lim 3»."""
    line = next((x.strip() for x in (text or "").splitlines() if x.strip()), "")
    line = re.sub(r"\s+", " ", line)
    if line:
        return line[:60].rstrip(" .,:;-—") or line[:60]
    return f"{label} {n}"[:80]


async def _entity(client, gid: int):
    try:
        return await client.get_entity(gid)
    except Exception:
        pass
    async for d in client.iter_dialogs(limit=1000):
        if d.id == gid:
            return d.entity
    return None


async def read_group(client, gid: int, title_: str = "") -> tuple[list[dict], bool]:
    """Bo'limlar va ulardagi xabarlar (eskisidan yangisiga) -> (bo'limlar, SCAN_MAX ga yetdimi). Oxirgi SCAN_MAX xabar
    o'qiladi. Xabar matni faqat nom taklifi va shablon uchun (xotirada, bazaga yozilmaydi)."""
    ent = await _entity(client, gid)
    if ent is None:
        raise LookupError("not_member")
    names = {1: title_ or "General"}
    if getattr(ent, "forum", False):
        from telethon.tl.functions.channels import GetForumTopicsRequest
        res = await client(GetForumTopicsRequest(channel=ent, offset_date=None, offset_id=0, offset_topic=0, limit=100))
        for t in getattr(res, "topics", []) or []:
            if getattr(t, "title", None):
                names[t.id] = t.title
    topics: dict[int, dict] = {}
    got = [m async for m in client.iter_messages(ent, limit=SCAN_MAX)]
    for m in reversed(got):                              # eskisidan yangisiga (guruhdagi tartib)
        kind = _kind_of(m)
        if kind is None:
            continue
        tid = _topic_of(m)
        t = topics.setdefault(tid, {"id": tid, "title": names.get(tid) or f"Bo'lim {tid}", "on": True, "msgs": []})
        f = getattr(m, "file", None)
        t["msgs"].append({"id": m.id, "kind": kind, "size": getattr(f, "size", 0) or 0, "text": (m.message or "")[:4000],
                          "mime": getattr(f, "mime_type", "") or "", "fname": getattr(f, "name", "") or "", "m": m})
    order = list(names)                                  # guruhdagi tartib, keyin qolganlari
    return sorted(topics.values(), key=lambda t: (order.index(t["id"]) if t["id"] in order else len(order), t["id"])), \
        len(got) >= SCAN_MAX


def _folder(label: str) -> str:
    name = re.sub(r"\s+", " ", label).strip()[:FOLDER_MAX] or "Guruh"
    return name + " ·" if name.upper() in (PUSH_FOLDER, DOJIM_FOLDER) else name


def _done(ctx, gid: int) -> set:
    """Ko'chirilgan va ⏭ o'tkazilgan (tid bo'sh) xabarlar — qayta ko'rsatilmaydi (egasi, 2026-12-09: «to'xtatib, keyin
    qaytsam — boshidan pereslat qilyapti»)."""
    return {r["src"] for r in ctx.db.all("SELECT src FROM tpl_import WHERE src LIKE ?", (f"{gid}:%",))}


def _skipped(ctx, gid: int) -> set:
    return {r["src"] for r in ctx.db.all("SELECT src FROM tpl_import WHERE src LIKE ? AND tid=''", (f"{gid}:%",))}


MEDIA_WORDS = ("golos", "голос", "ovoz", "voice", "audio", "аудио", "кружок", "krujok", "video", "видео", "rasm", "фото",
               "photo")


def usable(t: dict) -> list[dict]:
    """Bo'limdagi shablon bo'ladigan xabarlar. Ovoz/video bo'limida (nomida «golos», «ovoz», «video»… bo'lsa yoki media
    ko'pchilik bo'lsa) matnlar — izoh, shablon emas (egasi, 2026-12-09: «golos guruhida textlar bor — golosdan golos
    olishi kerak, text emas»). Faqat matnli bo'lim — matnlari olinadi."""
    media = sum(1 for m in t["msgs"] if m["kind"] != "text")
    if media and (any(w in t["title"].lower() for w in MEDIA_WORDS) or media * 2 > len(t["msgs"])):
        return [m for m in t["msgs"] if m["kind"] != "text"]
    return t["msgs"]


# ───────────────────────── ekranlar
@screen("xi", "full")
async def import_home(ctx, r: Req):
    err = _ready(ctx, r)
    if err:
        return err
    a = r.args
    if len(a) >= 2 and a[0] == "g" and a[1].lstrip("-").isdigit():
        return await _group(ctx, r, int(a[1]), a[2] if len(a) >= 3 else "", a[3] if len(a) >= 4 else "")
    if a and a[0] in ("ok", "skip", "x", "go"):
        return _answer(r, a[0])
    ui.view(r, "xi")
    gs = groups(ctx)
    lines = [r.L("1) Botni shablonlar guruhingizga qo'shing (oddiy a'zo bo'lsa yetadi).",
                 "1) Добавьте бота в группу с шаблонами (достаточно обычным участником)."),
             r.L("2) Guruh shu ro'yxatda chiqadi — bosing.", "2) Группа появится в этом списке — нажмите."),
             r.L("3) Har bo'lim CRM'da o'sha nomli papka bo'ladi, har xabar — shablon.",
                 "3) Каждый раздел станет папкой в CRM с тем же названием, каждое сообщение — шаблоном."),
             r.L("<i>Guruhni botga ulangan akkauntlardan biri o'qiydi — o'sha akkaunt guruhda bo'lishi kerak.</i>",
                 "<i>Группу читает один из подключённых к боту аккаунтов — он должен быть в группе.</i>")]
    rows = [[("👥 " + (g["title"] or str(g["chat_id"]))[:36], f"xi:g:{g['chat_id']}")] for g in gs]
    if not gs:
        lines.append(r.L("Hali guruh yo'q — botni guruhga qo'shing.", "Групп пока нет — добавьте бота в группу."))
    rows.append([(r.L("‹ 📎 Shablonlar", "‹ 📎 Шаблоны"), "xt"), (r.L("⌂ Menyu", "⌂ Меню"), "m")])
    return ui.join(title("📥", r.L("GURUHDAN KO'CHIRISH", "ПЕРЕНОС ИЗ ГРУППЫ"), r.L("📎 Shablonlar", "📎 Шаблоны")), "",
                   card(lines)), kb(*rows)


def _reader(ctx, r: Req) -> list[tuple[int, object]]:
    out = []
    for acc, _n, online in _accounts(ctx, r):
        c = ctx.crm.client_of(acc) if online else None
        if c is not None:
            out.append((acc, c))
    return out


async def _scan(ctx, r: Req, gid: int) -> dict | str:
    g = ctx.db.one("SELECT * FROM bot_groups WHERE chat_id=?", (gid,))
    label = (g["title"] if g is not None else "") or str(gid)
    async with ui.lock(r.chat_id):
        await ui.show(ctx.bot, r.chat_id, ui.join(title("👥", h(label)), "", card([
            r.L("⏳ Guruh o'qilmoqda — bo'limlar va xabarlar…", "⏳ Читаю группу — разделы и сообщения…")])))
    why = ""
    for acc, client in _reader(ctx, r):
        try:
            topics, capped = await asyncio.wait_for(read_group(client, gid, label), SCAN_WAIT)
        except LookupError:
            continue
        except asyncio.TimeoutError:
            why = r.L("guruh juda katta — o'qib ulgurmadi", "группа слишком большая — не успел прочитать")
            continue
        except Exception as exc:
            log.warning("📥 guruhni o'qish (%s): %s", acc, type(exc).__name__)
            why = type(exc).__name__
            continue
        SCAN[r.uid] = {"gid": gid, "title": label, "acc": acc, "topics": topics, "capped": capped}
        return SCAN[r.uid]
    return why or r.L("botga ulangan akkauntlardan hech biri bu guruhda yo'q — akkauntni guruhga qo'shing",
                      "ни один подключённый аккаунт не состоит в группе — добавьте аккаунт в группу")


async def _group(ctx, r: Req, gid: int, act: str = "", arg: str = ""):
    sc = SCAN.get(r.uid)
    if sc is None or sc["gid"] != gid or act == "re":
        if JOB.get("uid") == r.uid:
            return r.L("⏳ Ko'chirish ketyapti — tugashini kuting yoki ⏹", "⏳ Идёт перенос — дождитесь или ⏹")
        sc = await _scan(ctx, r, gid)
        if isinstance(sc, str):
            ui.view(r, f"xi:g:{gid}")
            return ui.join(title("👥", r.L("GURUH", "ГРУППА")), "", card([f"⚠️ {h(sc)}"])), \
                kb([(r.L("🔄 Qayta urinish", "🔄 Ещё раз"), f"xi:g:{gid}:re")], nav(r, "xi"))
    if act == "t" and arg.isdigit() and int(arg) < len(sc["topics"]):
        t = sc["topics"][int(arg)]
        t["on"] = not t["on"]
    elif act == "us" and JOB.get("uid") != r.uid:        # ⏭ o'tkazilganlar yana ko'rsatilsin
        ctx.db.run("DELETE FROM tpl_import WHERE src LIKE ? AND tid=''", (f"{gid}:%",))
    elif act in ("auto", "hand"):
        if JOB:
            return r.L("⏳ Boshqa ko'chirish ketyapti", "⏳ Уже идёт перенос")
        if not any(t["on"] for t in sc["topics"]):
            return r.L("⚠️ Bo'lim tanlanmagan", "⚠️ Не выбран ни один раздел")
        _start(ctx, r, sc, act == "hand")
        return None
    ui.view(r, f"xi:g:{gid}")
    done, skipped = _done(ctx, gid), _skipped(ctx, gid)
    lines = [f"📲 {r.L('O‘qiydi', 'Читает')}: {h(_acc_name(ctx, r, sc['acc']).removeprefix('📲 '))}"]
    total = new = sk = notes = 0
    for t in sc["topics"]:
        use = usable(t)
        n = len(use)
        k = sum(1 for m in use if f"{gid}:{m['id']}" in done)
        total += n if t["on"] else 0
        new += (n - k) if t["on"] else 0
        sk += sum(1 for m in use if f"{gid}:{m['id']}" in skipped) if t["on"] else 0
        notes += (len(t["msgs"]) - n) if t["on"] else 0
    lines.append(r.L(f"Tanlangan bo'limlarda: <b>{total}</b> ta shablon, qolgani — <b>{new}</b>",
                     f"В выбранных разделах: <b>{total}</b> шаблонов, осталось — <b>{new}</b>")
                 + (r.L(f" (⏭ o'tkazilgan: {sk})", f" (⏭ пропущено: {sk})") if sk else ""))
    if notes:
        lines.append(r.L(f"✏️ Ovoz/video bo'limlaridagi {notes} ta matn olinmaydi — ular izoh.",
                         f"✏️ {notes} текстов в разделах с голосовыми/видео не берутся — это пояснения."))
    if sc.get("capped"):
        lines.append(r.L(f"⚠️ Guruh katta — oxirgi {SCAN_MAX} ta xabar o'qildi.",
                         f"⚠️ Группа большая — прочитаны последние {SCAN_MAX} сообщений."))
    running = JOB.get("uid") == r.uid
    if running:
        lines.append(r.L("⏳ Ko'chirish ketyapti.", "⏳ Идёт перенос."))
    lines.append(r.L("<i>Bo'limni bosing — ✅ ko'chiriladi / ⚪ yo'q. ✍️ — bot har birini sizga yuboradi, ko'rib-eshitib "
                     "nom berasiz. ⚡ — hammasi birdan, nomi yozuvidan.</i>", "<i>Нажмите раздел — ✅ переносится / ⚪ нет. "
                     "✍️ — бот присылает каждый, вы смотрите и называете. ⚡ — все сразу, название из подписи.</i>"))
    rows = []
    for i, t in enumerate(sc["topics"]):
        use = usable(t)
        k = sum(1 for m in use if f"{gid}:{m['id']}" in done)
        rows.append([(("✅ " if t["on"] else "⚪ ") + f"📁 {t['title'][:26]} · {len(use)}"
                      + (f" (✔️{k})" if k else ""), f"xi:g:{gid}:t:{i}")])
    if not sc["topics"]:
        lines.append(r.L("Guruhda shablon bo'ladigan xabar topilmadi.", "В группе нет сообщений для шаблонов."))
    if running and JOB.get("hand"):                      # boshqa bo'limga chiqib ketgan bo'lsa — o'sha joyidan davom
        rows.append([(r.L("▶️ Davom ettirish", "▶️ Продолжить"), "xi:go")])
    if running:
        rows.append([(r.L("⏹ Ko'chirishni to'xtatish", "⏹ Остановить перенос"), "xi:x")])
    elif new:
        rows.append([(r.L("✍️ Birma-bir: ko'rib, nom berib", "✍️ По одному: смотрю и называю"), f"xi:g:{gid}:hand")])
        rows.append([(r.L("⚡ Hammasini birdan (avtomatik nom)", "⚡ Все сразу (авто-названия)"), f"xi:g:{gid}:auto")])
    if not running and skipped:
        rows.append([(r.L(f"↩️ O'tkazilganlar yana chiqsin ({len(skipped)})", f"↩️ Вернуть пропущенные ({len(skipped)})"),
                      f"xi:g:{gid}:us")])
    if not running:
        rows.append([(r.L("🔄 Qayta o'qish", "🔄 Перечитать"), f"xi:g:{gid}:re")])
    rows.append(nav(r, "xi"))
    return ui.join(title("👥", h(sc["title"]), r.L("📥 guruhdan CRM'ga", "📥 из группы в CRM")), "", card(lines)), kb(*rows)


# ───────────────────────── ko'chirish (fonda; panel o'z joyida yangilanadi)
def _answer(r: Req, what: str):
    fut = JOB.get("fut")
    if JOB.get("uid") != r.uid:
        return r.L("⚠️ Ko'chirish ketmayapti", "⚠️ Перенос не идёт")
    if what == "x":
        JOB["stop"] = True
    if fut is not None and not fut.done():
        fut.set_result((what, ""))
    return None


@on_input("xiname", "full")
async def name_in(ctx, r: Req):
    name = re.sub(r"\s+", " ", (r.text or "")).strip()
    if not name or len(name) > 80 or (r.message is not None and not r.message.text):
        return r.L("⚠️ Nomni matn bilan yozing (1–80 belgi)", "⚠️ Напишите название текстом (1–80 символов)")
    fut = JOB.get("fut")
    if JOB.get("uid") != r.uid or fut is None or fut.done():
        ui.WAIT.pop(r.uid, None)
        return r.L("⚠️ Nom hozir kutilmayapti", "⚠️ Название сейчас не ожидается")
    fut.set_result(("name", name))
    return None


def _start(ctx, r: Req, sc: dict, hand: bool) -> None:
    chat, uid, lang = r.chat_id, r.uid, r.lang
    L = (lambda uz, ru: ru if lang == "ru" else uz)
    gid = sc["gid"]
    JOB.clear()
    JOB.update(uid=uid, stop=False, fut=None, hand=hand)
    st = {"ok": 0, "skip": 0, "fail": 0, "why": "", "mirror": None, "cur": "", "last_edit": 0.0}
    done = _done(ctx, gid)
    todo = [(t, m) for t in sc["topics"] if t["on"] for m in usable(t) if f"{gid}:{m['id']}" not in done]
    big = sum(1 for _t, m in todo if m["size"] > BIN_MAX)      # CRM'ga sig'maydi — nom ham so'ralmaydi
    todo = [(t, m) for t, m in todo if m["size"] <= BIN_MAX]
    if big:
        st.update(fail=big, big=big, why=L("fayl 50 MB dan katta", "файл больше 50 МБ"))
    num = {}                                             # har bo'limda tartib raqami (nom taklifi uchun)
    for t in sc["topics"]:
        for i, m in enumerate(t["msgs"], 1):
            num[(t["id"], m["id"])] = i
    stop_kb = kb([(L("⏹ To'xtatish", "⏹ Остановить"), "xi:x")])

    async def panel(force: bool = False, extra: str = "") -> None:
        if not force and time.monotonic() - st["last_edit"] < EDIT_GAP:
            return
        st["last_edit"] = time.monotonic()
        k = st["ok"] + st["skip"] + st["fail"] - st.get("big", 0)
        lines = [L(f"⏳ Ko'chirilmoqda: <b>{k}</b>/{len(todo)}", f"⏳ Переношу: <b>{k}</b>/{len(todo)}")
                 + (f" · ✖️ {st['fail'] - st.get('big', 0)}" if st["fail"] > st.get("big", 0) else ""), f"📁 {h(st['cur'])}"] + ([extra] if extra else [])
        async with ui.lock(chat):
            await ui.show(ctx.bot, chat, ui.join(title("📥", h(sc["title"])), "", card(lines)), stop_kb)

    got: dict[int, bytes] = {}                           # akkaunt yuklab olgan fayl (bittasi) — CRM'ga qayta yuklanmaydi

    async def grab(client, m: dict) -> bytes:
        if m["kind"] == "text":
            return b""
        if m["id"] not in got:
            got.clear()
            got[m["id"]] = await client.download_media(m["m"], file=bytes) or b""
        return got[m["id"]]

    async def show_item(client, m: dict) -> list[int]:
        """✍️ shablon bo'ladigan narsaning o'zi — egasi ko'rib, eshitib nom beradi (egasi, 2026-12-09). Avval guruhdan
        nusxa; bot ko'chira olmasa (guruhda nusxa olish yopiq va h.k.) — akkaunt yuklab oladi, bot faylning o'zini
        yuboradi. U ham bo'lmasa — hech bo'lmasa turi va yozuvi. -> chatga ketgan xabarlar (nom berilgach o'chadi)."""
        try:
            return _ids(await ctx.bot.copy_message(chat, gid, m["id"]))
        except Exception as exc:
            log.info("📥 guruhdan nusxa bo'lmadi: %s", type(exc).__name__)
        try:
            return await send_raw(ctx.bot, chat, m, await grab(client, m))
        except Exception as exc:
            log.info("📥 faylni ko'rsatib bo'lmadi: %s", type(exc).__name__)
        cap = " ".join((m["text"] or "").split())[:300]
        return _ids(await ctx.bot.send_message(chat, _kind_l(lang, m["kind"]) + (f": {cap}" if cap else ""),
                                               parse_mode=None))

    async def ask_name(client, t: dict, m: dict, sug: str, k: int) -> tuple[str, str]:
        """✍️ xabarni ko'rsatadi va nom kutadi -> (ok|skip|x|name, nom)."""
        shown = await show_item(client, m)
        fut = asyncio.get_running_loop().create_future()
        JOB["fut"] = fut
        ui.WAIT[uid] = {"act": "xiname", "data": {}, "back": f"xi:g:{gid}"}
        text = ui.join(title("✍️", L(f"NOM {k}/{len(todo)}", f"НАЗВАНИЕ {k}/{len(todo)}"), f"📁 {h(t['title'])}"), "",
                       card([L(f"👆 Yuqoridagi {_kind_l(lang, m['kind'])} — CRM'ga shu ketadi. Ko'rib, eshitib "
                               "<b>nomini yozing</b>.", f"👆 Выше — {_kind_l(lang, m['kind'])}: это уйдёт в CRM. "
                               "Посмотрите, послушайте и <b>напишите название</b>."),
                             L("Yoki: ✅ taklif qilingan nom · ⏭ bu kerak emas · ⏹ to'xtatish.",
                               "Или: ✅ предложенное название · ⏭ не нужен · ⏹ остановить.")]))
        markup = kb([(f"✅ «{sug[:30]}»", "xi:ok")], [(L("⏭ O'tkazish", "⏭ Пропустить"), "xi:skip"),
                                                    (L("⏹ To'xtatish", "⏹ Остановить"), "xi:x")])
        async with ui.lock(chat):
            await ui.show(ctx.bot, chat, text, markup, fresh=True)
        try:
            return await asyncio.wait_for(fut, NAME_WAIT)
        except asyncio.TimeoutError:
            JOB["stop"] = True
            return "x", ""
        finally:
            JOB["fut"] = None
            if (ui.WAIT.get(uid) or {}).get("act") == "xiname":
                ui.WAIT.pop(uid, None)
            await wipe(ctx.bot, chat, shown)              # egasi: «nom beryapman, keyin u chatda turibdi — toza tursin»

    async def job():
        tok = NO_PIN.set(False)
        try:
            client = ctx.crm.client_of(sc["acc"])
            acc = ctx.crm_pusher.account()
            s = ctx.crm.session(acc, pin_asker(ctx, chat, uid, lang, _acc_name(ctx, NS_R(lang), acc).removeprefix("📲 ")))
            folders: dict[int, str] = {}
            errors = 0
            for k, (t, m) in enumerate(todo, 1):
                if JOB.get("stop"):
                    break
                st["cur"] = t["title"]
                sug = suggest(m["kind"], m["text"], t["title"], num[(t["id"], m["id"])])
                name = sug
                if hand:
                    what, val = "go", ""
                    while what == "go":                   # ▶️ Davom ettirish — o'sha xabar qaytadan ko'rsatiladi
                        what, val = await ask_name(client, t, m, sug, k)
                    if what == "x" or JOB.get("stop"):
                        break
                    if what == "skip":                    # eslab qolinadi — keyingi safar qayta chiqmaydi
                        st["skip"] += 1
                        ctx.db.run("INSERT OR REPLACE INTO tpl_import(src, tid, folder, ts) VALUES(?,'','',?)",
                                   (f"{gid}:{m['id']}", int(time.time())))
                        continue
                    name = val if what == "name" else sug
                    await panel(True)
                else:
                    await panel()
                try:
                    data = await grab(client, m)
                    p = {"kind": m["kind"], "text": m["text"], "data": data or b"",
                         "mime": m["mime"] or {"voice": "audio/ogg", "round": "video/mp4", "video": "video/mp4",
                                               "photo": "image/jpeg"}.get(m["kind"], "application/octet-stream"),
                         "name": m["fname"] or {"round": "round.mp4", "video": "video.mp4", "photo": "photo.jpg"}.get(
                             m["kind"], "")}
                    if m["kind"] != "text" and not p["data"]:
                        raise CrmError(L("guruhdan fayl olinmadi", "файл из группы не получен"))
                    async with _TLOCK:
                        if t["id"] not in folders:
                            folders[t["id"]] = await s.ensure_folder(_folder(t["title"]))
                        tid, _k = await _put(s, folders[t["id"]], name, p)
                except Exception as exc:
                    st["fail"] += 1
                    errors += 1
                    st["why"] = _crm_err(NS_R(lang), exc).removeprefix("⚠️ ")
                    if errors >= 3:                           # ketma-ket 3 ta — CRM'da muammo, davom etish befoyda
                        st["broke"] = True
                        break
                    continue
                errors = 0
                ctx.db.run("INSERT OR REPLACE INTO tpl_import(src, tid, folder, ts) VALUES(?,?,'',?)",
                           (f"{gid}:{m['id']}", tid, int(time.time())))   # papka nomi bazaga yozilmaydi
                st["ok"] += 1
                mr = await mirror_add(ctx, NS_R(lang), folders[t["id"]], name, p, tid)
                if mr is not None:
                    st["mirror"] = mr if mr else (st["mirror"] or "")
        except Exception as exc:
            log.exception("📥 guruhdan ko'chirish")
            st["why"] = type(exc).__name__
        finally:
            NO_PIN.reset(tok)
            stopped = bool(JOB.get("stop"))
            JOB.clear()
            if (ui.WAIT.get(uid) or {}).get("act") == "xiname":
                ui.WAIT.pop(uid, None)
        head = (L("⏹ To'xtatildi", "⏹ Остановлено") if stopped else
                L("⚠️ To'xtadi — CRM ketma-ket rad etdi", "⚠️ Остановлено — CRM отказал подряд") if st.get("broke") else
                L("✅ Tayyor", "✅ Готово"))
        lines = [head + L(f": ko'chirildi <b>{st['ok']}</b>", f": перенесено <b>{st['ok']}</b>")]
        if st["skip"]:
            lines.append(L(f"⏭ O'tkazildi: {st['skip']}", f"⏭ Пропущено: {st['skip']}"))
        if st["fail"]:
            lines.append(L(f"✖️ Bo'lmadi: {st['fail']}", f"✖️ Не вышло: {st['fail']}") + (f" — {h(st['why'])}" if st["why"]
                                                                                          else ""))
        mn = _mnote(NS_R(lang), st["mirror"])
        if mn:
            lines.append(mn)
        lines.append(L("Nomini 📎 Shablonlar'da ✏️ bilan o'zgartirsa bo'ladi. Qayta bosilsa — faqat yangilari ko'chadi.",
                       "Название можно поменять в 📎 Шаблоны через ✏️. Повторно — перенесутся только новые."))
        if "PIN" in st["why"] or "CRM" in st["why"]:
            lines.append(L(*CRM_FIX))
        async with ui.lock(chat):
            await ui.show(ctx.bot, chat, ui.join(title("📥", h(sc["title"])), "", card(lines)),
                          kb([(L("📎 Shablonlar", "📎 Шаблоны"), "xt"), (L("👥 Guruhga", "👥 К группе"), f"xi:g:{gid}")],
                             [(L("⌂ Menyu", "⌂ Меню"), "m")]), fresh=hand)
    ui.bg(job())


DEF_NAME = {"voice": "voice.ogg", "round": "round.mp4", "video": "video.mp4", "photo": "photo.jpg", "file": "file"}


def _ids(*msgs) -> list[int]:
    return [i for i in (getattr(x, "message_id", None) for x in msgs) if isinstance(i, int)]


async def wipe(bot, chat: int, ids: list[int]) -> None:
    """Vaqtincha ko'rsatilgan xabarlar o'chadi — chat toza tursin."""
    for mid in ids:
        try:
            await bot.delete_message(chat, mid)
        except Exception:
            pass


async def send_raw(bot, chat: int, m: dict, data: bytes) -> list[int]:
    """Guruhdagi xabarning o'zi — akkaunt yuklab olgan fayl bilan (bot guruhdan nusxa ola olmaganda). -> xabarlar."""
    from aiogram.types import BufferedInputFile
    cap = (m["text"] or "").strip()
    if m["kind"] == "text":
        return _ids(await bot.send_message(chat, cap[:4096], parse_mode=None))
    if not data:
        raise ValueError("fayl yo'q")
    f = BufferedInputFile(data, filename=m["fname"] or DEF_NAME.get(m["kind"], "file"))
    kw = {"caption": cap[:1024] or None, "parse_mode": None}
    kind, mime = m["kind"], (m["mime"] or "").lower()
    if kind == "voice" and (not mime or "ogg" in mime or "opus" in mime):
        return _ids(await bot.send_voice(chat, f, **kw))
    if kind == "voice":
        return _ids(await bot.send_audio(chat, f, **kw))
    if kind == "round":
        out = _ids(await bot.send_video_note(chat, f))
        if cap:                                          # кружок'da yozuv bo'lmaydi — undan keyin
            out += _ids(await bot.send_message(chat, cap[:4096], parse_mode=None))
        return out
    if kind == "video":
        return _ids(await bot.send_video(chat, f, **kw))
    if kind == "photo":
        return _ids(await bot.send_photo(chat, f, **kw))
    return _ids(await bot.send_document(chat, f, **kw))


def _kind_l(lang: str, k: str) -> str:
    return _kind(NS_R(lang), k)


class NS_R:
    """Fondagi ish uchun tilni biladigan kichik Req o'rnini bosuvchi (r.L)."""

    def __init__(self, lang: str):
        self.lang = lang

    def L(self, uz: str, ru: str) -> str:
        return ru if self.lang == "ru" else uz
