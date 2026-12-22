"""🌐 CRM (Telegram mini app ichidagi CRM) bilan ishlash — xodim akkaunti nomidan, xodim telefonda qilgandek.

Egasi (2026-12-08): «avto push ishlamaydi — vaqtincha bot qilsin, sherigim ikkalamizga; shablonlarga video, ovoz qo'shish
kerak; Push shablonlari oddiy shablonlarga aralashmasin — alohida». Shuning uchun:
* kirish — 🔍 CRM'ni o'rganishdagi kabi (Telegram ruxsati + qurilma kaliti; yangi qurilmaga PIN — egasi botga yozadi);
* shablonlar — CRM'dagi alohida «PUSH» papkasiga (fayl: /chats/templates/files, shablon: /chats/templates);
* chatlar ro'yxati — faqat chat ID, oxirgi xabar vaqti, o'qilmaganlar soni. Xabar matni, ism, raqam O'QILMAYDI;
  lid statuslari — CRM'dagi «Статус» filtrining nomlari (lidning o'zi haqida hech narsa emas);
* yuborish — xodim shablonni chatga yuborgandagidek (/chats/<chat>/catalog/send), har yuborish o'z kaliti bilan
  (bir xil kalit — CRM ikki marta yubormaydi);
* til (egasi, 2026-12-08: «nima yuborsam — o'sha tilda ketsin; tilni adashib o'zgartirsam ham o'zbekcha ketsin»):
  shablonning rus va o'zbek matni — egasi yozganining o'zi (tarjima yo'q), shuning uchun chat qaysi tilda bo'lsa ham
  aynan o'sha matn ketadi.
"""
from __future__ import annotations

import asyncio
import base64
import contextvars
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import time
import uuid
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit

from . import crm_probe as CP

log = logging.getLogger("crm")

PUSH_FOLDER = "PUSH"                       # Push shablonlari papkasi (oddiy shablonlardan alohida)
KINDS = ("voice", "round", "video", "photo", "file", "text")
TIMEOUT = 120                              # fayl yuklash uzoq bo'lishi mumkin
LIST_MAX = 300                             # CRM chatlar ro'yxati bir so'rovda shuncha chatgacha beradi (sahifasi yo'q)
SLOW_CALL = 2.0                            # shundan uzoq CRM so'rovi logga yoziladi (faqat yo'l, lid ma'lumoti yo'q)
BIN_MAX = 50 * 1024 * 1024                 # 👁 shablon fayli shundan katta bo'lsa olinmaydi (Telegram bot yubora olmaydi)
BIG = "fayl 50 MB dan katta — Telegram bot yubora olmaydi"
REFUSED = (409, 422)                       # CRM: «bu matn shu holicha ketmaydi» (chats.js) — til yo'li mos kelmadi


NO_PIN: contextvars.ContextVar = contextvars.ContextVar("crm_no_pin", default=False)   # panel ekrani: PIN so'ralmasin


# 🔐 CRM PIN'i eslab qolinadi (egasi, 2026-12-09: «pinni ko'p so'rayabdi, uni eslab qolsin»): CRM seansi 2 soat
# ishlatilmasa yopiladi va qayta kirishda PIN so'raydi — bot uni o'zi kiritadi. Bazada ochiq yozilmaydi: bot
# tokenidan olingan kalit bilan shifrlanadi (💾 zaxira nusxadan PIN o'qib bo'lmaydi). Hech qayerga log qilinmaydi.
def _pin_secret() -> bytes:
    return hashlib.sha256(("rdcontrol-crm-pin:" + (os.environ.get("BOT_TOKEN") or "")).encode()).digest()


def seal(pin: str) -> str:
    key = _pin_secret()
    return "v1:" + base64.b64encode(bytes(b ^ key[i % len(key)] for i, b in enumerate(pin.encode()))).decode()


def unseal(blob: str) -> str:
    """Saqlangan PIN (bo'lmasa yoki ochilmasa — bo'sh: token o'zgargan bo'lsa PIN qaytadan so'raladi)."""
    if not (blob or "").startswith("v1:"):
        return ""
    try:
        raw = base64.b64decode(blob[3:])
        key = _pin_secret()
        pin = bytes(b ^ key[i % len(key)] for i, b in enumerate(raw)).decode()
    except Exception:
        return ""
    return pin if len(pin) == 6 and pin.isdigit() else ""


# ⏱ Avto-dojim 2-matni (egasi, 2026-12-09: «shablon qilmasdan qilsa bo'lmaydimi») — CRM'da shablon emas, bot bazasida;
# ochiq yozilmaydi (egasi: «server va GitHub'da ko'rinmasin»): bot tokenidan olingan kalit bilan shifrlanadi
# (HMAC-SHA256 oqimi + tekshiruv belgisi). Token o'zgarsa — ochilmaydi (bo'sh), matn qayta yoziladi.
def _text_keys() -> tuple[bytes, bytes]:
    base = hashlib.sha256(("rdcontrol-dojim-text:" + (os.environ.get("BOT_TOKEN") or "")).encode()).digest()
    return hmac.new(base, b"enc", hashlib.sha256).digest(), hmac.new(base, b"mac", hashlib.sha256).digest()


