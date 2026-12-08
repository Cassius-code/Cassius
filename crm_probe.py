"""🔍 CRM'ni o'rganish (egasi, 2026-12-08: «CRM tuzilishi va qanday ishlashi mayli, faqat yozishmalar ko'rinmasin»).

Ruxsat berilgan xodim akkaunti orqali CRM botining mini app manzili topiladi va shu saytning HAMMAGA OCHIQ dastur
fayllari (html, js, css, map) olinadi — egasiga bitta zip fayl bo'lib keladi.

Shaxsiy ma'lumot olinmaydi:
* saytga hech qanday ruxsat yuborilmaydi — Telegram ma'lumoti (initData), cookie, parol yo'q; bunday so'rovga server
  lidlar va yozishmalarni bermaydi;
* faqat dastur fayllari so'raladi (.html .js .mjs .css .map, asset-manifest.json) — API ga murojaat qilinmaydi;
* bot chatidagi xabarlarning matni o'qilmaydi — faqat mini app tugmasining manzili olinadi;
* CRM botining username'i bazaga yozilmaydi.
"""
from __future__ import annotations

import io
import logging
import re
import time
import zipfile
from http.cookies import Morsel
from urllib.parse import urljoin, urlsplit, urlunsplit

log = logging.getLogger("crm_probe")

# CRM Mini App'da kirish cookie'sini «SameSite=None; Partitioned» bilan qo'yadi (static/shell.js). Python 3.13 gacha
# «Partitioned» ni tanimaydi va cookie'ni BUTUNLAY tashlab yuboradi — bot kirish seansini yo'qotib, PIN'ga 401 olardi
# (egasi, 2026-12-08). Python 3.14 dagi kabi shu belgini tanitamiz; boshqa cookie'larga ta'siri yo'q.
if "partitioned" not in Morsel._reserved:
    Morsel._reserved["partitioned"] = "Partitioned"
    Morsel._flags.add("partitioned")

MAX_FILES = 400
MAX_FETCH = 900
MAX_FILE = 15 * 1024 * 1024
MAX_TOTAL = 45 * 1024 * 1024
EXTS = (".html", ".htm", ".js", ".mjs", ".css", ".map")
SKIP_HOSTS = ("telegram.org",)               # telegram-web-app.js — Telegram'ning o'zi, CRM emas
UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36 "
      "Telegram-Android/11.0")

HTML_REF = re.compile(r"""<(?:script|link)\b[^>]*?\b(?:src|href)\s*=\s*["']([^"']+)["']""", re.I)
ASSET_REF = re.compile(r"""["'`(]\s*((?:https?:)?(?://)?[\w\-./@~%]*?[\w\-@~%]\.(?:m?js|css)(?:\.map)?)\s*["'`)]""")
MAP_REF = re.compile(r"""[#@]\s*sourceMappingURL\s*=\s*(\S+?\.map)\b""")


class ProbeError(Exception):
    """Egasiga ko'rsatiladigan oddiy sabab."""


def clean(url: str) -> str:
    """Manzildan so'rov qismi (?...) va # dan keyingisi olib tashlanadi — Telegram ruxsati (tgWebAppData) shu yerda."""
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path or "/", "", ""))


def _host_skipped(host: str) -> bool:
    return any(host == h or host.endswith("." + h) for h in SKIP_HOSTS)


async def menu_url(client, username: str) -> str:
    """CRM botining mini app manzili: menyu tugmasi; bo'lmasa — bot yuborgan web-app tugmalari (matn o'qilmaydi)."""
    from telethon.tl.functions.users import GetFullUserRequest
    try:
        ent = await client.get_entity(username)
    except Exception as exc:
        raise ProbeError("bot topilmadi — username'ni tekshiring") from exc
    if not getattr(ent, "bot", False):
        raise ProbeError("bu bot emas — CRM ochiladigan botning username'ini yozing")
    full = await client(GetFullUserRequest(ent))
    info = getattr(full.full_user, "bot_info", None)
    url = getattr(getattr(info, "menu_button", None), "url", None)
    if url and url.startswith("http"):
        return url
    async for m in client.iter_messages(ent, limit=40):         # faqat tugmalar — xabar matni olinmaydi
        for row in getattr(getattr(m, "reply_markup", None), "rows", None) or []:
            for b in row.buttons:
                u = getattr(b, "url", None)
                if u and u.startswith("http") and type(b).__name__ in (
                        "KeyboardButtonWebView", "KeyboardButtonSimpleWebView"):
                    return u
    raise ProbeError("botda CRM tugmasi (mini app) topilmadi")


