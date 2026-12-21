"""🎲 Push matnining variantlari (egasi, 2026-12-21: «10–15 ta lidga bitta matn, keyingisiga boshqa — Telegram
qoidalariga amal qilyapmiz; har safar yangi Push kiritish kerak bo'lyapti»; «har biriga tasodifiy ketsin»).

Ikki usul, bittasida ikkalasi ham bo'lishi mumkin:
* ``{Assalomu alaykum|Salom|Hayrli kun}! {Narxlar tushdi|Chegirma boshlandi}`` — bot bo'laklardan turli matnlar yig'adi
  (3 × 2 = 6 xil). Ichma-ich ham bo'ladi: ``{Salom{!|,} do'stim|Assalomu alaykum}``; bo'sh tanlov — ``{|hurmatli }``.
* Tayyor matnlar alohida qatordagi ``---`` bilan ajratiladi — har biri bitta variant (ichida ``{…|…}`` ham bo'lishi
  mumkin).
* Yoki raqamlab: ``1) Xayrli kech`` / ``2) Assalomu alaykum`` / ``3) Salom`` (``1.`` ham, raqam alohida qatorda ham). Faqat matn «1» bilan
  boshlansa va raqamlar 1, 2, 3… tartibida kelsa — oddiy matn ichidagi ro'yxat («Bizda: 1) … 2) …») bo'linmaydi.

Bot matnni o'zi o'ylab topmaydi — faqat siz yozgan bo'laklarni yig'adi. Tayyor matn (``{…|…}`` siz) — aynan siz
yozgandek, bitta harfi ham o'zgarmaydi (egasi, 2026-12-21: «tayyor 10 xil matn berdim — o'zgartirmasdan yuborsin»).
``{…|…}`` dan yig'ilgan matn tartibga keltiriladi: ortiqcha bo'shliq, tinish belgisi oldidagi bo'shliq olib tashlanadi,
gap bosh harf bilan boshlanadi. Aynan bir xil takrorlar yo'q, eng ko'pi ``MAX`` ta (ko'p bo'lsa — tasodifiy, lekin har
xil bo'laklardan).
"""
from __future__ import annotations

import random
import re

MAX = 20                       # bitta Push'ga eng ko'pi shuncha variant (har biri CRM'da alohida shablon)
ENUM_MAX = 5000                # shundan kam bo'lsa — hammasi sanab chiqiladi, ko'p bo'lsa — tasodifiy yig'iladi
# Alohida qatordagi chiziqlar: «---», «--» va iPhone o'zi almashtirgani «—-», «—», «–» ham (egasi, 2026-12-21: «10 ta
# Push yozdim — qanday yuborsam shunday jo'natibdi»: iPhone «---» ni «—-» qilgan, bot ajratmagan edi).
SEP = re.compile(r"(?m)^[^\S\n]*(?:[-\u2010\u2011\u2012\u2013\u2014\u2015\u2212]{2,}|[\u2012\u2013\u2014\u2015])[^\S\n]*$")


# Raqamli ro'yxat: «1) …», «1 )», «1. …» (egasi, 2026-12-21: «1) xayrli kech 2) Assalomu alaykum 3) salom — bunaqasini
# ham tanib olishi kerak»), raqam alohida qatorda, matn ostida ham («1⏎matn⏎2⏎matn»). «1.5 mln» — raqam, ro'yxat emas.
NUM = re.compile(r"(?m)^[^\S\n]*(\d{1,2})(?:[^\S\n]*(?:\)|\.(?!\d))|(?=[^\S\n]*$))[^\S\n]*")


def _numbered(text: str) -> list[str] | None:
    """Matn «1)» bilan boshlanib, 1, 2, 3… tartibida raqamlangan bo'lsa — bandlar; aks holda None."""
    ms = list(NUM.finditer(text))
    if len(ms) < 2 or ms[0].group(1) != "1" or text[:ms[0].start()].strip():
        return None
    seq, want = [], 1
    for m in ms:
        if int(m.group(1)) == want:            # tartibdan tashqari raqam — o'sha band matnining bir qismi
            seq.append(m)
            want += 1
    if len(seq) < 2:
        return None
    ends = [m.start() for m in seq[1:]] + [len(text)]
    return [text[m.end():e].strip() for m, e in zip(seq, ends)]


def _parts(text: str) -> list[str]:
    """Tayyor matnlar: raqamli ro'yxat bandlari yoki «---» bilan ajratilgan qismlar."""
    items = _numbered(text)
    return items if items is not None else SEP.split(text)


