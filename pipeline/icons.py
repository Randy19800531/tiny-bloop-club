"""Original flat-style artwork, drawn in code (no downloaded or copyrighted images).
Each sprite is drawn at 4x then downsampled once, which gives clean anti-aliased edges cheaply."""
import math
from functools import lru_cache

from PIL import Image, ImageDraw

from .vocab import COLORS, ICON_DEFAULTS

DARK = (45, 40, 70)
WHITE = (255, 255, 255)
SKY = (190, 225, 255)
BROWN = (130, 85, 50)
CLEAR = (0, 0, 0, 0)


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def mix(c, o, t):
    return tuple(int(a * (1 - t) + b * t) for a, b in zip(c, o))


class Pen:
    def __init__(self, d, u):
        self.d, self.u = d, u

    def e(self, x0, y0, x1, y1, fill):
        u = self.u
        self.d.ellipse([x0 * u, y0 * u, x1 * u, y1 * u], fill=fill)

    def p(self, pts, fill):
        u = self.u
        self.d.polygon([(x * u, y * u) for x, y in pts], fill=fill)

    def r(self, x0, y0, x1, y1, fill, rad=6):
        u = self.u
        self.d.rounded_rectangle([x0 * u, y0 * u, x1 * u, y1 * u], radius=rad * u, fill=fill)

    def line(self, pts, fill, w=2.5):
        u = self.u
        self.d.line([(x * u, y * u) for x, y in pts], fill=fill, width=max(1, int(w * u)), joint="curve")

    def arc(self, box, a0, a1, fill, w=2.5):
        u = self.u
        x0, y0, x1, y1 = box
        self.d.arc([x0 * u, y0 * u, x1 * u, y1 * u], a0, a1, fill=fill, width=max(1, int(w * u)))


def _circle(p, c):
    p.e(6, 6, 94, 94, c)
    p.e(20, 16, 40, 34, mix(c, WHITE, 0.45))


def _square(p, c):
    p.r(8, 8, 92, 92, c, 16)
    p.r(18, 16, 36, 30, mix(c, WHITE, 0.45), 6)


def _triangle(p, c):
    p.p([(50, 6), (95, 88), (5, 88)], c)
    p.p([(50, 22), (62, 44), (40, 42)], mix(c, WHITE, 0.4))


def _star(p, c):
    pts = []
    for i in range(10):
        r = 47 if i % 2 == 0 else 21
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((50 + r * math.cos(a), 53 + r * math.sin(a)))
    p.p(pts, c)
    p.e(44, 36, 56, 48, mix(c, WHITE, 0.45))


def _heart(p, c):
    p.e(5, 10, 55, 62, c)
    p.e(45, 10, 95, 62, c)
    p.p([(7, 44), (93, 44), (50, 94)], c)
    p.e(16, 20, 30, 32, mix(c, WHITE, 0.5))


def _sun(p, c):
    for k in range(8):
        a = k * math.pi / 4
        ca, sa = math.cos(a), math.sin(a)
        base, tip, w = 34, 48, 7
        px, py = -sa, ca
        p.p([(50 + base * ca + w * px, 50 + base * sa + w * py),
             (50 + tip * ca, 50 + tip * sa),
             (50 + base * ca - w * px, 50 + base * sa - w * py)], shade(c, 0.95))
    p.e(24, 24, 76, 76, c)
    p.e(38, 42, 44, 50, DARK)
    p.e(56, 42, 62, 50, DARK)
    p.arc((40, 46, 60, 66), 20, 160, DARK, 2.6)


def _moon(p, c):
    p.e(10, 8, 92, 92, c)
    p.e(38, -2, 112, 80, CLEAR)
    p.e(24, 40, 31, 47, DARK)
    p.arc((16, 46, 38, 66), 30, 150, DARK, 2.4)


def _cloud(p, c):
    c = mix(c, WHITE, 0.55)
    p.e(8, 38, 50, 82, c)
    p.e(28, 18, 74, 70, c)
    p.e(52, 36, 94, 82, c)
    p.r(20, 52, 82, 82, c, 14)
    p.e(36, 46, 42, 54, DARK)
    p.e(54, 46, 60, 54, DARK)
    p.arc((42, 50, 56, 64), 20, 160, DARK, 2.2)


def _flower(p, c):
    for k in range(6):
        a = k * math.pi / 3
        cx, cy = 50 + 28 * math.cos(a), 50 + 28 * math.sin(a)
        p.e(cx - 19, cy - 19, cx + 19, cy + 19, c)
    p.e(34, 34, 66, 66, (255, 205, 40))
    p.e(42, 44, 47, 50, DARK)
    p.e(54, 44, 59, 50, DARK)
    p.arc((43, 50, 57, 62), 20, 160, DARK, 2)


def _apple(p, c):
    p.r(46, 6, 54, 30, BROWN, 3)
    p.e(52, 6, 80, 24, COLORS["green"])
    p.e(8, 24, 58, 92, c)
    p.e(42, 24, 92, 92, c)
    p.e(20, 38, 30, 54, mix(c, WHITE, 0.5))


def _fish(p, c):
    p.p([(68, 50), (96, 24), (96, 76)], shade(c, 0.9))
    p.p([(36, 30), (50, 12), (60, 32)], shade(c, 0.85))
    p.e(6, 26, 82, 74, c)
    p.e(18, 40, 32, 54, WHITE)
    p.e(22, 44, 30, 52, DARK)
    p.arc((14, 52, 34, 66), 20, 140, DARK, 2)
    p.e(48, 38, 58, 62, shade(c, 0.9))