def _refs(base: str, text: str, kind: str, root: str) -> list[str]:
    out = []
    if kind == "html":
        for ref in HTML_REF.findall(text):
            out.append(urljoin(base, ref))
    for ref in ASSET_REF.findall(text):
        if ref.startswith("//"):
            out.append("https:" + ref)
        elif ref.startswith("http"):
            out.append(ref)
        else:
            out.append(urljoin(base, ref))
            if not ref.startswith(("/", ".")):
                out.append(urljoin(root, ref))              # webpack: «static/js/x.js» — saytning ildizidan
    for ref in MAP_REF.findall(text):
        out.append(urljoin(base, ref))
    return out


def _allowed(url: str, host: str, extra_hosts: set) -> bool:
    p = urlsplit(url)
    if p.scheme not in ("http", "https") or _host_skipped(p.netloc):
        return False
    if p.netloc != host and p.netloc not in extra_hosts:
        return False
    path = p.path.lower()
    if "/api/" in path:                                     # API — hech qachon
        return False
    return path.endswith(EXTS) or path.endswith("/asset-manifest.json")


def _name(url: str) -> str:
    p = urlsplit(url)
    path = p.path if not p.path.endswith("/") else p.path + "index.html"
    return (p.netloc + path).replace("..", "_")


async def collect(url: str, session_factory=None) -> tuple[bytes, dict]:
    """Saytning ochiq dastur fayllari -> (zip, {"files", "bytes", "host", "failed"})."""
    import aiohttp
    base = clean(url)
    host = urlsplit(base).netloc
    root = f"{urlsplit(base).scheme}://{host}/"
    files: dict[str, bytes] = {}
    failed: list[str] = []
    extra_hosts: set = set()
    queue = [base, urljoin(root, "asset-manifest.json")]
    seen: set = set()
    total = fetched = 0
    make = session_factory or (lambda: aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=40), headers={"User-Agent": UA}, cookie_jar=aiohttp.DummyCookieJar()))
    async with make() as s:
        while queue and len(files) < MAX_FILES and total < MAX_TOTAL and fetched < MAX_FETCH:
            u = clean(queue.pop(0))
            if u in seen:
                continue
            seen.add(u)
            if u != base and not _allowed(u, host, extra_hosts):
                continue
            fetched += 1
            try:
                async with s.get(u, allow_redirects=True) as resp:
                    if resp.status != 200:
                        if not u.endswith("asset-manifest.json"):
                            failed.append(f"{resp.status} {_name(u)}")
                        continue
                    ctype = resp.headers.get("Content-Type", "")
                    data = await resp.content.read(MAX_FILE + 1)
            except Exception as exc:
                failed.append(f"{type(exc).__name__} {_name(u)}")
                continue
            if len(data) > MAX_FILE:
                failed.append(f"juda katta {_name(u)}")
                continue
            if u == base and "html" not in ctype.lower() and not data.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
                raise ProbeError("mini app manzili sayt (html) qaytarmadi")
            name = _name(u)
            if u == base and not name.endswith((".html", ".htm")):
                name = name.rstrip("/") + "/index.html"
            files[name] = data
            total += len(data)
            text = data.decode("utf-8", "ignore")
            kind = "html" if (u == base or name.endswith((".html", ".htm"))) else "asset"
            if u.endswith("asset-manifest.json"):
                text = text.replace("\\/", "/")
                refs = [urljoin(root, x.lstrip("/")) for x in re.findall(r'"([^"]+\.(?:m?js|css))"', text)]
            else:
                refs = _refs(u, text, kind, root)
            for ref in refs:
                p = urlsplit(ref)
                if kind == "html" and p.netloc and p.netloc != host and not _host_skipped(p.netloc) \
                        and p.path.lower().endswith((".js", ".mjs", ".css")):
                    extra_hosts.add(p.netloc)               # sahifaning o'zi ulagan boshqa sayt (CDN) fayllari
                c = clean(ref)
                if c not in seen:
                    queue.append(c)
    if not files:
        raise ProbeError("saytdan hech narsa olinmadi")
    readme = "\n".join([
        "CRM mini app — ochiq dastur fayllari (RD CONTROL bot, 🔍 CRM'ni o'rganish)",
        f"Sayt: {host}",
        f"Olingan: {time.strftime('%Y-%m-%d %H:%M')}",
        "",
        "Saytga hech qanday ruxsat (Telegram initData, cookie, parol) yuborilmagan.",
        "Faqat .html .js .css .map fayllari so'ralgan; API ga murojaat qilinmagan.",
        "Lidlar va yozishmalar bu faylda YO'Q.",
        "",
        f"Fayllar: {len(files)}, hajmi: {total // 1024} KB",
    ] + (["", "Olinmaganlar:"] + failed[:200] if failed else []))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", readme)
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue(), {"files": len(files), "bytes": total, "host": host, "failed": len(failed)}


