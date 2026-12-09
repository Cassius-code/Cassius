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
import contextvars
import json
import logging
import uuid
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit

from . import crm_probe as CP

log = logging.getLogger("crm")

PUSH_FOLDER = "PUSH"                       # Push shablonlari papkasi (oddiy shablonlardan alohida)
KINDS = ("voice", "round", "video", "photo", "file", "text")
TIMEOUT = 120                              # fayl yuklash uzoq bo'lishi mumkin
LIST_MAX = 300                             # CRM chatlar ro'yxati bir so'rovda shuncha chatgacha beradi (sahifasi yo'q)
BIN_MAX = 50 * 1024 * 1024                 # 👁 shablon fayli shundan katta bo'lsa olinmaydi (Telegram bot yubora olmaydi)
BIG = "fayl 50 MB dan katta — Telegram bot yubora olmaydi"
REFUSED = (409, 422)                       # CRM: «bu matn shu holicha ketmaydi» (chats.js) — til yo'li mos kelmadi


NO_PIN: contextvars.ContextVar = contextvars.ContextVar("crm_no_pin", default=False)   # panel ekrani: PIN so'ralmasin


class CrmError(Exception):
    """CRM rad etdi yoki ulanib bo'lmadi — xabar egaga ko'rsatiladi. status — CRM javobi kodi (bo'lsa)."""

    def __init__(self, text: str = "", status: int = 0):
        super().__init__(text)
        self.status = status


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
    """Chatlar ro'yxati: faqat <a class="crow" data-chat data-at data-unread> belgilari; ichidagi yozuv o'qilmaydi."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows: list[dict] = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        d = {k: (v or "") for k, v in attrs}
        cls = d.get("class", "").split()
        if "crow" not in cls or "tplrow" in cls or not d.get("data-chat"):
            return
        try:
            unread = int(float(d.get("data-unread") or 0))
        except ValueError:
            unread = 0
        self.rows.append({"chat": d["data-chat"], "at": _ts(d.get("data-at")), "unread": unread,
                          "pinned": "data-pinned" in d})


class _Tpls(HTMLParser):
    """Papkadagi shablonlar: <article class="tpl-item" data-t data-title data-kind data-version data-desc data-ru data-uz
    data-stage data-edit> — ID, nom, tur va CRM'ning o'z «Изменить» oynasi yuboradigan maydonlar (nom o'zgartirilganda
    qolganlari aynan shunday qaytariladi). data-edit — o'zimizniki (o'zgartirish, o'chirish mumkin)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items: list[dict] = []

    def handle_starttag(self, tag, attrs):
        d = {k: (v or "") for k, v in attrs}
        if "tpl-item" in d.get("class", "").split() and d.get("data-t"):
            self.items.append({"id": d["data-t"], "title": d.get("data-title", ""), "kind": d.get("data-kind", ""),
                               "version": d.get("data-version", ""), "desc": d.get("data-desc", ""),
                               "ru": d.get("data-ru", ""), "uz": d.get("data-uz", ""), "stage": d.get("data-stage", ""),
                               "edit": "data-edit" in d, "parts": d.get("data-parts", "")})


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


def parse_rows(html: str) -> list[dict]:
    p = _Rows()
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


