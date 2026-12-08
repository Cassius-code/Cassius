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
from urllib.parse import urljoin, urlsplit, urlunsplit

log = logging.getLogger("crm_probe")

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