def _car(p, c):
    p.p([(24, 48), (34, 22), (68, 22), (80, 48)], shade(c, 0.9))
    p.p([(31, 46), (38, 28), (48, 28), (48, 46)], SKY)
    p.p([(53, 46), (53, 28), (65, 28), (73, 46)], SKY)
    p.r(4, 44, 96, 76, c, 10)
    p.e(86, 50, 94, 58, (255, 235, 130))
    for cx in (28, 72):
        p.e(cx - 13, 62, cx + 13, 88, DARK)
        p.e(cx - 6, 69, cx + 6, 81, (200, 200, 215))


def _rocket(p, c):
    red = COLORS["red"]
    p.p([(34, 60), (12, 90), (38, 80)], red)
    p.p([(66, 60), (88, 90), (62, 80)], red)
    p.p([(40, 82), (60, 82), (50, 98)], COLORS["orange"])
    p.e(30, 4, 70, 88, c)
    p.p([(33, 26), (50, 0), (67, 26)], red)
    p.e(40, 34, 60, 54, SKY)
    p.e(44, 38, 50, 44, WHITE)


def _house(p, c):
    p.r(14, 44, 86, 94, c, 4)
    p.p([(50, 6), (97, 48), (3, 48)], COLORS["red"])
    p.r(42, 62, 60, 94, BROWN, 4)
    p.r(20, 54, 36, 70, SKY, 3)
    p.r(66, 54, 80, 70, SKY, 3)


def _tree(p, c):
    p.r(42, 52, 58, 96, BROWN, 4)
    p.e(12, 6, 88, 66, c)
    p.e(4, 30, 52, 70, shade(c, 0.95))
    p.e(48, 30, 96, 70, shade(c, 0.95))
    p.e(28, 16, 46, 30, mix(c, WHITE, 0.35))


def _cat(p, c):
    pink = (255, 170, 190)
    p.p([(12, 40), (16, 4), (44, 24)], c)
    p.p([(88, 40), (84, 4), (56, 24)], c)
    p.p([(19, 32), (21, 14), (35, 25)], pink)
    p.p([(81, 32), (79, 14), (65, 25)], pink)
    p.e(8, 20, 92, 92, c)
    for cx in (34, 66):
        p.e(cx - 8, 46, cx + 8, 64, WHITE)
        p.e(cx - 4, 48, cx + 4, 62, DARK)
    p.p([(45, 66), (55, 66), (50, 72)], pink)
    p.arc((38, 68, 50, 80), 20, 160, DARK, 2)
    p.arc((50, 68, 62, 80), 20, 160, DARK, 2)
    for dy in (-3, 3):
        p.line([(14, 72 + dy), (32, 70)], DARK, 1.6)
        p.line([(86, 72 + dy), (68, 70)], DARK, 1.6)


def _duck(p, c):
    orange = COLORS["orange"]
    p.e(10, 46, 88, 94, c)
    p.e(40, 8, 90, 56, c)
    p.p([(86, 26), (99, 34), (86, 42)], orange)
    p.e(66, 22, 75, 31, DARK)
    p.e(22, 58, 60, 84, shade(c, 0.9))
    p.e(46, 12, 58, 22, mix(c, WHITE, 0.5))


_DRAW = {
    "circle": _circle, "square": _square, "triangle": _triangle, "star": _star, "heart": _heart,
    "sun": _sun, "moon": _moon, "cloud": _cloud, "flower": _flower, "apple": _apple, "fish": _fish,
    "car": _car, "rocket": _rocket, "house": _house, "tree": _tree, "cat": _cat, "duck": _duck,
}


@lru_cache(maxsize=2048)
def icon(name, color, size):
    """RGBA sprite, `size` px square. color is a name from vocab.COLORS or None for the default."""
    size = max(8, int(size))
    big = size * 4
    img = Image.new("RGBA", (big, big), CLEAR)
    pen = Pen(ImageDraw.Draw(img), big / 100.0)
    _DRAW[name](pen, COLORS[color or ICON_DEFAULTS[name]])
    return img.resize((size, size), Image.LANCZOS)


@lru_cache(maxsize=512)
def mascot(rgb, size, blink=False):
    """The channel's original blob character (no human face). `rgb` is a tuple."""
    size = max(8, int(size))
    big = size * 4
    img = Image.new("RGBA", (big, big), CLEAR)
    p = Pen(ImageDraw.Draw(img), big / 100.0)
    p.e(14, 90, 86, 99, (0, 0, 0, 40))                       # soft ground shadow
    p.e(8, 14, 92, 94, rgb)                                  # body
    p.e(22, 22, 40, 38, mix(rgb, WHITE, 0.5))                # highlight
    p.e(2, 54, 18, 74, shade(rgb, 0.92))                     # little arms
    p.e(82, 54, 98, 74, shade(rgb, 0.92))
    for cx in (36, 64):
        if blink:
            p.arc((cx - 8, 44, cx + 8, 60), 200, 340, DARK, 2.6)
        else:
            p.e(cx - 8, 38, cx + 8, 60, WHITE)
            p.e(cx - 4, 44, cx + 5, 58, DARK)
            p.e(cx - 1, 46, cx + 2, 49, WHITE)
    p.e(24, 62, 33, 70, mix(rgb, (255, 120, 150), 0.55))     # cheeks
    p.e(67, 62, 76, 70, mix(rgb, (255, 120, 150), 0.55))
    p.arc((38, 56, 62, 80), 20, 160, DARK, 3)                # smile
    return img.resize((size, size), Image.LANCZOS)


@lru_cache(maxsize=256)
def dot(radius, rgb, alpha=255):
    r = max(2, int(radius))
    big = r * 8
    img = Image.new("RGBA", (big, big), CLEAR)
    ImageDraw.Draw(img).ellipse([0, 0, big - 1, big - 1], fill=rgb + (alpha,))
    return img.resize((r * 2, r * 2), Image.LANCZOS)