async def probe(client, username: str) -> tuple[bytes, dict]:
    url = await menu_url(client, username)
    return await collect(url)


# ───────────────────────── 2-qadam: kirib, sahifalar SKELETI (egasi, 2026-12-08: «yozishmalar ko'rinmasin»)
# Bot xodim akkaunti bilan CRM'ga kiradi (Telegram ruxsati + kerak bo'lsa PIN — PIN'ni egasi botga yozadi, saqlanmaydi),
# bosh sahifa, chatlar ro'yxati va bitta chat sahifasini oladi va ulardan HAMMA YOZUVNI olib tashlaydi: matn, ismlar,
# raqamlar, havolalardagi ID lar, ichki skriptlar. Faqat teglar, tugmalar va «qayerga yuboriladi» qoladi.
import json as _json
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote

STRUCT_ATTRS = {"hx-get", "hx-post", "hx-put", "hx-patch", "hx-delete", "hx-target", "hx-swap", "hx-trigger",
                "hx-include", "hx-ext", "hx-select", "hx-push-url", "hx-params", "hx-encoding", "hx-indicator",
                "hx-boost", "hx-sync", "hx-disinherit", "hx-select-oob", "hx-swap-oob", "sse-connect", "sse-swap",
                "action", "method", "href", "src", "type", "name", "role", "id", "class", "for", "enctype", "rel",
                "autocomplete", "inputmode", "maxlength", "minlength", "required", "disabled", "hidden", "multiple",
                "accept", "form", "formaction", "formmethod", "tabindex", "loading", "async", "defer"}
