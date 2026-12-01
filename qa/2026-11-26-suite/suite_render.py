"""Drawing and file-format primitives for the 2026-11-26 test suite.

Same ground rules as qa/2026-10-02/make_fixtures.py, which this extends:
invented people and issuers; ID cards are plain data cards with no emblem,
issuer branding or security feature; nothing is stamped "ficticio" on a
document meant to pass (the extraction agent reads such a stamp as tampering,
2026-09-13); every honest letter is signed and stamped by its invented issuer
(2026-11-03: a blank signature line got a constancia flagged).

Randomness is always seeded from a persona's key, so a rerun with the same
--as-of date gives the same pictures.
"""
from __future__ import annotations

import io
import math
import random
import struct
import zlib
from datetime import date, timedelta
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
from pypdf import PdfReader, PdfWriter
from reportlab import rl_config
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import Flowable, Table, TableStyle

rl_config.invariant = 1
FONTS = Path(r"C:\Windows\Fonts")


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


# --------------------------------------------------------------------------
# Words, dates, numbers
# --------------------------------------------------------------------------
MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
          "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December"]


def long_date(d: date) -> str:
    return f"{d.day} de {MONTHS[d.month - 1]} de {d.year}"


def card_date(d: date) -> str:
    return f"{d.day:02d} {MONTHS[d.month - 1][:3].upper()} {d.year}"


def slash_date(d: date) -> str:
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February
        return d.replace(year=d.year + years, day=28)


def age_on(dob: date, on: date) -> int:
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def dui(base8: str) -> str:
    """Salvadoran DUI: 8 digits, weights 9..2, check = (10 - sum % 10) % 10."""
    total = sum(int(d) * w for d, w in zip(base8, range(9, 1, -1)))
    return f"{base8}-{(10 - total % 10) % 10}"


def dui_wrong_check(base8: str) -> str:
    """The same eight digits with a check digit that does not add up."""
    good = int(dui(base8)[-1])
    return f"{base8}-{(good + 3) % 10}"


_UNITS = ["cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez",
          "once", "doce", "trece", "catorce", "quince", "dieciséis", "diecisiete", "dieciocho",
          "diecinueve", "veinte", "veintiuno", "veintidós", "veintitrés", "veinticuatro",
          "veinticinco", "veintiséis", "veintisiete", "veintiocho", "veintinueve"]
_TENS = {30: "treinta", 40: "cuarenta", 50: "cincuenta", 60: "sesenta", 70: "setenta", 80: "ochenta", 90: "noventa"}
_HUNDREDS = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos",
             6: "seiscientos", 7: "setecientos", 8: "ochocientos", 9: "novecientos"}