def _stream(key: bytes, nonce: bytes, n: int) -> bytes:
    return b"".join(hmac.new(key, nonce + i.to_bytes(4, "big"), hashlib.sha256).digest() for i in range((n + 31) // 32))


def seal_text(text: str) -> str:
    ek, mk = _text_keys()
    nonce, data = secrets.token_bytes(16), text.encode()
    ct = bytes(a ^ b for a, b in zip(data, _stream(ek, nonce, len(data))))
    return "t1:" + base64.b64encode(nonce + hmac.new(mk, nonce + ct, hashlib.sha256).digest()[:16] + ct).decode()


def unseal_text(blob: str) -> str:
    if not (blob or "").startswith("t1:"):
        return ""
    try:
        raw = base64.b64decode(blob[3:])
        nonce, tag, ct = raw[:16], raw[16:32], raw[32:]
        ek, mk = _text_keys()
        if len(nonce) != 16 or not hmac.compare_digest(tag, hmac.new(mk, nonce + ct, hashlib.sha256).digest()[:16]):
            return ""
        return bytes(a ^ b for a, b in zip(ct, _stream(ek, nonce, len(ct)))).decode()
    except Exception:
        return ""


SHIFT_ACTS = {"start": "on", "resume": "on", "pause": "paused", "end": "off"}   # tugma -> keyingi holat


class CrmError(Exception):
    """CRM rad etdi yoki ulanib bo'lmadi — xabar egaga ko'rsatiladi. status — CRM javobi kodi (bo'lsa)."""

    def __init__(self, text: str = "", status: int = 0):
        super().__init__(text)
        self.status = status


class NoChats(CrmError):
    """CRM'da birorta chat yo'q — shablonlar katalogini ochadigan chat yo'q."""


def _short_path(path: str) -> str:
    """Logga: yo'l (chat/shablon raqamlari «…») va faqat papka/status — lid ma'lumoti yozilmaydi."""
    base, _, q = path.partition("?")
    base = re.sub(r"/(?=[^/]*\d)[^/]+", "/…", base)
    keep = [kv for kv in q.split("&") if kv.split("=")[0] in ("folder", "status") and not kv.endswith("=")]
    return base + ("?" + "&".join(keep) if keep else "")


class _Expired(Exception):
    """CRM seansi tugagan (qayta kirish kerak)."""


def _why(j) -> str:
    """CRM rad etish sababi: {"message": …}, {"detail": "…"} yoki {"detail": {"message"|"code"|"error": …}}."""
    if not isinstance(j, dict):
        return ""
    d = j.get("detail")
    if isinstance(d, dict):
        d = d.get("message") or d.get("code") or d.get("error") or ""
    elif isinstance(d, list):                               # tekshiruv xatolari: [{"msg": …}]
        d = "; ".join(str(x.get("msg") or "") for x in d if isinstance(x, dict))
    return " ".join(str(j.get("message") or d or j.get("error") or "").split())[:160]


def _ts(v) -> int:
    try:
        x = float(v or 0)
    except ValueError:
        return 0
    return int(x / 1000) if x > 1e12 else int(x)          # millisekund bo'lsa — soniyaga


class _Rows(HTMLParser):
    """Chatlar ro'yxati: <a class="crow" data-chat data-at data-unread> belgilari va oxirgi xabar kimniki (✓ belgisi —
    bizniki). Oxirgi xabarning qisqa ko'rinishi faqat ⏱ Avto-dojim so'rasa olinadi (pv=True): egasining matni bilan
    solishtiriladi va tashlab yuboriladi — hech qayerga yozilmaydi (egasi, 2026-12-09: «faqat shu matnni ko'rishi kerak»).
    Lid kodi (CRM'dagi «код» — ⏱ «✅ Yuborildi» xabari va bosh menyu uchun) — faqat xotirada. Ism, raqam, teglar
    o'qilmaydi. «gone» — lid chatni o'chirgan yoki bloklagan (CRM'ning data-gone belgisi; xabar unga yetmaydi).
    «cover» — qatorda «o'rin bosish» belgisi bor: hamkasb yo'qligida lid bizga vaqtincha o'tgan («Передан на время»),
    u qaytsa lid unga qaytadi (egasi, 2026-12-22: «bugun o'rin bosish bo'lib keldimi — Push boshqalarga qanday ketsa,
    unga ham shunday ketsin»). Faqat qisqa belgilar (teg, chip) tekshiriladi — ism va xabar emas; matn saqlanmaydi.
    «own» — CRM'ning data-own belgisi (o'z ish chati; faqat jurnaldagi son uchun)."""

    SKIP = {"tagx", "pk", "un", "pinb"}                     # teglar, belgilar — matn emas
    NOCHIP = {"nm", "pv", "tm", "tnum", "letters", "av", "body", "l0", "pk", "un", "wait", "dot", "err", "ti", "tick",
              "pinb", "read"}                               # ism, xabar, vaqt, ikonkalar — belgi emas
    CHIP_TAGS = ("span", "b", "i", "em", "small", "mark")
    VOID = ("img", "br", "input", "source", "wbr", "hr", "meta", "link")
    # «o'rin bosish» belgisi — CRM tili o'zbekcha (lotin/kirill) yoki ruscha bo'lishi mumkin
    COVER = ("o'rin bos", "ўрин бос", "урин бос", "на время", "временн", "замен", "подмен", "замещ", "cover")

    def __init__(self, pv: bool = False):
        super().__init__(convert_charrefs=True)
        self.rows: list[dict] = []
        self.want_pv = pv
        self.cur: dict | None = None
        self.span = self.skip = self.bold = 0
        self.text: list[str] = []
        self.btext: list[str] = []
        self.chip, self.chip_ok, self.ctext = 0, False, []

    @staticmethod
    def _norm(s: str) -> str:
        s = s.lower()
        for ch in "’‘ʻʼ`´′":
            s = s.replace(ch, "'")
        return " ".join(s.split())

    def handle_starttag(self, tag, attrs):
        d = {k: (v or "") for k, v in attrs}
        cls = d.get("class", "").split()
        if tag == "a":
            self.cur = None
            if "crow" not in cls or "tplrow" in cls or not d.get("data-chat"):
                return
            try:
                unread = int(float(d.get("data-unread") or 0))
            except ValueError:
                unread = 0
            self.cur = {"chat": d["data-chat"], "at": _ts(d.get("data-at")), "unread": unread,
                        "pinned": "data-pinned" in d, "out": False, "code": d.get("data-code", "").strip()[:40],
                        # lid chatni o'chirgan yoki botni bloklagan — CRM shunday belgilaydi (xabar yetmaydi)
                        "gone": bool(d.get("data-gone")), "cover": False, "own": "data-own" in d}
            if self.want_pv:
                self.cur.update(pv="", pvb="")
            self.span = self.skip = self.bold = 0
            self.chip, self.chip_ok, self.ctext = 0, False, []
            self.rows.append(self.cur)
            return
        if self.cur is None:
            return
        if tag not in self.VOID:
            if self.chip:                                   # belgi ichida: ism/xabar bo'lsa — bu belgi emas
                self.chip += 1
                if self.NOCHIP & set(cls):
                    self.chip_ok = False
            elif tag in self.CHIP_TAGS and cls and not (self.NOCHIP & set(cls)):
                self.chip, self.chip_ok, self.ctext = 1, True, [d.get("title", ""), " "]
        if tag == "i" and "tick" in cls:
            self.cur["out"] = True                          # ✓ — oxirgi xabar bizniki
        if not self.want_pv:
            return
        if tag == "span":
            if self.span:
                self.span += 1
                if self.skip or self.SKIP & set(cls):
                    self.skip += 1
            elif "pv" in cls:
                self.span, self.text, self.btext = 1, [], []
        elif tag == "b" and self.span and not self.skip:
            self.bold += 1

    def handle_endtag(self, tag):
        if tag == "a":
            self.cur = None
            self.span = self.skip = self.bold = 0
            self.chip, self.chip_ok, self.ctext = 0, False, []
            return
        if self.cur is None:
            return
        if self.chip and tag not in self.VOID:
            self.chip -= 1
            if not self.chip:
                t = self._norm("".join(self.ctext))
                if self.chip_ok and len(t) <= 80 and any(k in t for k in self.COVER):
                    self.cur["cover"] = True                # faqat ha/yo'q — matn saqlanmaydi
                self.ctext = []
        if not self.span:
            return
        if tag == "span":
            if self.skip:
                self.skip -= 1
            self.span -= 1
            if not self.span:
                self.cur["pv"] = " ".join("".join(self.text).split())
                self.cur["pvb"] = " ".join("".join(self.btext).split())
        elif tag == "b" and self.bold:
            self.bold -= 1

    def handle_data(self, data):
        if self.cur is not None and self.chip:
            self.ctext.append(data)
        if self.cur is not None and self.span and not self.skip:
            self.text.append(data)
            if self.bold:
                self.btext.append(data)


class _Tpls(HTMLParser):
    """Papkadagi shablonlar: <article class="tpl-item" data-t data-title data-kind data-version data-desc data-ru data-uz
    data-stage data-edit> — ID, nom, tur va CRM'ning o'z «Изменить» oynasi yuboradigan maydonlar (nom o'zgartirilganda
    qolganlari aynan shunday qaytariladi). data-edit — o'zimizniki (o'zgartirish, o'chirish mumkin). url — shablon
    ichidagi <audio|video|img|source src> (yoki <a href>) fayl manzili: CRM sahifada qaysi manzildan ko'rsatsa, bot ham
    faylni o'shandan oladi (egasi, 2026-12-09: taxmin qilingan manzil haqiqiy CRM'da 404 bergan)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items: list[dict] = []
        self._in = False

    def handle_starttag(self, tag, attrs):
        d = {k: (v or "") for k, v in attrs}
        if tag == "article" and "tpl-item" in d.get("class", "").split() and d.get("data-t"):
            self.items.append({"id": d["data-t"], "title": d.get("data-title", ""), "kind": d.get("data-kind", ""),
                               "version": d.get("data-version", ""), "desc": d.get("data-desc", ""),
                               "ru": d.get("data-ru", ""), "uz": d.get("data-uz", ""), "stage": d.get("data-stage", ""),
                               "edit": "data-edit" in d, "parts": d.get("data-parts", ""), "url": ""})
            self._in = True
            return
        if self._in and tag in ("audio", "video", "source", "img", "a") and not self.items[-1]["url"]:
            u = (d.get("href") if tag == "a" else d.get("src")) or ""
            if "/media" in u and u.startswith("/") and not u.startswith("//"):
                self.items[-1]["url"] = u

    def handle_endtag(self, tag):
        if tag == "article":
            self._in = False


class _Statuses(HTMLParser):
    """Lid statuslari: chatlar sahifasidagi <select id="lstatus"> variantlari — (qiymat, nomi)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items: list[tuple[str, str]] = []
        self._in = False
        self._opt = None

    def handle_starttag(self, tag, attrs):
        d = {k: (v or "") for k, v in attrs}
        if tag == "select":
            self._in = d.get("id") == "lstatus" or (d.get("name") == "status" and not self.items)
        elif tag == "option" and self._in:
            self._opt = [d.get("value", ""), ""]

    def handle_data(self, data):
        if self._opt is not None:
            self._opt[1] += data

    def handle_endtag(self, tag):
        if tag == "option" and self._opt is not None:
            v, label = self._opt[0], " ".join(self._opt[1].split())
            if v and all(v != x for x, _l in self.items):
                self.items.append((v, label or v))
            self._opt = None
        elif tag == "select":
            self._in = False


def parse_statuses(html: str) -> list[tuple[str, str]]:
    p = _Statuses()
    p.feed(html)
    p.close()
    return p.items


def parse_rows(html: str, pv: bool = False) -> list[dict]:
    p = _Rows(pv)
    p.feed(html)
    p.close()
    seen, out = set(), []
    for r in p.rows:                                        # bir chat ikki joyda (pin) bo'lsa — bittasi
        if r["chat"] not in seen:
            seen.add(r["chat"])
            out.append(r)
    return out


def parse_templates(html: str) -> list[dict]:
    p = _Tpls()
    p.feed(html)
    p.close()
    return p.items


def _cat_item(it: dict) -> dict:
    """CRM katalogidagi bitta shablon — papka sahifasidagi (_Tpls) bilan bir xil ko'rinishga."""
    kind = str(it.get("kind") or "text")
    parts = it.get("parts") or []
    if not isinstance(parts, list):
        parts = [x for x in str(parts).replace(";", ",").split(",") if x.strip()]
    ptexts = [str(p.get("ru") or p.get("uz") or "") for p in parts if isinstance(p, dict) and p.get("kind") != "voice"]
    wait = 0                                              # zanjir: qismlar orasidagi pauzalar (ms) — oxirgisi shuncha keyin
    for p in parts[1:]:
        try:
            wait += max(0, int(float(p.get("pause") or 0))) if isinstance(p, dict) else 0
        except (TypeError, ValueError):
            pass
    return {"wait": wait // 1000, "id": str(it.get("id") or ""), "title": str(it.get("title") or ""), "kind": kind,
            "version": str(it.get("version") if it.get("version") is not None else ""), "desc": str(it.get("desc") or ""),
            "ru": str(it.get("ru") or ""), "uz": str(it.get("uz") or ""), "stage": str(it.get("stage") or ""),
            "edit": bool(it.get("edit")), "url": str(it.get("url") or ""),
            "parts": ",".join(str(p.get("id") or k) if isinstance(p, dict) else str(p).strip()
                              for k, p in enumerate(parts, 1)),
            "ptexts": [x for x in ptexts if x.strip()], "scope": str(it.get("scope") or "own"),
            "folder": str(it.get("folder") or ""), "grade": str(it.get("grade") or "both"), "pin": bool(it.get("pin"))}


TEAM_GRADES = (("both", "FD+RD"), ("fd", "FD"), ("rd", "RD"))


def catalog_sections(items: list[dict], folders: list[str] | None = None, skip=()) -> list[tuple[str, str, list[dict]]]:
    """Katalogni CRM'dagi kabi bo'limlarga: jamoaning «FD+RD», «FD», «RD» papkalari, papkalar, «Общие», «Мои» ->
    [(kalit, nomi, shablonlar)]. Har bo'limda mahkamlanganlari (📌) birinchi. skip — bu papkalar yo'q (botning PUSH,
    DOJIM)."""
    no = {x.upper() for x in skip}
    items = [t for t in items if not (t["folder"] and t["folder"].upper() in no)]
    out, placed = [], set()

    def add(key: str, label: str, rows: list[dict]) -> None:
        rows = [t for t in rows if t["id"] not in placed]
        if rows:
            placed.update(t["id"] for t in rows)
            out.append((key, label, sorted(rows, key=lambda t: not t["pin"])))

    loose = [t for t in items if not t["folder"]]
    for g, name in TEAM_GRADES:
        add("team-" + g, name, [t for t in loose if t["scope"] == "team" and (t["grade"] or "both") == g])
    names = [n for n in (folders or []) if n and n.upper() not in no]
    names += sorted({t["folder"] for t in items if t["folder"]} - set(names))
    for n in names:
        add("f:" + n, n, [t for t in items if t["folder"] == n])
    add("common", "Общие", [t for t in loose if t["scope"] == "common"])
    add("own", "Мои", [t for t in loose if t["scope"] == "own"])
    add("other", "…", items)
    return out


def send_key(acc_id: int, chat: str, push_id: int) -> str:
    """Bitta Push bitta chatga — doim bir xil kalit: qayta urinishda ham CRM ikki marta yubormaydi."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"rdcontrol-crm-push:{acc_id}:{chat}:{push_id}"))


class CrmSession:
    """Bitta akkauntning CRM seansi. ask_pin(note) -> PIN yoki None (egasidan so'raladi). pins — (olish, saqlash,
    unutish): to'g'ri kelgan PIN eslab qolinadi va keyingi kirishda egasidan so'ralmaydi."""

    def __init__(self, client, bot_username: str, key: str = "", session_factory=None, on_key=None, pins=None):
        self.client = client
        self.bot = bot_username
        self.key = key or ""
        self.on_key = on_key                                # yangi qurilma kaliti — bazaga
        self.pins = pins
        self._pin_used = ""                                 # shu kirishda CRM'ga berilgan PIN (to'g'ri kelsa — saqlanadi)
        self._pin_saved_tried = False
        self._make = session_factory
        self.s = None
        self.origin = ""
        self.csrf = ""
        self.lock = asyncio.Lock()
        self._gen = 0                                       # har muvaffaqiyatli kirishda +1: parallel so'rovlar bir marta kiradi
        self.ask_pin = None
        self.status_opts: list[tuple[str, str]] = []      # lid statuslari (kirganda chatlar sahifasidan)
        self._plain: dict[bool, object] = {}                # oxirgi marta CRM qabul qilgan til yo'li (matnli/matnsiz)
        self._cat_chat = ""                                 # shablonlar katalogi shu chatdan ochiladi

    def _session(self):
        if self._make is not None:
            return self._make()
        import aiohttp
        return aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=TIMEOUT),
                                     headers={"User-Agent": CP.UA, "Accept": "text/html,application/json,*/*"})

    async def close(self) -> None:
        if self.s is not None:
            try:
                await self.s.close()
            except Exception:
                pass
        self.s = None
        self.csrf = ""

    async def sign_in(self) -> None:
        """Yangi seans alohida ochiladi va tayyor bo'lgachgina almashtiriladi — parallel so'rovlar hech qachon
        yarim tayyor (yoki yo'q) seansga tushmaydi. Eski seans keyin yopiladi."""
        ns = self._session()
        try:
            base = CP.clean(await CP.menu_url(self.client, self.bot))
            p = urlsplit(base)
            origin = f"{p.scheme}://{p.netloc}"
            self._pin_used, self._pin_saved_tried = "", False
            self.key = await CP.sign_in(ns, self.client, self.bot, self.key, self._pin)
            if self.on_key is not None:
                self.on_key(self.key or "")
            if self._pin_used and self.pins is not None:    # PIN to'g'ri keldi — eslab qolinadi
                self.pins[1](self._pin_used)
            async with ns.get(origin + "/chats", allow_redirects=True) as r:
                if "/auth/" in r.url.path:
                    raise CrmError("CRM kirgandan keyin ham kirish sahifasiga qaytardi")
                html = await r.text(errors="ignore")
        except BaseException as exc:
            try:
                await ns.close()
            except Exception:
                pass
            if isinstance(exc, CP.ProbeError):
                await self.close()
                raise CrmError(str(exc)) from None
            if isinstance(exc, CrmError):
                await self.close()
            raise
        old, self.s, self.origin = self.s, ns, origin
        self.csrf = CP._csrf(html)
        self.status_opts = parse_statuses(html) or self.status_opts
        if not self.csrf:
            await self._fresh_csrf()
        self._gen += 1
        if old is not None:
            try:
                await old.close()
            except Exception:
                pass

    async def _pin(self, note: str):
        saved = self.pins[0]() if self.pins is not None else ""
        if saved and not self._pin_saved_tried:
            self._pin_saved_tried = True
            self._pin_used = saved
            return saved                                    # eslab qolingan PIN — egasidan so'ralmaydi (ekranda ham)
        if saved and self._pin_used == saved:               # eslab qolingan PIN to'g'ri kelmadi — unutiladi
            self.pins[2]()
            note = "Eslab qolingan PIN to'g'ri kelmadi (CRM'da PIN o'zgargan bo'lsa kerak)" + (f". {note}" if note else "")
        if self.ask_pin is None or NO_PIN.get():
            return None                                     # PIN so'raydigan odam yo'q — sign_in «PIN kiritilmadi»
        pin = await self.ask_pin(note)
        self._pin_used = pin or ""
        return pin

    async def _fresh_csrf(self) -> None:
        async with self.s.get(self.origin + "/api/v1/csrf", headers={"X-Requested-With": "crm"}) as r:
            if r.status < 400:
                self.csrf = (await CP._rjson(r)).get("token") or self.csrf

    async def _once(self, method: str, path: str, js=None, data: bytes | None = None, ctype: str = "",
                    text: bool = False, fresh: bool = True, binary: bool = False):
        hdr = {"X-Requested-With": "crm", "X-CSRF-Token": self.csrf, "Origin": self.origin,
               "Referer": self.origin + "/chats"}
        kw = {}
        if js is not None:
            kw["json"] = js
        elif data is not None:
            hdr["Content-Type"] = ctype or "application/octet-stream"
            kw["data"] = data
        s = self.s
        if s is None:                                       # seans yopilgan — qayta kirish kerak
            raise _Expired()
        async with s.request(method, self.origin + path, headers=hdr, allow_redirects=False, **kw) as r:
            st, loc, got = r.status, r.headers.get("Location", ""), r.headers.get("Content-Type", "")
            if binary and st < 300 and (r.content_length or 0) > BIN_MAX:
                raise CrmError(BIG, 413)
            raw = await r.read()
        if binary and st < 300:                              # shablon fayli (👁 ko'rish) — (baytlar, turi)
            return raw, got
        if binary and st in (301, 302, 303, 307, 308) and loc and "/auth/" not in loc:
            async with s.get(urljoin(self.origin + path, loc)) as r:   # fayl boshqa manzildan beriladi
                if r.status >= 300:
                    raise CrmError(f"CRM faylni bermadi ({r.status})", r.status)
                if (r.content_length or 0) > BIN_MAX:
                    raise CrmError(BIG, 413)
                return await r.read(), r.headers.get("Content-Type", "")
        body = raw.decode("utf-8", "ignore")
        try:
            j = json.loads(body) if body[:1] in ("{", "[") else {}
        except ValueError:
            j = {}
        if st == 403 and isinstance(j, dict) and j.get("error") == "csrf" and fresh:
            await self._fresh_csrf()                         # sayt o'zi ham shunday (app.js freshToken)
            return await self._once(method, path, js, data, ctype, text, fresh=False, binary=binary)
        if st == 401 or (st in (301, 302, 303, 307) and "/auth/" in loc):
            raise _Expired()
        if st >= 400:
            why = _why(j)
            raise CrmError(f"CRM rad etdi: {why} ({st})" if why else f"CRM rad etdi ({st})", st)
        return body if text else j

    async def call(self, method: str, path: str, **kw):
        t0 = time.monotonic()
        try:
            return await self._call(method, path, **kw)
        finally:
            took = time.monotonic() - t0
            if took > SLOW_CALL:                           # qaysi so'rov sekin — keyin tuzatish uchun
                log.info("CRM sekin: %s %s — %.1f s", method, _short_path(path), took)

    async def _call(self, method: str, path: str, **kw):
        """So'rov; seans tugagan bo'lsa — bir marta qayta kirib, yana urinadi."""
        import aiohttp
        async with self.lock:
            if self.s is None:
                await self.sign_in()
            gen = self._gen
        try:
            return await self._once(method, path, **kw)
        except _Expired:
            async with self.lock:
                if self._gen == gen or self.s is None:      # parallel so'rovdan biri allaqachon qayta kirgan bo'lsa — kirmaydi
                    await self.sign_in()
            try:
                return await self._once(method, path, **kw)
            except _Expired:
                raise CrmError("CRM kirishni qabul qilmadi (seans)") from None
        except (aiohttp.ClientError, RuntimeError):
            async with self.lock:                           # parallel qayta kirish bo'layotgan bo'lsa — tugashini kutadi
                replaced = self._gen != gen and self.s is not None
            if not replaced:                                # seans almashmagan — haqiqiy tarmoq xatosi
                raise
            return await self._once(method, path, **kw)     # so'rov paytida boshqasi qayta kirdi (eski seans yopildi)

    # ------------------------------------------------------------ shablonlar
    async def folders(self) -> list[dict]:
        j = await self.call("GET", "/chats/tpl/chats")
        return list(j.get("items") or []) if isinstance(j, dict) else []

    async def ensure_folder(self, name: str = PUSH_FOLDER) -> str:
        if not name:
            return ""                                       # «Шаблоны» — asosiy (papkasiz)
        for f in await self.folders():
            if f.get("name") == name and not f.get("team"):
                return name
        j = await self.call("POST", "/chats/tpl/folders", js={"name": name})
        return (j.get("name") if isinstance(j, dict) else None) or name

    async def folder_remove(self, name: str) -> None:
        """Papkani o'chirish — CRM'ning o'z «Удалить папку»i."""
        await self.call("POST", "/chats/tpl/folders/remove", js={"name": name})

    async def templates(self, folder: str = PUSH_FOLDER) -> list[dict]:
        html = await self.call("GET", "/chats/tpl/feed?topic=" + quote(folder, safe=""), text=True)
        return parse_templates(html)

    async def catalog(self) -> tuple[list[dict], list[str]]:
        """Hamma shablon — xodim CRM'da chatdan «📎 → Шаблоны» ochganda ko'radigani: «Мои», jamoaniki («FD+RD», «FD»,
        «RD»), «Общие» va papkalar -> (shablonlar, papkalar). Katalog chatdan ochiladi — ro'yxatdagi birinchi chatdan
        (chatning o'zi o'qilmaydi)."""
        for again in (False, True):
            if again or not self._cat_chat:
                rows = await self.chats()
                if not rows:
                    raise NoChats("CRM'da chat yo'q — shablonlar katalogini ochib bo'lmadi")
                self._cat_chat = rows[0]["chat"]
            try:
                j = await self.call("GET", f"/chats/{quote(str(self._cat_chat), safe='')}/catalog")
            except CrmError as exc:
                if exc.status in (403, 404) and not again:  # chat yo'qolgan yoki boshqaniki — boshqasidan
                    self._cat_chat = ""
                    continue
                raise
            if not isinstance(j, dict) or not isinstance(j.get("items"), list):
                raise CrmError("CRM shablonlar ro'yxatini bermadi")
            items = [_cat_item(x) for x in j["items"] if isinstance(x, dict) and x.get("id")]
            return items, [str(f) for f in (j.get("folders") or []) if f]
        raise CrmError("CRM shablonlar ro'yxatini bermadi")

    async def tpl_off(self, tid: str) -> None:
        """🗑 Shablonni o'chirish — CRM'ning o'z «Удалить»i (o'chirilgan shablon CRM'da «Отменить» bilan qaytadi)."""
        await self.call("POST", f"/chats/templates/{quote(tid, safe='')}/off", js={})

    async def tpl_rename(self, t: dict, title: str) -> None:
        """✏️ Nomini o'zgartirish — CRM'ning o'z «Изменить» oynasi kabi: izoh, matnlar va bosqich aynan qaytariladi."""
        await self.call("POST", f"/chats/templates/{quote(t['id'], safe='')}", js={
            "version": int(t.get("version") or 0) if str(t.get("version") or "0").isdigit() else t.get("version"),
            "title": title[:80], "description": t.get("desc", ""), "text_ru": t.get("ru", ""), "text_uz": t.get("uz", ""),
            "stage": t.get("stage") or None})

    async def tpl_media(self, t: dict) -> tuple[bytes, str]:
        """👁 Shablon fayli (video, ovoz, кружок, rasm, fayl) — (baytlar, Content-Type); CRM ham shu manzildan ko'rsatadi."""
        url = t.get("url") or ""
        if url.startswith("/") and not url.startswith("//"):     # katalog o'zi bergan manzil
            return await self.call("GET", url, binary=True)
        return await self.call("GET", f"/chats/templates/{quote(t['id'], safe='')}/media?v="
                                      + quote(str(t.get("version") or ""), safe=""), binary=True)

    async def upload(self, kind: str, data: bytes, mime: str) -> dict:
        j = await self.call("POST", "/chats/templates/files?kind=" + quote(kind), data=data, ctype=mime)
        if not isinstance(j, dict) or not j.get("id"):
            raise CrmError("CRM faylni qabul qilmadi")
        return j

    async def add_template(self, folder: str, title: str, kind: str, file: dict | None = None, file_name: str = "",
                           text: str = "") -> str:
        """Shablon qo'shadi va uning CRM ID sini qaytaradi. Matn tarjima qilinmaydi: rus va o'zbek matni — egasi
        yozganining o'zi (chat qaysi tilda bo'lsa ham aynan shu matn ketadi)."""
        body = {"scope": "own", "title": title[:80], "description": "", "stage": None, "folder": folder,
                "auto_name": False}
        if kind == "text" or text:
            body.update(text_ru=text, text_uz=text)
        if kind != "text":
            body.update(file=file["id"], file_kind=kind, file_name=file_name)
            if kind == "voice":
                body["wave"] = file.get("wave") or ""
        j = await self.call("POST", "/chats/templates", js=body)
        tid = None
        if isinstance(j, dict):
            tid = j.get("id") or j.get("t") or (j.get("template") or {}).get("id")
        if not tid:                                         # javobda ID yo'q — papkadan nomi bo'yicha (eng yangisi)
            same = [t for t in await self.templates(folder) if t["title"] == body["title"]]
            tid = same[-1]["id"] if same else None
        if not tid:
            raise CrmError("shablon qo'shildi, lekin CRM'da topilmadi")
        return str(tid)

    # ------------------------------------------------------------ chatlar va yuborish
    async def chats(self, folder: str = "all", status: str = "", pv: bool = False) -> list[dict]:
        """pv — oxirgi xabarning qisqa ko'rinishi ham (faqat ⏱ Avto-dojim: egasining matni bilan solishtirish uchun)."""
        html = await self.call("GET", f"/chats/list?folder={quote(folder)}&q=&status={quote(status, safe='')}"
                                      "&tag=&pick=&view=&who=&open=", text=True)
        return parse_rows(html, pv)

    # ------------------------------------------------------------ smena (egasi, 2026-12-22: «ekranda pauza turgan bo'lsa —
    # men tanaffusdaman; uni yo'qotish uchun «Davom etish» bosilsa bo'ldi»). CRM'ning o'z tugmalari bilan bir xil.
    async def shift(self) -> str:
        """CRM smenasi: "on" — ishda, "paused" — pauzada (tanaffus), "off" — smena yo'q yoki tugagan; "" — bilib
        bo'lmadi."""
        try:
            j = await self.call("GET", "/api/v1/shifts/me")
        except (CrmError, asyncio.TimeoutError, OSError):
            return ""
        if not isinstance(j, dict) or "shift" not in j:
            return ""
        sh = j.get("shift")
        st = str(sh.get("status") or "") if isinstance(sh, dict) else ""
        return st if st in ("on", "paused") else "off"

    async def shift_act(self, act: str) -> str:
        """Smena tugmasi — CRM'dagi «Начать смену», «Пауза», «Продолжить», «Закончить» bilan bir xil. -> yangi holat.
        Holat allaqachon shunday bo'lsa (CRM 409) — xato emas."""
        if act not in SHIFT_ACTS:
            raise CrmError("Noma'lum smena buyrug'i")
        try:
            await self.call("POST", f"/api/v1/shifts/{act}", js={})
        except CrmError as exc:
            now = await self.shift()
            if exc.status != 409 or now != SHIFT_ACTS[act]:
                raise
            return now
        return await self.shift()

    async def statuses(self) -> list[tuple[str, str]]:
        """Lid statuslari (qiymat, nomi) — CRM'dagi «Статус» filtri. Kirishda olinadi; bo'lmasa — qayta kiriladi."""
        if not self.status_opts:
            async with self.lock:
                if not self.status_opts:
                    await self.sign_in()
        return list(self.status_opts)

    async def send_template(self, chat: str, tid: str, key: str, texts: bool = False) -> None:
        """Shablonni chatga yuboradi — xodim katalogdan «Отправить» bosgandek. «plain» — chat tarjimasiz yo'ldami (mijoz
        rus deb belgilangan yoki xodimning «Переводить мои ответы» o'chiq): buni chat sahifasi aytadi, bot esa chatni
        ochmaydi. Shuning uchun avval o'zbekcha yo'l; CRM 409/422 desa (yo'l mos emas) — boshqa yo'l, o'z kaliti bilan
        (rad etilgani yuborilmagan — ikki marta ketmaydi). Shablonda rus va o'zbek matni bir xil — qaysi yo'l bo'lsa ham
        egasi yozgani ketadi. Ovozli shablonning matni yo'q hisoblanadi (CRM o'zi shunday: «plain» bo'sh)."""
        ways = [False, True, None] if texts else [None, False, True]
        first = self._plain.get(texts, ways[0])            # shu seansda oxirgi marta o'tgan yo'l — birinchi
        path = f"/chats/{quote(str(chat), safe='')}/catalog/send"
        last = CrmError("CRM rad etdi")
        for plain in [first] + [w for w in ways if w != first]:
            # har yo'lning o'z doimiy kaliti: qayta urinishda ham CRM ikki marta yubormaydi
            k = key if plain == ways[0] else str(uuid.uuid5(uuid.NAMESPACE_URL, f"{key}:plain:{plain}"))
            try:
                await self.call("POST", path, js={"items": [{"t": tid, "key": k}], "plain": plain})
            except CrmError as exc:
                if exc.status not in REFUSED:
                    raise
                last = exc
                continue
            self._plain[texts] = plain
            return
        raise last


    async def send_text(self, chat: str, text: str, key: str) -> None:
        """Oddiy xabar — xodim chatda yozib yuborgandek, shablonsiz (egasi, 2026-12-09). Aynan egasi yozgani ketadi:
        tarjimali chatda o'zbekchasi ham shu matn (xodim o'zi tahrirlagandek), tarjimasiz chatda — o'zi. CRM 409/422
        desa — boshqa yo'l, o'z kaliti bilan (rad etilgani yuborilmagan — ikki marta ketmaydi)."""
        path = f"/chats/{quote(str(chat), safe='')}/send"
        first = self._plain.get("text", False)
        last = CrmError("CRM rad etdi")
        for plain in [first] + [w for w in (False, True) if w != first]:
            k = key if plain is False else str(uuid.uuid5(uuid.NAMESPACE_URL, f"{key}:plain:{plain}"))
            try:
                await self.call("POST", path, js={"text_ru": text, "text_uz": None if plain else text, "edited": not plain,
                                                  "plain": plain, "reply_to": None, "key": k, "draft_at": 0})
            except CrmError as exc:
                if exc.status not in REFUSED:
                    raise
                last = exc
                continue
            self._plain["text"] = plain
            return
        raise last