JSONISH = {"hx-vals", "hx-headers"}
DATA_ENUM = {"data-kind", "data-attach", "data-action", "data-state", "data-mode", "data-type", "data-tab"}
VOID ={"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


def _mask_text(v: str) -> str:
    v = re.sub(r"@[\w.]+", "@user", v)
    v = re.sub(r"[A-Za-z0-9_\-]{12,}", "ID", v)
    return re.sub(r"\d+", "0", v)


def _mask_path(v: str) -> str:
    """/chats/8f3a91c2/send?x=1 → /chats/{id}/send?x=·  · tashqi havola — faqat sayt nomi."""
    v = v.strip()
    if v.startswith(("tel:", "mailto:", "sms:")):
        return v.split(":", 1)[0] + ":·"
    if v.startswith(("javascript:", "data:")):
        return v.split(":", 1)[0] + ":·"
    p = urlsplit(v)
    if p.scheme in ("http", "https") or v.startswith("//"):
        return f"{p.scheme or 'https'}://{p.netloc}/…"
    segs = []
    for s_ in p.path.split("/"):
        segs.append("{id}" if (re.search(r"\d", s_) or len(s_) >= 12 or "@" in s_) else s_)
    out = "/".join(segs)
    if p.query:
        out += "?" + "&".join(f"{k}=·" for k in parse_qs(p.query, keep_blank_values=True))
    if p.fragment:
        out += "#·"
    return out


def _mask_attr(name: str, value: str | None) -> str | None:
    if value is None:
        return None
    n = name.lower()
    if n in ("href", "src", "action", "formaction", "sse-connect") or n.startswith("hx-") and n in (
            "hx-get", "hx-post", "hx-put", "hx-patch", "hx-delete", "hx-push-url"):
        return _mask_path(value)
    if n in JSONISH:
        v = re.sub(r':\s*"[^"]*"', ':"·"', value)
        return re.sub(r"\d+", "0", v)
    if n.startswith("data-"):
        if n in DATA_ENUM and re.fullmatch(r"[a-z][a-z_\-]{0,23}", value):
            return value                                # tugma turi (masalan data-kind="template") — yozuv emas
        return _mask_path(value) if value.startswith("/") else ("·" if value else "")
    if n in STRUCT_ATTRS:
        return _mask_text(value)
    return "·" if value else ""


class _Skeleton(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.depth = 0
        self.skip = 0                      # <script> / <style> ichi — tashlanadi
        self.forms: list[dict] = []
        self.calls: set = set()

    def _attrs(self, tag, attrs) -> str:
        parts = []
        for k, v in attrs:
            mv = _mask_attr(k, v)
            parts.append(k if mv is None else f'{k}="{mv}"')
            kl = k.lower()
            if kl in ("hx-get", "hx-post", "hx-put", "hx-patch", "hx-delete", "action", "formaction", "sse-connect"):
                self.calls.add(f"{kl.replace('hx-', '').upper() if kl.startswith('hx-') else kl} {mv}")
        if tag == "form":
            d = dict(attrs)
            self.forms.append({"action": _mask_path(d.get("action") or ""), "method": (d.get("method") or "get").lower(),
                               "hx": {k: _mask_attr(k, v) for k, v in attrs if k.startswith("hx-")}, "fields": []})
        if tag in ("input", "textarea", "select", "button") and self.forms:
            d = dict(attrs)
            self.forms[-1]["fields"].append({"tag": tag, "name": d.get("name"), "type": d.get("type")})
        return (" " + " ".join(parts)) if parts else ""

    def handle_starttag(self, tag, attrs):
        self.out.append("  " * self.depth + f"<{tag}{self._attrs(tag, attrs)}>")
        if tag in ("script", "style"):
            self.skip += 1
        if tag not in VOID:
            self.depth += 1

    def handle_startendtag(self, tag, attrs):
        self.out.append("  " * self.depth + f"<{tag}{self._attrs(tag, attrs)} />")

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag in ("script", "style") and self.skip:
            self.skip -= 1
        self.depth = max(0, self.depth - 1)
        self.out.append("  " * self.depth + f"</{tag}>")

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.out.append("  " * self.depth + "…")      # bu yerda yozuv bor edi — olib tashlandi

    def handle_comment(self, data):
        pass


def skeleton(html: str) -> tuple[str, dict]:
    p = _Skeleton()
    p.feed(html)
    p.close()
    return "\n".join(p.out), {"forms": p.forms, "calls": sorted(p.calls)}


# 📎 menyu (egasi, 2026-12-08: chatdagi skrepka → Шаблоны, Быстрые кнопки, Чек без квитанции, Отправить позже,
# Заметка; chatlar tepasidagi «shablon qo'shish» — «o'rgansin, ammo chat o'qimasin»). Havolalar: 📎 menyu (id/class'ida
# «attachmenu») ichidagi hamma GET manzil, manzilida shu bo'limlar so'zi yoki yonida ularning nomi yozilgani.
# Faqat GET (sahifani ko'rish); o'chirish/yuborish/chiqish va lidning fayllari (rasm, video, hujjat) — umuman olinmaydi.
MENU_WORD = re.compile(r"templ|tpl|snippet|canned|preset|macro|remind|attach|quick|schedul|later|delay|note|шаблон", re.I)
# Cheklar (egasi, 2026-12-08: «cheklar bo'limiga kirmaydigan qilib qo'y») — manzili ham, 📎 menyudagi tugmasi ham ochilmaydi
NO_MONEY = re.compile(r"/money|receipt|cheque|чек|квитанц|kvitan", re.I)
URL_ATTR = re.compile(r"""\b(?:href|hx-get|data-[\w-]*(?:url|href|src|get))\s*=\s*["'](/[^"'#\s]+)["']""", re.I)
MENU_NEAR = re.compile(r"""\b(?:href|hx-get|data-[\w-]*(?:url|href|src|get))\s*=\s*["'](/[^"'#\s]+)["'][^>]*>"""
                       r"""(?:[^<]{0,120}<(?!/?(?:a|button|li)\b)[^>]*>){0,4}[^<]{0,120}"""
                       r"""(?:шаблон|быстрые\s+кнопки|отправить\s+позже|заметк)""", re.I)
UNSAFE = re.compile(r"delete|remove|/del\b|logout|signout|exit|send|archive|close|block|ban\b|/auth|/api/|download"
                    r"|/media/|/files?/|\.(?:jpe?g|png|gif|webp|heic|mp4|mov|webm|ogg|oga|mp3|m4a|pdf|zip)\b", re.I)
# /static/, /chats/static/, /push/static/ … — CRM bo'limlarining dastur fayllari (chat va 📎 menyu /chats/static/ da)
STATIC_JS = re.compile(r"""<script\b[^>]*?\bsrc\s*=\s*["'](/(?:[\w-]+/)?static/[^"'?#]+\.m?js)(?:\?[^"']*)?["']""", re.I)
JS_SKIP = ("htmx", "idiomorph", "telegram-web-app", "/vendor/")   # tayyor kutubxonalar — CRM'ning o'z kodi emas
MAX_MENU_PAGES = 12
MAX_JS = 45


class _AttachMenu(HTMLParser):
    """📎 menyu ichidagi GET manzillar (so'zidan qat'i nazar); data-attach tugmasining o'z manzillari.
    Tugma cheklarga tegishli bo'lsa (atributida yoki yozuvida «чек/квитанция/receipt») — uning manzillari olinmaydi."""
    WRITE = {"hx-post", "hx-put", "hx-patch", "hx-delete", "action", "formaction"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[dict] = []                    # {inside, own, urls, text, money}
        self.urls: list[str] = []

    def _close(self, f: dict) -> None:
        keep = [] if (f["own"] and (f["money"] or NO_MONEY.search(f["text"]))) else f["urls"]
        if self.stack:
            self.stack[-1]["urls"] += keep
            self.stack[-1]["text"] += " " + f["text"]
        else:
            self.urls += keep

    def handle_starttag(self, tag, attrs):
        d = {k.lower(): (v or "") for k, v in attrs}
        menu = bool(re.search(r"attach[-_]?menu", d.get("id", "") + " " + d.get("class", ""), re.I))
        inside = menu or bool(self.stack and self.stack[-1]["inside"])
        own = [v for k, v in d.items() if k not in self.WRITE and v.startswith("/") and not v.startswith("//")] \
            if (inside or "data-attach" in d) else []
        f = {"inside": inside, "own": bool(own), "urls": own, "text": "",
             "money": bool(NO_MONEY.search(" ".join(v for k, v in d.items() if k not in ("id",))))}
        if tag in VOID:
            self._close(f)
        else:
            self.stack.append(f)

    def handle_data(self, data):
        if self.stack and self.stack[-1]["inside"]:
            self.stack[-1]["text"] += data

    def handle_endtag(self, tag):
        if tag not in VOID and self.stack:
            self._close(self.stack.pop())

    def close(self):
        super().close()
        while self.stack:
            self._close(self.stack.pop())


def _menu_links(html: str) -> list[str]:
    import html as _h
    found = [m.group(1) for m in URL_ATTR.finditer(html) if MENU_WORD.search(m.group(1))]
    # «yonida nomi yozilgan» — ID'li manzil (lid chati) bo'lsa olinmaydi: lid xabarida shu so'z bo'lishi mumkin
    found += [u for u in (m.group(1) for m in MENU_NEAR.finditer(html)) if "{id}" not in _mask_path(u)]
    p = _AttachMenu()
    try:
        p.feed(html)
        p.close()
    except Exception:
        pass
    found += p.urls
    return [u for u in dict.fromkeys(_h.unescape(u) for u in found) if not UNSAFE.search(u) and not NO_MONEY.search(u)]


async def init_data(client, username: str) -> tuple[str, str]:
    """Telegram'dan yangi kirish ruxsati (initData) — mini app ochilgandagidek. Har kirishga yangisi kerak."""
    from telethon.tl.functions.messages import RequestWebViewRequest
    url = await menu_url(client, username)
    ent = await client.get_entity(username)
    res = await client(RequestWebViewRequest(peer=ent, bot=ent, platform="android", from_bot_menu=True, url=url))
    data = parse_qs(urlsplit(res.url).fragment).get("tgWebAppData", [""])[0]
    if not data:
        raise ProbeError("Telegram CRM uchun ruxsat bermadi")
    return url, data


def _csrf(html: str) -> str:
    m = re.search(r'<meta[^>]+name=["\']csrf-token["\'][^>]+content=["\']([^"\']+)', html) or \
        re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']csrf-token', html)
    return m.group(1) if m else ""


async def _rjson(resp) -> dict:
    try:
        return await resp.json(content_type=None)
    except Exception:
        return {}


PIN_WHY = {
    "pin_locked": "CRM PIN'i bloklangan (ko'p noto'g'ri urinish) — telefonda CRM'ni ochib «Забыли PIN?» orqali tiklang",
    "pin_blocked": "CRM bu akkauntga PIN bilan kirishni yopgan — telefonda CRM'da «Забыли PIN?» orqali tiklang",
    "pin_exists": "CRM PIN'ni qayta qo'yishni so'rayapti — telefonda CRM'ni ochib PIN'ni tasdiqlang",
    "csrf": "CRM himoya kodini (csrf) qabul qilmadi",
    "unauthorized": "CRM kirishni unutdi (sessiya tugagan) — qayta urining",
    "invalid": "CRM kirishni unutdi (sessiya tugagan) — qayta urining",
    "pin_not_set": "bu akkauntda CRM PIN'i hali qo'yilmagan — avval telefonda CRM'ga kirib PIN qo'ying",
}


async def _post(s, url: str, body: dict, hdr: dict, origin: str) -> tuple[int, dict]:
    """JSON POST; CRM «csrf» desa — yangi himoya kodini (/api/v1/csrf) olib, bir marta qayta (sayt o'zi ham shunday
    qiladi: app.js freshToken). Kirishdan keyin kod almashadi — eski sahifadagisi yaramaydi."""
    async with s.post(url, json=body, headers=hdr) as r:
        st, b = r.status, await _rjson(r)
    if st == 403 and b.get("error") == "csrf":
        async with s.get(origin + "/api/v1/csrf", headers={"X-Requested-With": "crm", "Referer": hdr.get("Referer", origin)}) as r:
            tok = (await _rjson(r)).get("token") if r.status < 400 else None
        if tok and tok != hdr.get("X-CSRF-Token"):
            hdr["X-CSRF-Token"] = tok
            async with s.post(url, json=body, headers=hdr) as r:
                st, b = r.status, await _rjson(r)
    return st, b


async def sign_in(s, client, username: str, key: str, ask_pin) -> str:
    """CRM'ga kirish: Telegram ruxsati (+ qurilma kaliti); yangi qurilmaga — PIN (egasi botga yozadi). -> yangi kalit."""
    for attempt in (1, 2):
        url, init = await init_data(client, username)
        page = clean(url)
        p = urlsplit(page)
        origin = f"{p.scheme}://{p.netloc}"
        async with s.get(page) as r:
            html = await r.text(errors="ignore")
        hdr = {"Origin": origin, "Referer": page, "X-Requested-With": "crm"}
        if _csrf(html):
            hdr["X-CSRF-Token"] = _csrf(html)
        body = {"initData": init, **({"key": key} if key else {})}
        st, b = await _post(s, origin + "/auth/tma", body, hdr, origin)
        if st == 401 and b.get("error") == "device_key" and key and attempt == 1:
            key = ""                                    # eski kalit — CRM tanimadi: yangidan (PIN bilan)
            continue
        if st == 403 and b.get("error") == "no_access":
            raise ProbeError("bu akkauntga CRM'ga kirish ruxsati berilmagan")
        if st >= 400:
            e = b.get("error", "")
            raise ProbeError(f"{PIN_WHY.get(e, 'CRM kiritmadi')} ({st} {e})".replace(" )", ")"))
        if b.get("drop_key"):
            key = ""
        key = b.get("key") or key
        if b.get("pin"):
            pin_page = f"{origin}/auth/pin?s={quote(str(b['pin']))}"
            async with s.get(pin_page) as r:
                ph = await r.text(errors="ignore")
            if re.search(r'data-state-pin=["\'](set|renew)["\']', ph):
                raise ProbeError("bu akkauntda CRM PIN'i hali qo'yilmagan — avval telefonda CRM'ga kirib PIN qo'ying")
            ph_hdr = {"Origin": origin, "Referer": pin_page, "X-Requested-With": "crm",
                      "X-CSRF-Token": _csrf(ph) or hdr.get("X-CSRF-Token", "")}
            note = ""
            for _try in range(3):
                pin = await ask_pin(note)
                if not pin:
                    raise ProbeError("PIN kiritilmadi")
                st, b = await _post(s, origin + "/auth/pin", {"pin": pin, "nokey": True}, ph_hdr, origin)
                if st < 400:
                    return b.get("key") or key
                e = b.get("error", "")
                if b.get("wait"):
                    raise ProbeError(f"CRM {b['wait']} soniya kutishni so'radi — keyinroq qayta urining")
                if e == "pin_wrong":
                    note = f"PIN noto'g'ri — qolgan urinish: {b.get('left', '?')}"
                    continue
                raise ProbeError(f"{PIN_WHY.get(e, 'CRM PIN’ni qabul qilmadi')} ({st} {e})".replace(" )", ")"))
            raise ProbeError("PIN 3 marta noto'g'ri")
        return key
    raise ProbeError("CRM kiritmadi")


async def pages(client, username: str, key: str, ask_pin, session_factory=None) -> tuple[bytes, dict, str]:
    """Kirib: bosh sahifa, chatlar ro'yxati, bitta chat — faqat SKELETI. -> (zip, statistika, yangi kalit)."""
    import aiohttp
    make = session_factory or (lambda: aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=40), headers={"User-Agent": UA, "Accept": "text/html,*/*"}))
    out: dict[str, str] = {}
    info: dict = {}
    async with make() as s:
        new_key = await sign_in(s, client, username, key, ask_pin)
        base = clean(await menu_url(client, username))
        root = f"{urlsplit(base).scheme}://{urlsplit(base).netloc}"
        want = [("bosh_sahifa", root + "/"), ("chatlar", root + "/chats")]
        got_chat = False
        chat_path = ""
        links: list[str] = []                           # 📎 menyu / shablon bo'limlariga olib boradigan havolalar
        scripts: list[str] = []                         # /static/*.js — kirgandan keyin yuklanadigan dastur fayllari

        def harvest(h: str) -> None:
            links.extend(_menu_links(h))
            scripts.extend(m.group(1) for m in STATIC_JS.finditer(h))

        for label, u in want:
            async with s.get(u, allow_redirects=True) as r:
                if "/auth/" in str(r.url.path):
                    raise ProbeError("CRM kirgandan keyin ham kirish sahifasiga qaytardi")
                html = await r.text(errors="ignore")
            sk, meta = skeleton(html)
            out[label] = sk
            info[label] = meta
            harvest(html)
            if label == "chatlar" and not got_chat:
                # lid chati — ID'li havola (/chats/funnel, /chats/templates kabi bo'limlar emas)
                chat_path = next((x for x in re.findall(r'href=["\'](/chats/[A-Za-z0-9_\-]+)["\']', html)
                                  if "{id}" in _mask_path(x) and not MENU_WORD.search(x)), "")
                if chat_path:
                    got_chat = True
                    async with s.get(root + chat_path) as r2:
                        h2 = await r2.text(errors="ignore")
                    sk2, meta2 = skeleton(h2)
                    out["bitta_chat"] = sk2
                    info["bitta_chat"] = meta2
                    harvest(h2)
                    del h2
            del html                                    # asl sahifa saqlanmaydi
        # 📎 menyu bo'limlari: topilgan havolalar bo'yicha 2 qavatgacha, faqat GET, faqat skelet
        info["menyu_havolalar"] = [_mask_path(u) for u in dict.fromkeys(links)]
        queue, seen, n = list(dict.fromkeys(links)), {"/", "/chats", chat_path}, 0
        first = set(queue)                              # sahifalarning o'zida topilganlar; ichkaridagilar — faqat yangi bo'lim
        while queue and n < MAX_MENU_PAGES:
            u = queue.pop(0)
            path = u.split("?", 1)[0]
            if u in seen or path in seen or UNSAFE.search(u) or NO_MONEY.search(u):
                continue
            if u not in first and "{id}" in _mask_path(path):
                continue                                # ichkaridagi alohida yozuv (masalan bitta chek) — kerak emas
            seen.update((u, path))
            h3 = ""
            for hx in ({}, {"HX-Request": "true"}):     # htmx bo'lagi bo'lsa — sayt o'zi kabi so'raladi
                async with s.get(root + u, headers=hx, allow_redirects=True) as r:
                    if "/auth/" in str(r.url.path) or r.status >= 400:
                        continue
                    ctype = r.headers.get("Content-Type", "")
                    if not re.search(r"html|json", ctype):  # rasm/video/hujjat — o'qilmaydi
                        break
                    h3 = await r.text(errors="ignore")
                break
            if not h3:
                continue
            n += 1
            label = f"menyu_{n}"
            if "json" in ctype:                          # ma'lumot — faqat kalitlar tuzilishi, qiymatlarsiz
                try:
                    shape = _shape(_json.loads(h3))
                except ValueError:
                    shape = None
                out[label] = _json.dumps(shape, ensure_ascii=False, indent=1)
                info[label] = {"url": _mask_path(u), "json": True}
            else:
                sk3, meta3 = skeleton(h3)
                out[label] = sk3
                info[label] = {"url": _mask_path(u), **meta3}
                queue.extend(x for x in _menu_links(h3) if x not in seen)
                scripts.extend(m.group(1) for m in STATIC_JS.finditer(h3))
            del h3
        # dastur fayllari (CRM'ning o'z kodi — hamma uchun bir xil, lid ma'lumoti yo'q)
        js: dict[str, bytes] = {}
        for u in dict.fromkeys(scripts):
            if len(js) >= MAX_JS or any(k in u for k in JS_SKIP) or NO_MONEY.search(u):
                continue
            async with s.get(root + u) as r:
                if r.status >= 400 or "/auth/" in str(r.url.path):
                    continue
                body = await r.read()
            if len(body) <= MAX_FILE:
                js[u.lstrip("/")] = body
        info["dastur_fayllari"] = sorted(js)
    readme = "\n".join([
        "CRM sahifalari — SKELET (RD CONTROL bot, 🔍 CRM'ni o'rganish, 2-qadam)",
        f"Olingan: {time.strftime('%Y-%m-%d %H:%M')}",
        "",
        "Har sahifadan HAMMA YOZUV olib tashlangan: matnlar (… bilan belgilangan), ismlar, xabarlar, raqamlar (0),",
        "uzun ID lar (ID / {id}), @username (@user), tashqi havolalar (faqat sayt nomi), ichki skriptlar va uslublar.",
        "Faqat teglar, tugmalar va qaysi manzilga so'rov ketishi qoldi.",
        "",
        "Sahifalar: " + ", ".join(out),
        "📎 menyu va shablon bo'limlari: " + (", ".join(info["menyu_havolalar"]) or "havola topilmadi")
        + " (menyu_N — o'sha sahifalar skeleti; faqat ko'rildi, hech narsa yaratilmadi/yuborilmadi)",
        "dastur/ — kirgandan keyin yuklanadigan CRM dastur fayllari (/static/*.js): " + str(len(js)) + " ta",
    ])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", readme)
        z.writestr("summary.json", _json.dumps(info, ensure_ascii=False, indent=1))
        for label, sk in out.items():
            z.writestr(f"{label}.json" if info.get(label, {}).get("json") else f"{label}.html", sk)
        for path, body in js.items():
            z.writestr("dastur/" + path, body)
    return buf.getvalue(), {"pages": list(out)}, new_key


def _shape(v, depth: int = 0):
    """JSON'ning faqat tuzilishi: kalitlar qoladi, har qiymat o'rnida turi (matn/son/…), ro'yxatdan bitta namuna."""
    if depth > 6:
        return "…"
    if isinstance(v, dict):
        return {(k if re.fullmatch(r"[A-Za-z_][A-Za-z_\-]{0,30}", str(k)) else "·"): _shape(x, depth + 1)
                for k, x in list(v.items())[:40]}
    if isinstance(v, list):
        return [_shape(v[0], depth + 1)] if v else []
    return {str: "matn", bool: "ha/yo'q", int: "son", float: "son"}.get(type(v), "bo'sh" if v is None else "…")