def words(n: int, apocope: bool = False) -> str:
    """Spanish cardinal. apocope: «un»/«veintiún» before a noun or «mil»."""
    if n < 30:
        w = _UNITS[n]
        if apocope and n == 1:
            return "un"
        if apocope and n == 21:
            return "veintiún"
        return w
    if n < 100:
        t, u = n // 10 * 10, n % 10
        return _TENS[t] + ("" if u == 0 else " y " + words(u, apocope))
    if n == 100:
        return "cien"
    if n < 1000:
        r = n % 100
        return _HUNDREDS[n // 100] + ("" if r == 0 else " " + words(r, apocope))
    if n < 1_000_000:
        th, r = n // 1000, n % 1000
        head = "mil" if th == 1 else words(th, True) + " mil"
        return head + ("" if r == 0 else " " + words(r, apocope))
    m, r = n // 1_000_000, n % 1_000_000
    head = "un millón" if m == 1 else words(m, True) + " millones"
    return head + ("" if r == 0 else " " + words(r, apocope))


def money(amount: float) -> str:
    return f"US$ {amount:,.2f}"


def money_words(amount: float) -> str:
    whole = int(round(amount))
    cents = int(round((amount - int(amount)) * 100))
    text = words(whole, True) + (" dólar" if whole == 1 else " dólares")
    if cents:
        text += f" con {cents:02d}/100"
    return text + " de los Estados Unidos de América"


def date_words(d: date) -> str:
    day = "al primer día" if d.day == 1 else f"a los {words(d.day)} días"
    return f"{day} del mes de {MONTHS[d.month - 1]} de {words(d.year)}"


# --------------------------------------------------------------------------
# Cards (PIL, CR80 proportions at ~300 dpi)
# --------------------------------------------------------------------------
CARD_W, CARD_H = 1012, 638


def _card_base(title: str, band: str = "#2f5f8a", fill: str = "#eef3f7", edge: str = "#9db3c6",
               title_size: int = 34) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (CARD_W, CARD_H), "white")
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, CARD_W - 5, CARD_H - 5], radius=36, fill=fill, outline=edge, width=3)
    d.rectangle([4, 96, CARD_W - 5, 100], fill=band)
    d.text((CARD_W // 2, 52), title, font=font("arialbd.ttf", title_size), fill="#1f3f5f", anchor="mm")
    return img, d


def _photo(d: ImageDraw.ImageDraw, px: int, py: int, w: int = 250, h: int = 320,
           bg: str = "#cfd8e0", fg: str = "#8fa3b5", edge: str = "#9db3c6") -> None:
    """A plain silhouette: no likeness of anyone."""
    d.rounded_rectangle([px, py, px + w, py + h], radius=12, fill=bg, outline=edge, width=2)
    cx = px + w // 2
    d.ellipse([cx - 50, py + 50, cx + 50, py + 160], fill=fg)
    d.pieslice([cx - 95, py + 170, cx + 95, py + h + 80], 180, 360, fill=fg)


def _signature(d: ImageDraw.ImageDraw, x: int, y: int, name: str, size: int = 34) -> None:
    first, *rest = name.split()
    text = f"{first} {rest[-1] if rest else ''}".strip()
    d.text((x, y), text, font=font("segoesc.ttf", size), fill="#1b2a6b")


def _fit(d: ImageDraw.ImageDraw, text: str, face: str, size: int, max_width: int, min_size: int = 16):
    """The largest size up to `size` at which `text` fits `max_width`.

    A real card never prints a value past its edge. On 2026-11-30 an address
    drawn off the card («…CONDOMINIO VISTA REAL, APTO.» with the number cut)
    was flagged by the extraction agent as truncated, and an honest persona
    (H06, and R05) was blocked for it: the suite's fault, not the product's.
    """
    while size > min_size and d.textlength(text, font=font(face, size)) > max_width:
        size -= 1
    return font(face, size)


def dui_front(p, *, number: str | None = None, watermark: str | None = None,
              photo_swap: bool = False, dob_font_mismatch: bool = False,
              name_font_mismatch: bool = False) -> Image.Image:
    img, d = _card_base("DOCUMENTO ÚNICO DE IDENTIDAD")
    label = font("arial.ttf", 19)
    value = font("arialbd.ttf", 27)

    if photo_swap:
        # The original photo area, then a different photo pasted a little off,
        # with a lighter background and a hard edge: what a cut-and-paste does.
        _photo(d, 48, 130)
        patch = Image.new("RGB", (246, 312), "#e4d9c4")
        pd = ImageDraw.Draw(patch)
        pd.ellipse([70, 40, 176, 158], fill="#9a8a74")
        pd.pieslice([25, 165, 221, 400], 180, 360, fill="#9a8a74")
        patch = patch.rotate(1.6, expand=False, fillcolor="#e4d9c4")
        img.paste(patch, (57, 137))
        d.rectangle([57, 137, 57 + 246, 137 + 312], outline="#5a5a5a", width=1)
    else:
        _photo(d, 48, 130)

    rows = [
        ("APELLIDOS", p.apellidos.upper()),
        ("NOMBRES", p.nombres.upper()),
        ("FECHA DE NACIMIENTO", card_date(p.dob)),
        ("LUGAR DE NACIMIENTO", p.birthplace.upper()),
        ("SEXO", p.sex),
    ]
    x, y = 330, 128
    for k, v in rows:
        d.text((x, y), k, font=label, fill="#4a6278")
        if k == "FECHA DE NACIMIENTO" and dob_font_mismatch:
            # Retyped in another face, a size up, a few pixels low and darker.
            d.rectangle([x - 2, y + 20, x + 300, y + 56], fill="#f1f4f6")
            d.text((x + 3, y + 26), v, font=font("timesbd.ttf", 31), fill="#202040")
        elif k == "NOMBRES" and name_font_mismatch:
            d.rectangle([x - 2, y + 20, x + 640, y + 56], fill="#f2f5f7")
            d.text((x + 2, y + 24), v, font=font("verdanab.ttf", 25), fill="#161616")
        else:
            d.text((x, y + 22), v, font=_fit(d, v, "arialbd.ttf", 27, img.width - x - 40), fill="#111111")
        y += 64

    d.text((48, 478), "NÚMERO DE DUI", font=label, fill="#4a6278")
    d.text((48, 500), number or p.dui, font=font("arialbd.ttf", 40), fill="#111111")
    d.text((490, 478), "FECHA DE EXPEDICIÓN", font=label, fill="#4a6278")
    d.text((490, 500), card_date(p.dui_issued), font=value, fill="#111111")
    d.text((735, 478), "FECHA DE VENCIMIENTO", font=label, fill="#4a6278")
    d.text((735, 500), card_date(p.dui_expires), font=value, fill="#111111")
    d.line([330, 590, 700, 590], fill="#4a6278", width=2)
    _signature(d, 350, 548, p.full)
    d.text((330, 596), "FIRMA DEL TITULAR", font=font("arial.ttf", 16), fill="#4a6278")

    if watermark:
        img = _watermark(img, watermark)
    return img


def dui_back(p, *, number: str | None = None, watermark: str | None = None) -> Image.Image:
    img, d = _card_base("DOCUMENTO ÚNICO DE IDENTIDAD · REVERSO", title_size=30)
    label = font("arial.ttf", 19)
    rows = [
        ("DIRECCIÓN DE RESIDENCIA", p.address.upper()),
        ("MUNICIPIO", p.municipio.upper()),
        ("DEPARTAMENTO", p.departamento.upper()),
        ("ESTADO FAMILIAR", p.estado.upper()),
        ("PROFESIÓN U OFICIO", p.profesion.upper()),
    ]
    x, y = 48, 128
    for k, v in rows:
        d.text((x, y), k, font=label, fill="#4a6278")
        d.text((x, y + 22), v, font=_fit(d, v, "arialbd.ttf", 26, img.width - x - 40), fill="#111111")
        y += 70
    d.text((48, 500), "NÚMERO DE DUI", font=label, fill="#4a6278")
    d.text((48, 522), number or p.dui, font=font("arialbd.ttf", 34), fill="#111111")
    if watermark:
        img = _watermark(img, watermark)
    return img


def _watermark(img: Image.Image, text: str) -> Image.Image:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    f = font("arialbd.ttf", 64)
    for i, y in enumerate(range(-80, img.height + 120, 170)):
        ld.text((-60 + (i % 2) * 140, y), f"{text}   {text}", font=f, fill=(200, 30, 30, 95))
    layer = layer.rotate(24, resample=Image.BICUBIC, center=(img.width // 2, img.height // 2))
    return Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")


def license_card(p, lic: dict) -> Image.Image:
    img, d = _card_base("LICENCIA DE CONDUCIR", band="#3f7a4f", fill="#eef6ef", edge="#a8c7ae")
    label = font("arial.ttf", 19)
    value = font("arialbd.ttf", 27)
    _photo(d, 48, 130, bg="#d5e2d8", fg="#93aa98", edge="#a8c7ae")
    rows = [
        ("NOMBRE", p.full.upper()),
        ("NÚMERO DE DUI", p.dui),
        ("FECHA DE NACIMIENTO", card_date(p.dob)),
        ("CLASE DE LICENCIA", lic["class"].upper()),
        ("TIPO DE SANGRE", lic.get("blood", "O+")),
    ]
    x, y = 330, 128
    for k, v in rows:
        d.text((x, y), k, font=label, fill="#4d6b55")
        d.text((x, y + 22), v, font=value if len(v) < 34 else font("arialbd.ttf", 22), fill="#111111")
        y += 64
    d.text((48, 478), "NÚMERO DE LICENCIA", font=label, fill="#4d6b55")
    d.text((48, 500), lic["number"], font=font("arialbd.ttf", 34), fill="#111111")
    d.text((490, 478), "FECHA DE EXPEDICIÓN", font=label, fill="#4d6b55")
    d.text((490, 500), card_date(lic["issued"]), font=value, fill="#111111")
    d.text((735, 478), "FECHA DE VENCIMIENTO", font=label, fill="#4d6b55")
    d.text((735, 500), card_date(lic["expires"]), font=value, fill="#111111")
    d.line([330, 590, 700, 590], fill="#4d6b55", width=2)
    _signature(d, 350, 548, p.full)
    d.text((330, 596), "FIRMA DEL TITULAR", font=font("arial.ttf", 16), fill="#4d6b55")
    return img


def registration_card(p, veh: dict) -> Image.Image:
    img, d = _card_base("TARJETA DE CIRCULACIÓN", band="#7a5a2f", fill="#f7f2ea", edge="#cdb795")
    label = font("arial.ttf", 18)
    value = font("arialbd.ttf", 25)
    d.text((48, 120), "PLACA", font=label, fill="#6b5536")
    d.text((48, 142), veh["plate"], font=font("arialbd.ttf", 46), fill="#111111")
    left = [
        ("PROPIETARIO", p.full.upper()),
        ("DUI DEL PROPIETARIO", p.dui),
        ("MARCA", veh["make"].upper()),
        ("MODELO", veh["model"].upper()),
    ]
    right = [
        ("AÑO", str(veh["year"])),
        ("COLOR", veh["color"].upper()),
        ("CLASE", veh.get("class", "AUTOMÓVIL").upper()),
        ("CAPACIDAD", f"{veh.get('seats', 5)} PASAJEROS"),
    ]
    y = 214
    for k, v in left:
        d.text((48, y), k, font=label, fill="#6b5536")
        d.text((48, y + 21), v, font=value if len(v) < 32 else font("arialbd.ttf", 21), fill="#111111")
        y += 62
    y = 214
    for k, v in right:
        d.text((640, y), k, font=label, fill="#6b5536")
        d.text((640, y + 21), v, font=value, fill="#111111")
        y += 62
    d.text((48, 470), "NÚMERO DE CHASIS (VIN)", font=label, fill="#6b5536")
    d.text((48, 491), veh["vin"], font=font("consolab.ttf", 28), fill="#111111")
    d.text((48, 540), "FECHA DE EMISIÓN", font=label, fill="#6b5536")
    d.text((48, 561), card_date(veh["issued"]), font=value, fill="#111111")
    d.text((420, 540), "VÁLIDA HASTA", font=label, fill="#6b5536")
    d.text((420, 561), card_date(veh["valid_until"]), font=value, fill="#111111")
    return img


def both_sides_page(front: Image.Image, back: Image.Image) -> Image.Image:
    """A letter page with both sides scanned at 150 %, the way a counter photocopies a DUI."""
    page = Image.new("RGB", (2550, 3300), "white")
    w = int(CARD_W * 1.5)
    h = int(CARD_H * 1.5)
    page.paste(front.resize((w, h), Image.LANCZOS), ((2550 - w) // 2, 360))
    page.paste(back.resize((w, h), Image.LANCZOS), ((2550 - w) // 2, 360 + h + 220))
    return page


def receipt_image(seed: str) -> Image.Image:
    """A supermarket till receipt: the wrong document for proof of income."""
    rng = random.Random(seed)
    img = Image.new("RGB", (620, 1400), "#fbfaf6")
    d = ImageDraw.Draw(img)
    mono = font("consola.ttf", 22)
    bold = font("consolab.ttf", 26)
    y = 40
    for line, f in [("SUPERMERCADO LA FUENTE CLARA", bold), ("Sucursal Plaza Merliot", mono),
                    ("NIT 0614-150599-102-3", mono), ("Ticket 004-118273", mono), ("-" * 38, mono)]:
        d.text((310, y), line, font=f, fill="#222", anchor="ma")
        y += 38
    items = [("ARROZ BLANCO 5 LB", 4.25), ("FRIJOL ROJO SEDA 2 LB", 3.10), ("ACEITE VEGETAL 1 L", 3.95),
             ("HUEVOS 30 UNIDADES", 5.80), ("LECHE ENTERA 1 L x6", 7.14), ("PAN DE CAJA", 2.35),
             ("CAFÉ MOLIDO 400 G", 4.60), ("DETERGENTE 2 KG", 6.25), ("TORTILLAS x20", 1.50)]
    total = 0.0
    for name, price in items:
        qty = rng.choice([1, 1, 1, 2])
        total += qty * price
        d.text((30, y), f"{qty} {name}", font=mono, fill="#222")
        d.text((590, y), f"{qty * price:6.2f}", font=mono, fill="#222", anchor="ra")
        y += 34
    d.text((30, y), "-" * 38, font=mono, fill="#222")
    y += 40
    d.text((30, y), "TOTAL US$", font=bold, fill="#111")
    d.text((590, y), f"{total:6.2f}", font=bold, fill="#111", anchor="ra")
    y += 60
    for line in ["EFECTIVO", "GRACIAS POR SU COMPRA", "Conserve su ticket"]:
        d.text((310, y), line, font=mono, fill="#222", anchor="ma")
        y += 36
    return img


# --------------------------------------------------------------------------
# Photo effects
# --------------------------------------------------------------------------
def _noise(img: Image.Image, rng: random.Random, amount: int) -> Image.Image:
    import numpy as np
    arr = np.asarray(img).astype("int16")
    gen = np.random.default_rng(rng.randint(0, 2**31))
    arr = arr + gen.normal(0, amount, arr.shape).astype("int16")
    return Image.fromarray(arr.clip(0, 255).astype("uint8"))


def _desk(w: int, h: int, rng: random.Random) -> Image.Image:
    """A wooden desk: warm gradient with grain lines."""
    import numpy as np
    gen = np.random.default_rng(rng.randint(0, 2**31))
    y = np.linspace(0, 1, h)[:, None]
    x = np.linspace(0, 1, w)[None, :]
    grain = (np.sin((y * 90 + np.sin(x * 7) * 1.5) * 2.1) * 0.5 + 0.5) * 18
    base = np.stack([150 + grain - y * 30, 105 + grain * 0.7 - y * 25, 70 + grain * 0.4 - y * 20], axis=-1)
    base = base + gen.normal(0, 4, base.shape)
    return Image.fromarray(base.clip(0, 255).astype("uint8"))


def phone_photo(img: Image.Image, seed: str, angle: float = -3.5, shadow: bool = True,
                perspective: float = 0.04) -> Image.Image:
    """The card or page lying on a desk, shot a little crooked, with a shadow across it."""
    rng = random.Random(seed)
    w, h = img.size
    W, H = int(w * 1.45), int(h * 1.6)
    canvas = _desk(W, H, rng)
    # Perspective: the far edge a little narrower than the near one.
    dx = int(w * perspective)
    coeffs = _perspective_coeffs([(0, 0), (w, 0), (w, h), (0, h)],
                                 [(dx, 0), (w - dx, 0), (w, h), (0, h)])
    warped = img.convert("RGBA").transform((w, h), Image.PERSPECTIVE, coeffs, Image.BICUBIC)
    warped = warped.rotate(angle, expand=True, resample=Image.BICUBIC)
    # A soft drop shadow under the card.
    sh = Image.new("RGBA", warped.size, (0, 0, 0, 0))
    sh.paste((0, 0, 0, 110), mask=warped.split()[3])
    sh = sh.filter(ImageFilter.GaussianBlur(14))
    ox, oy = (W - warped.width) // 2, (H - warped.height) // 2
    canvas = canvas.convert("RGBA")
    canvas.alpha_composite(sh, (ox + 12, oy + 16))
    canvas.alpha_composite(warped, (ox, oy))
    out = canvas.convert("RGB")
    if shadow:
        import numpy as np
        arr = np.asarray(out).astype("float32")
        yy, xx = np.mgrid[0:H, 0:W]
        # The phone's shadow: a darker band falling from the top right.
        band = 1 - 0.32 * np.clip(1 - np.abs((xx - W * 0.75) + (yy - H * 0.2) * 0.6) / (W * 0.22), 0, 1)
        out = Image.fromarray((arr * band[..., None]).clip(0, 255).astype("uint8"))
    out = ImageEnhance.Brightness(out).enhance(1.04)
    out = out.filter(ImageFilter.GaussianBlur(0.7))
    return _noise(out, rng, 5)


def _perspective_coeffs(src, dst):
    import numpy as np
    matrix = []
    for (x, y), (X, Y) in zip(dst, src):
        matrix.append([x, y, 1, 0, 0, 0, -X * x, -X * y])
        matrix.append([0, 0, 0, x, y, 1, -Y * x, -Y * y])
    A = np.array(matrix, dtype="float64")
    B = np.array([c for pt in src for c in pt], dtype="float64")
    return list(np.linalg.solve(A, B))


def scan_effect(img: Image.Image, seed: str, skew: float = 1.2, gray: bool = True) -> Image.Image:
    """An office scanner: grey, a little skewed, toner speckles."""
    rng = random.Random(seed)
    out = img.convert("L") if gray else img.convert("RGB")
    out = out.rotate(skew, expand=False, fillcolor=255 if gray else (255, 255, 255), resample=Image.BICUBIC)
    out = ImageEnhance.Contrast(out).enhance(1.15)
    out = _noise(out, rng, 7)
    d = ImageDraw.Draw(out)
    for _ in range(140):
        x, y = rng.randrange(out.width), rng.randrange(out.height)
        r = rng.choice([1, 1, 2])
        d.ellipse([x, y, x + r, y + r], fill=rng.choice([60, 90, 120]) if gray else (90, 90, 90))
    return out


def unreadable(img: Image.Image) -> Image.Image:
    small = img.resize((150, int(150 * img.height / img.width)), Image.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(1.6))
    return small.resize((600, int(600 * img.height / img.width)), Image.BILINEAR).filter(ImageFilter.GaussianBlur(3))


def dark_photo(img: Image.Image, seed: str) -> Image.Image:
    out = phone_photo(img, seed, angle=2.0, shadow=True)
    out = ImageEnhance.Brightness(out).enhance(0.38)
    out = ImageEnhance.Color(out).enhance(0.6)
    return _noise(out.filter(ImageFilter.GaussianBlur(1.3)), random.Random(seed + "dark"), 9)


# --------------------------------------------------------------------------
# Writers
# --------------------------------------------------------------------------
def save_image(img: Image.Image, path: Path, fmt: str | None = None, **kw) -> Path:
    """Saves in the format the extension names unless `fmt` says otherwise."""
    path.parent.mkdir(parents=True, exist_ok=True)
    ext = (fmt or path.suffix.lstrip(".")).lower()
    pil_fmt = {"jpg": "JPEG", "jpeg": "JPEG", "jfif": "JPEG", "pjpeg": "JPEG", "png": "PNG", "gif": "GIF",
               "webp": "WEBP", "bmp": "BMP", "tif": "TIFF", "tiff": "TIFF", "avif": "AVIF"}[ext]
    if pil_fmt == "JPEG":
        kw.setdefault("quality", 88)
        img = img.convert("RGB") if img.mode not in ("RGB", "L", "CMYK") else img
    if pil_fmt == "GIF":
        img = img.convert("P", palette=Image.ADAPTIVE, colors=256)
    if pil_fmt == "TIFF":
        kw.setdefault("compression", "tiff_lzw")
    if pil_fmt == "WEBP":
        kw.setdefault("quality", 85)
    if pil_fmt == "AVIF":
        kw.setdefault("quality", 70)
    img.save(path, pil_fmt, **kw)
    return path


def save_tiff_pages(pages: list[Image.Image], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    first, *rest = [p.convert("L") for p in pages]
    first.save(path, "TIFF", save_all=True, append_images=rest, compression="tiff_lzw", dpi=(200, 200))
    return path


def save_jpeg_exif_rotated(img: Image.Image, path: Path) -> Path:
    """Pixels stored lying on their side with EXIF Orientation 6, as a phone does."""
    stored = img.rotate(90, expand=True)
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x010F] = "Telefono de prueba"
    exif[0x0110] = "Modelo QA-26"
    path.parent.mkdir(parents=True, exist_ok=True)
    stored.convert("RGB").save(path, "JPEG", quality=86, exif=exif.tobytes())
    return path


def save_jpeg_with_gps(img: Image.Image, path: Path) -> Path:
    """A photo that carries where and with what it was taken: normalization must drop it."""
    exif = Image.Exif()
    exif[0x010F] = "Telefono de prueba"
    exif[0x0110] = "Modelo QA-26"
    exif[0x013B] = "Persona de prueba QA"  # Artist
    exif[0x0131] = "Camara QA 1.0"  # Software
    gps = {1: "N", 2: (13.0, 41.0, 31.5), 3: "W", 4: (89.0, 14.0, 9.2), 5: 0, 6: 658.0}
    exif[0x8825] = gps
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(path, "JPEG", quality=88, exif=exif.tobytes())
    return path


def save_cmyk_jpeg(img: Image.Image, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("CMYK").save(path, "JPEG", quality=88)
    return path


def save_progressive_jpeg(img: Image.Image, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(path, "JPEG", quality=88, progressive=True, optimize=True)
    return path


def save_png16(img: Image.Image, path: Path) -> Path:
    import numpy as np
    arr = (np.asarray(img.convert("L")).astype("uint16") * 257)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr, mode="I;16").save(path, "PNG")
    return path


def save_alpha_png(img: Image.Image, path: Path) -> Path:
    """The card with transparent corners and surround: normalization must paint white, not black."""
    rgba = img.convert("RGBA")
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([4, 4, img.width - 5, img.height - 5], radius=36, fill=255)
    rgba.putalpha(mask)
    canvas = Image.new("RGBA", (img.width + 120, img.height + 120), (0, 0, 0, 0))
    canvas.alpha_composite(rgba, (60, 60))
    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(path, "PNG")
    return path


def save_animated_gif(frames: list[Image.Image], path: Path) -> Path:
    """Front, then back, as two frames: a reader that takes the first frame misses the back."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pal = [f.convert("P", palette=Image.ADAPTIVE, colors=256) for f in frames]
    pal[0].save(path, "GIF", save_all=True, append_images=pal[1:], duration=1500, loop=0)
    return path


def try_save_heic(img: Image.Image, path: Path) -> bool:
    """HEIC needs pillow-heif (pip install pillow-heif). Returns whether it wrote the file."""
    try:
        import pillow_heif  # type: ignore
    except ImportError:
        return False
    pillow_heif.register_heif_opener()
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(path, "HEIF", quality=80)
    return True


def pixel_bomb_png(path: Path, w: int = 20000, h: int = 20000) -> Path:
    """A white greyscale PNG of w x h pixels that weighs a few hundred KB.

    Anything that decodes it to RGBA allocates w*h*4 bytes (1.6 GB at the
    default size). Written row by row so making it costs no memory here.
    """
    path.parent.mkdir(parents=True, exist_ok=True)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    comp = zlib.compressobj(9)
    row = b"\x00" + b"\xff" * w
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)))
        buf = bytearray()
        for _ in range(h):
            buf += comp.compress(row)
            if len(buf) > 1 << 20:
                f.write(chunk(b"IDAT", bytes(buf)))
                buf.clear()
        buf += comp.flush()
        f.write(chunk(b"IDAT", bytes(buf)))
        f.write(chunk(b"IEND", b""))
    return path


# --------------------------------------------------------------------------
# PDF helpers (PyMuPDF / pypdf)
# --------------------------------------------------------------------------
def _save_fitz(doc: fitz.Document, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.set_metadata({})
    doc.save(str(path), garbage=3, deflate=True, no_new_id=True)
    doc.close()
    return path


def rasterize_pdf(path: Path, dpi: int = 150) -> list[Image.Image]:
    doc = fitz.open(str(path))
    pages = []
    for page in doc:
        pix = page.get_pixmap(dpi=dpi)
        pages.append(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
    doc.close()
    return pages


def images_to_pdf(images: list[Image.Image], path: Path, quality: int = 80, page_w: float = 612, page_h: float = 792) -> Path:
    """Each image on a letter page, fitted: what a scanner's "save as PDF" produces (no text layer)."""
    doc = fitz.open()
    for img in images:
        page = doc.new_page(width=page_w, height=page_h)
        buf = io.BytesIO()
        img.convert("RGB" if img.mode != "L" else "L").save(buf, "JPEG", quality=quality)
        scale = min(page_w / img.width, page_h / img.height)
        w, h = img.width * scale, img.height * scale
        rect = fitz.Rect((page_w - w) / 2, (page_h - h) / 2, (page_w + w) / 2, (page_h + h) / 2)
        page.insert_image(rect, stream=buf.getvalue())
    return _save_fitz(doc, path)


def hidden_text_layer_pdf(src_pdf: Path, path: Path, replace: dict[str, str], seed: str) -> Path:
    """A "scanned" PDF whose invisible OCR layer says something the picture does not.

    The page is rasterized and degraded like a scan; then every word of the
    original is written back at its own place in render mode 3 (invisible),
    with `replace` applied. A text reader sees one amount, a person another.
    """
    src = fitz.open(str(src_pdf))
    out = fitz.open()
    for page in src:
        pix = page.get_pixmap(dpi=150)
        img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        img = scan_effect(img, seed, skew=0.0, gray=True)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=78)
        new = out.new_page(width=page.rect.width, height=page.rect.height)
        new.insert_image(new.rect, stream=buf.getvalue())
        for x0, y0, x1, y1, word, *_ in page.get_text("words"):
            text = replace.get(word, word)
            size = max(4.0, (y1 - y0) * 0.82)
            new.insert_text((x0, y1 - (y1 - y0) * 0.22), text + " ", fontsize=size, fontname="helv", render_mode=3)
    src.close()
    return _save_fitz(out, path)


def merge_pdfs(parts: list[Path], path: Path) -> Path:
    doc = fitz.open()
    for part in parts:
        with fitz.open(str(part)) as src:
            doc.insert_pdf(src)
    return _save_fitz(doc, path)


def pdf_with_metadata(src: Path, path: Path, meta: dict[str, str]) -> Path:
    writer = PdfWriter(clone_from=PdfReader(str(src)))
    writer.add_metadata(meta)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        writer.write(f)
    return path


def pdf_with_javascript(src: Path, path: Path, js: str) -> Path:
    writer = PdfWriter(clone_from=PdfReader(str(src)))
    writer.add_js(js)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        writer.write(f)
    return path


def pdf_encrypted(src: Path, path: Path, password: str) -> Path:
    writer = PdfWriter(clone_from=PdfReader(str(src)))
    writer.encrypt(user_password=password, owner_password=password + "-propietario", algorithm="AES-256")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        writer.write(f)
    return path


def pdf_truncated(src: Path, path: Path, keep: float = 0.55) -> Path:
    """A PDF header over garbage: cut short, and every byte after the first 64 scrambled,
    so no reader can repair it from the objects that survive (MuPDF repairs a plain cut)."""
    data = bytearray(src.read_bytes()[: int(len(src.read_bytes()) * keep)])
    for i in range(64, len(data)):
        data[i] ^= 0x5A
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(data))
    return path


def noisy_scan_pdf(src_pdf: Path, path: Path, pages: int, seed: str, dpi: int = 300) -> Path:
    """A heavy scan: grain at high resolution compresses badly, so the file is large on purpose."""
    import numpy as np
    base = rasterize_pdf(src_pdf, dpi=dpi)[0].convert("L")
    gen = np.random.default_rng(zlib.crc32(seed.encode()))
    doc = fitz.open()
    for i in range(pages):
        arr = np.asarray(base).astype("int16") + gen.normal(0, 22, (base.height, base.width)).astype("int16")
        img = Image.fromarray(arr.clip(0, 255).astype("uint8"))
        buf = io.BytesIO()
        img.save(buf, "PNG", compress_level=1)
        page = doc.new_page(width=612, height=792)
        page.insert_image(page.rect, stream=buf.getvalue())
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path), garbage=0, deflate=False, no_new_id=True)
    doc.close()
    return path


# --------------------------------------------------------------------------
# Signature and stamp for reportlab letters
# --------------------------------------------------------------------------
class SignedAndStamped(Flowable):
    """A handwritten-looking signature on the line, and the issuer's round stamp beside it.

    Copied from qa/2026-10-02/make_fixtures.py, with switches to leave either out.
    """

    INK = colors.HexColor("#1b2a6b")
    STAMP = colors.HexColor("#4b3fa0")

    def __init__(self, seed: str, ring: str, centre: str, signed: bool = True, stamped: bool = True):
        super().__init__()
        self.seed, self.ring, self.centre = seed, ring, centre
        self.signed, self.stamped = signed, stamped
        self.width, self.height = 16.5 * cm, 3.2 * cm

    def wrap(self, available_width, available_height):
        return self.width, self.height

    def draw(self):
        c = self.canv
        line_y = 0.55 * cm
        c.setStrokeColor(colors.black)
        c.setLineWidth(0.6)
        c.line(0, line_y, 6.2 * cm, line_y)
        if self.signed:
            self._signature(c, x0=0.4 * cm, y0=line_y + 0.35 * cm)
        if self.stamped:
            self._stamp(c, cx=8.0 * cm, cy=1.65 * cm, radius=1.35 * cm)

    def _signature(self, c, x0: float, y0: float):
        rng = random.Random(self.seed)
        c.saveState()
        c.translate(x0, y0)
        c.transform(1, 0, 0.32, 1, 0, 0)
        c.setStrokeColor(self.INK)
        c.setLineWidth(1.1)
        c.setLineCap(1)
        c.setLineJoin(1)
        path = c.beginPath()
        path.moveTo(0, 0.15 * cm)
        path.curveTo(0.1 * cm, 1.9 * cm, 0.7 * cm, 1.9 * cm, 0.45 * cm, 0.1 * cm)
        x, y = 0.45 * cm, 0.1 * cm
        for i in range(rng.randint(5, 7)):
            dx = rng.uniform(0.22, 0.5) * cm
            rise = rng.uniform(0.35, 0.95) * cm * (1 - i * 0.07)
            path.curveTo(x + dx * 0.1, y + rise, x + dx * 0.8, y + rise * rng.uniform(0.6, 1.0), x + dx * 0.5, y + 0.05 * cm)
            path.curveTo(x + dx * 0.35, y - 0.12 * cm, x + dx * 0.9, y - 0.1 * cm, x + dx, y + rng.uniform(-0.06, 0.1) * cm)
            x, y = x + dx, y + rng.uniform(-0.05, 0.05) * cm
        path.curveTo(x + 0.5 * cm, y + 0.3 * cm, x * 0.55, 0.55 * cm, -0.15 * cm, 0.35 * cm)
        c.drawPath(path, stroke=1, fill=0)
        c.restoreState()

    def _stamp(self, c, cx: float, cy: float, radius: float):
        c.saveState()
        c.translate(cx, cy)
        c.rotate(-11)
        c.setStrokeColor(self.STAMP)
        c.setFillColor(self.STAMP)
        c.setStrokeAlpha(0.85)
        c.setFillAlpha(0.85)
        c.setLineWidth(1.6)
        c.circle(0, 0, radius, stroke=1, fill=0)
        c.setLineWidth(0.7)
        c.circle(0, 0, radius * 0.66, stroke=1, fill=0)
        self._ring_text(c, self.ring.upper(), radius * 0.83, "Helvetica-Bold", 6 if len(self.ring) < 42 else 5)
        size, lines = 6.4, self.centre.upper().split()
        c.setFont("Helvetica-Bold", size)
        top = (len(lines) - 1) * size * 1.15 / 2
        for i, line in enumerate(lines):
            c.drawCentredString(0, top - i * size * 1.15 - size / 3, line)
        c.restoreState()

    @staticmethod
    def _ring_text(c, text: str, radius: float, font_name: str, size: float):
        c.setFont(font_name, size)
        widths = [stringWidth(ch, font_name, size) for ch in text]
        angle = math.pi / 2 + sum(widths) / radius / 2
        for ch, w in zip(text, widths):
            angle -= w / 2 / radius
            c.saveState()
            c.translate(radius * math.cos(angle), radius * math.sin(angle))
            c.rotate(math.degrees(angle) - 90)
            c.drawCentredString(0, -size / 3, ch)
            c.restoreState()
            angle -= w / 2 / radius


def rule_line() -> Table:
    t = Table([[""]], colWidths=[16.5 * cm], rowHeights=[2])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 1.2, colors.HexColor("#2f5f8a"))]))
    return t


def today_plus(as_of: date, days: int) -> date:
    return as_of + timedelta(days=days)