class CrmHub:
    """Har akkauntga bitta CRM seansi (Push va shablon qo'shish shu orqali)."""

    def __init__(self, db, userbot=None, pool=None, session_factory=None):
        self.db = db
        self.userbot = userbot
        self.pool = pool
        self.session_factory = session_factory
        self._s: dict[tuple[int, str], CrmSession] = {}

    def bot_username(self) -> str:
        return (self.db.get("crm_bot") or "").strip()

    def client_of(self, acc_id: int):
        from .accounts import MAIN
        src = self.userbot if acc_id == MAIN else (self.pool.sender(acc_id) if self.pool is not None else None)
        if src is None or getattr(src, "state", "") != "online":
            return None
        return getattr(src, "client", None)

    def _bot(self, bot: str | None) -> str:
        return (bot or self.bot_username()).strip().lstrip("@")

    def _pin_name(self, acc_id: int, bot: str | None = None) -> str:
        return f"crm_pin:{acc_id}:{self._bot(bot).lower()}"

    def pin_saved(self, acc_id: int, bot: str | None = None) -> bool:
        return bool(unseal(self.db.get(self._pin_name(acc_id, bot))))

    def pin_forget(self, acc_id: int, bot: str | None = None) -> None:
        self.db.set(self._pin_name(acc_id, bot), "")

    def _pins(self, acc_id: int, bot: str):
        n = self._pin_name(acc_id, bot)
        return (lambda: unseal(self.db.get(n)), lambda p: self.db.set(n, seal(p)), lambda: self.db.set(n, ""))

    def session(self, acc_id: int, ask_pin=None, bot: str | None = None) -> CrmSession:
        """bot — boshqa CRM (xodimniki, 👥); berilmasa — asosiy CRM boti (⚙️ → 🔗 CRM → 🤖)."""
        main = self.bot_username()
        bot = self._bot(bot)
        if not bot:
            raise CrmError("CRM boti ko'rsatilmagan — ⚙️ Sozlamalar → 🔗 CRM → 🤖 CRM boti")
        client = self.client_of(acc_id)
        if client is None:
            raise CrmError("akkaunt ulanmagan")
        k = (acc_id, bot.lower())
        s = self._s.get(k)
        if s is None or s.client is not client:
            key_name = f"crm_key:{acc_id}" if bot.lower() == main.lstrip("@").lower() else f"crm_key:{acc_id}:{bot.lower()}"
            s = CrmSession(client, bot, self.db.get(key_name), self.session_factory,
                           on_key=lambda v, n=key_name: self.db.set(n, v), pins=self._pins(acc_id, bot))
            self._s[k] = s
        if ask_pin is not None:                             # ishlab turgan Push'ning PIN so'rovchisi o'chmasin
            s.ask_pin = ask_pin
        return s

    async def close(self) -> None:
        for s in list(self._s.values()):
            await s.close()
        self._s.clear()