# ------------------------------------------------------------ {a|b} ni o'qish: matn → daraxt
def _parse(s: str, i: int = 0, inner: bool = False):
    """-> (ketma-ketlik, keyingi indeks). Ketma-ketlik — satrlar va tanlovlar ([ketma-ketlik, ...]) ro'yxati."""
    seq, buf = [], []
    while i < len(s):
        ch = s[i]
        if ch == "{":
            choice, j = _choice(s, i + 1)
            if choice is None:                  # yopilmagan yoki «|» siz — oddiy matn
                buf.append(ch)
                i += 1
                continue
            if buf:
                seq.append("".join(buf))
                buf = []
            seq.append(choice)
            i = j
            continue
        if inner and ch in "|}":
            break
        buf.append(ch)
        i += 1
    if buf:
        seq.append("".join(buf))
    return seq, i


def _choice(s: str, i: int):
    """«{» dan keyin: -> ([ketma-ketlik, ...], «}» dan keyingi indeks) yoki (None, i) — tanlov emas."""
    opts = []
    while True:
        seq, j = _parse(s, i, inner=True)
        opts.append(seq)
        if j >= len(s):
            return None, i
        if s[j] == "}":
            return (opts, j + 1) if len(opts) > 1 else (None, i)
        i = j + 1                               # «|»


def _count(seq) -> int:
    n = 1
    for x in seq:
        if isinstance(x, list):
            n *= sum(_count(o) for o in x)
            if n > ENUM_MAX:
                return n
    return n


def _all(seq) -> list[str]:
    out = [""]
    for x in seq:
        if isinstance(x, str):
            out = [a + x for a in out]
        else:
            opts = [b for o in x for b in _all(o)]
            out = [a + b for a in out for b in opts]
    return out


def _one(seq, rnd) -> str:
    return "".join(x if isinstance(x, str) else _one(rnd.choice(x), rnd) for x in seq)


# ------------------------------------------------------------ chiroyli qilish
def tidy(t: str) -> str:
    """Ortiqcha bo'shliqlar, tinish belgisi oldidagi bo'shliq, bo'sh qatorlar; gap — bosh harf bilan."""
    lines = []
    for line in t.replace("\r", "").split("\n"):
        line = re.sub(r"[ \t]{2,}", " ", line).strip()
        line = re.sub(r"\s+([,.!?:;…)])", r"\1", line)
        line = re.sub(r"([(«])\s+", r"\1", line)
        line = re.sub(r"([,;])(?=[^\s\d»)\"'])", r"\1 ", line)
        line = re.sub(r"([.!?])\1{3,}", r"\1\1\1", line)
        lines.append(line)
    t = "\n".join(lines)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    t = re.sub(r"^([^\w]*)(\w)", lambda m: m.group(1) + m.group(2).upper(), t, count=1)
    t = re.sub(r"([.!?]\s+)([^\W\d_])", lambda m: m.group(1) + m.group(2).upper(), t)
    return t


# ------------------------------------------------------------ asosiy
def has_variants(text: str) -> bool:
    return bool(SEP.search(text or "")) or _numbered((text or "").strip()) is not None \
        or _count(_parse(text or "")[0]) > 1


def build(text: str, limit: int = MAX, rnd: random.Random | None = None) -> list[str]:
    """Matndan variantlar: ``---`` bilan ajratilgan qismlar, har biridagi ``{…|…}`` yig'ilgan. Takrorsiz, chiroyli,
    eng ko'pi ``limit`` ta. Variant bo'lmasa — [matnning o'zi] (o'zgartirilmagan)."""
    rnd = rnd or random.Random()
    text = (text or "").strip()
    if not has_variants(text):
        return [text] if text else []
    pools = []
    for part in _parts(text):
        part = part.strip()
        if not part:
            continue
        seq = _parse(part)[0]
        n = _count(seq)
        if n == 1:                              # tayyor matn — o'zgarmaydi
            pools.append([part])
            continue
        if n <= ENUM_MAX:
            got = list(dict.fromkeys(tidy(x) for x in _all(seq)))
            rnd.shuffle(got)
        else:                                   # juda ko'p — tasodifiy, takrorsiz
            got, seen = [], set()
            for _ in range(limit * 40):
                x = tidy(_one(seq, rnd))
                if x not in seen:
                    seen.add(x)
                    got.append(x)
                if len(got) >= limit:
                    break
        pools.append([x for x in got if x])
    out, seen = [], set()
    while len(out) < limit and any(pools):     # har qismdan navbat bilan — hammasi teng ishtirok etadi
        for pool in pools:
            while pool:
                x = pool.pop(0)
                if x not in seen:
                    seen.add(x)
                    out.append(x)
                    break
            if len(out) >= limit:
                break
    return out


def total(text: str) -> int:
    """Nechta variant chiqishi mumkin (cheklovsiz) — ekranda «6 xil» deyish uchun."""
    text = (text or "").strip()
    if not has_variants(text):
        return 1 if text else 0
    return sum(min(_count(_parse(p.strip())[0]), ENUM_MAX + 1) for p in _parts(text) if p.strip())