def send_key(acc_id: int, chat: str, push_id: int) -> str:
    """Bitta Push bitta chatga — doim bir xil kalit: qayta urinishda ham CRM ikki marta yubormaydi."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"rdcontrol-crm-push:{acc_id}:{chat}:{push_id}"))


class CrmSession:
    """Bitta akkauntning CRM seansi. ask_pin(note) -> PIN yoki None (egasidan so'raladi; saqlanmaydi)."""

    def __init__(self, client, bot_username: str, key: str = "", session_factory=None, on_key=None):
        self.client = client
        self.bot = bot_username
        self.key = key or ""
        self.on_key = on_key                                # yangi qurilma kaliti — bazaga (PIN emas)
        self._make = session_factory
        self.s = None
        self.origin = ""
        self.csrf = ""
        self.lock = asyncio.Lock()
        self.ask_pin = None
        self.status_opts: list[tuple[str, str]] = []      # lid statuslari (kirganda chatlar sahifasidan)
        self._plain: dict[bool, object] = {}                # oxirgi marta CRM qabul qilgan til yo'li (matnli/matnsiz)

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
        await self.close()
        self.s = self._session()
        try:
            base = CP.clean(await CP.menu_url(self.client, self.bot))
            p = urlsplit(base)
            self.origin = f"{p.scheme}://{p.netloc}"
            self.key = await CP.sign_in(self.s, self.client, self.bot, self.key, self._pin)
        except CP.ProbeError as exc:
            await self.close()
            raise CrmError(str(exc)) from None
        if self.on_key is not None:
            self.on_key(self.key or "")
        async with self.s.get(self.origin + "/chats", allow_redirects=True) as r:
            if "/auth/" in r.url.path:
                await self.close()
                raise CrmError("CRM kirgandan keyin ham kirish sahifasiga qaytardi")
            html = await r.text(errors="ignore")
        self.csrf = CP._csrf(html)
        self.status_opts = parse_statuses(html) or self.status_opts
        if not self.csrf:
            await self._fresh_csrf()

    async def _pin(self, note: str):
        if self.ask_pin is None or NO_PIN.get():
            return None                                     # PIN so'raydigan odam yo'q — sign_in «PIN kiritilmadi»
        return await self.ask_pin(note)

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
        async with self.s.request(method, self.origin + path, headers=hdr, allow_redirects=False, **kw) as r:
            st, loc, got = r.status, r.headers.get("Location", ""), r.headers.get("Content-Type", "")
            if binary and st < 300 and (r.content_length or 0) > BIN_MAX:
                raise CrmError(BIG, 413)
            raw = await r.read()
        if binary and st < 300:                              # shablon fayli (👁 ko'rish) — (baytlar, turi)
            return raw, got
        if binary and st in (301, 302, 303, 307, 308) and loc and "/auth/" not in loc:
            async with self.s.get(urljoin(self.origin + path, loc)) as r:   # fayl boshqa manzildan beriladi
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
        """So'rov; seans tugagan bo'lsa — bir marta qayta kirib, yana urinadi."""
        async with self.lock:
            if self.s is None:
                await self.sign_in()
        try:
            return await self._once(method, path, **kw)
        except _Expired:
            async with self.lock:
                await self.sign_in()
            try:
                return await self._once(method, path, **kw)
            except _Expired:
                raise CrmError("CRM kirishni qabul qilmadi (seans)") from None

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

    async def templates(self, folder: str = PUSH_FOLDER) -> list[dict]:
        html = await self.call("GET", "/chats/tpl/feed?topic=" + quote(folder, safe=""), text=True)
        return parse_templates(html)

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
    async def chats(self, folder: str = "all", status: str = "") -> list[dict]:
        html = await self.call("GET", f"/chats/list?folder={quote(folder)}&q=&status={quote(status, safe='')}"
                                      "&tag=&pick=&view=&who=&open=", text=True)
        return parse_rows(html)

    async def statuses(self) -> list[tuple[str, str]]:
        """Lid statuslari (qiymat, nomi) — CRM'dagi «Статус» filtri. Kirishda olinadi; bo'lmasa — qayta kiriladi."""
        if not self.status_opts:
            async with self.lock:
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


class CrmHub:
    """Har akkauntga bitta CRM seansi (Push va shablon qo'shish shu orqali)."""

    def __init__(self, db, userbot=None, pool=None, session_factory=None):
        self.db = db
        self.userbot = userbot
        self.pool = pool
        self.session_factory = session_factory
        self._s: dict[int, CrmSession] = {}

    def bot_username(self) -> str:
        return (self.db.get("crm_bot") or "").strip()

    def client_of(self, acc_id: int):
        from .accounts import MAIN
        src = self.userbot if acc_id == MAIN else (self.pool.sender(acc_id) if self.pool is not None else None)
        if src is None or getattr(src, "state", "") != "online":
            return None
        return getattr(src, "client", None)

    def session(self, acc_id: int, ask_pin=None) -> CrmSession:
        bot = self.bot_username()
        if not bot:
            raise CrmError("CRM boti ko'rsatilmagan — ⚙️ Sozlamalar → 🔗 CRM → 🤖 CRM boti")
        client = self.client_of(acc_id)
        if client is None:
            raise CrmError("akkaunt ulanmagan")
        s = self._s.get(acc_id)
        if s is None or s.client is not client or s.bot != bot:
            key_name = f"crm_key:{acc_id}"
            s = CrmSession(client, bot, self.db.get(key_name), self.session_factory,
                           on_key=lambda k, n=key_name: self.db.set(n, k))
            self._s[acc_id] = s
        if ask_pin is not None:                             # ishlab turgan Push'ning PIN so'rovchisi o'chmasin
            s.ask_pin = ask_pin
        return s

    async def close(self) -> None:
        for s in list(self._s.values()):
            await s.close()
        self._s.clear()
