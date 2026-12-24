"""🖌️ Exact changes to pictures, made by Python (Pillow), not by the picture AI (features 121, 122, 129, 130, 144, 148).

- Bigger: 2× with Lanczos resampling and a light sharpen. Honest note: this isn't an AI upscaler, so it can't add new
  detail; it's just a careful resize.
- Text on pictures: image AIs spell badly, so the words are drawn on afterwards, exactly as typed, with an outline
  so they read on any background.
- Thumbnail layout: a wide 1280 × 720 picture with big text, like a YouTube thumbnail.
- Background remover: for pictures with a plain background (like icons and "on a white background" pictures). It
  fills in from the edges with the background's colour. It can't cut out a person from a busy photo.
- Icons: the subject on a transparent square, at 512 and 128 pixels.
"""
import io
import os
import re

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
         "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf"]


def _font(size):
    for f in FONTS:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def _png(im):
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def bigger(png, factor=2):
    im = Image.open(io.BytesIO(png)).convert("RGB")
    im = im.resize((im.width * factor, im.height * factor), Image.LANCZOS)
    return _png(im.filter(ImageFilter.UnsharpMask(radius=2, percent=60, threshold=2)))


def _fit_text(draw, text, max_w, start, lines_max=3):
    """The biggest font size where the text fits in max_w on up to lines_max lines."""
    for size in range(start, 14, -4):
        f = _font(size)
        words, lines, cur = text.split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if draw.textlength(t, font=f) <= max_w:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = w
        lines.append(cur)
        if len(lines) <= lines_max and all(draw.textlength(l, font=f) <= max_w for l in lines):
            return f, lines
    return _font(16), [text]


def add_text(png, text, where="bottom", color="white"):
    """The words drawn on the picture exactly as typed, with a black outline."""
    im = Image.open(io.BytesIO(png)).convert("RGBA")
    d = ImageDraw.Draw(im)
    f, lines = _fit_text(d, text.strip(), im.width * 0.9, max(24, im.width // 9))
    lh = f.size * 1.15
    total = lh * len(lines)
    y = {"top": im.height * 0.05, "middle": (im.height - total) / 2}.get(where, im.height * 0.95 - total)
    for l in lines:
        x = (im.width - d.textlength(l, font=f)) / 2
        d.text((x, y), l, font=f, fill=color, stroke_width=max(2, f.size // 12), stroke_fill="black")
        y += lh
    return _png(im.convert("RGB"))


def thumbnail(png, text, accent="#facc15"):
    """A YouTube-style 1280 × 720 thumbnail: the picture filling the frame, and big text on the left with a colour band."""
    im = Image.open(io.BytesIO(png)).convert("RGB")
    im = ImageOps.fit(im, (1280, 720), Image.LANCZOS)
    band = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    for x in range(0, 760, 4):                                # a dark fade behind the text: strong on the left, gone by 760 px
        bd.rectangle([x, 0, x + 4, 720], fill=(0, 0, 0, int(150 * (1 - x / 760) ** 1.4)))
    im = Image.alpha_composite(im.convert("RGBA"), band)
    d = ImageDraw.Draw(im)
    f, lines = _fit_text(d, text.upper().strip(), 560, 150, lines_max=3)
    lh = f.size * 1.08
    y = (720 - lh * len(lines)) / 2
    for k, l in enumerate(lines):
        d.text((40, y), l, font=f, fill=accent if k == len(lines) - 1 else "white", stroke_width=max(3, f.size // 14), stroke_fill="black")
        y += lh
    return _png(im.convert("RGB"))


def remove_background(png, tolerance=40):
    """Fills in from the edges with the background colour and makes it see-through. Returns (png, share removed)."""
    im = Image.open(io.BytesIO(png)).convert("RGBA")
    w, h = im.size
    px = im.load()
    corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    bg = tuple(sorted(c[i] for c in corners)[1] for i in range(3))            # (the median-ish corner colour)
    near = lambda c: sum(abs(c[i] - bg[i]) for i in range(3)) <= tolerance * 3
    seen = bytearray(w * h)
    stack = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    removed = 0
    while stack:
        x, y = stack.pop()
        i = y * w + x
        if seen[i]:
            continue
        seen[i] = 1
        if not near(px[x, y]):
            continue
        px[x, y] = (0, 0, 0, 0)
        removed += 1
        if x > 0: stack.append((x - 1, y))
        if x < w - 1: stack.append((x + 1, y))
        if y > 0: stack.append((x, y - 1))
        if y < h - 1: stack.append((x, y + 1))
    alpha = im.split()[3].filter(ImageFilter.GaussianBlur(0.8))               # (softer edges)
    im.putalpha(alpha)
    return _png(im), removed / (w * h)


def icon(png):
    """The subject cut out, centred on a transparent square: (512 png, 128 png)."""
    cut, share = remove_background(png)
    im = Image.open(io.BytesIO(cut)).convert("RGBA")
    box = im.getbbox() or (0, 0, im.width, im.height)
    im = im.crop(box)
    side = int(max(im.size) * 1.12)
    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2), im)
    big, small = sq.resize((512, 512), Image.LANCZOS), sq.resize((128, 128), Image.LANCZOS)
    return _png(big), _png(small), share


COLOURS = {"red": (220, 38, 38), "orange": (249, 115, 22), "yellow": (250, 204, 21), "lime green": (132, 204, 22), "green": (22, 163, 74),
           "teal": (13, 148, 136), "cyan": (6, 182, 212), "sky blue": (56, 189, 248), "blue": (37, 99, 235), "navy blue": (30, 58, 138),
           "purple": (124, 58, 237), "pink": (236, 72, 153), "magenta": (192, 38, 211), "brown": (120, 72, 40), "beige": (222, 205, 170),
           "white": (250, 250, 250), "light gray": (200, 200, 200), "gray": (128, 128, 128), "dark gray": (55, 65, 81), "black": (10, 10, 10),
           "gold": (212, 175, 55), "maroon": (128, 0, 32), "olive green": (107, 112, 35)}


def colour_name(hexcode):
    """#2563eb → "blue": image AIs understand colour names, not hex codes."""
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", hexcode.strip())
    if not m:
        return None
    c = tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
    return min(COLOURS, key=lambda n: sum((c[i] - COLOURS[n][i]) ** 2 for i in range(3)))


def palette_words(hexes):
    names = []
    for h in hexes[:5]:
        n = colour_name(h)
        if n and n not in names:
            names.append(n)
    return (", colour palette of " + ", ".join(names)) if names else ""
