"""Faceless vertical (9:16) video renderer. Everything is drawn in code from original art:
no stock footage, no downloaded images, no people. Frames stream straight into ffmpeg."""
import math
import subprocess
import tempfile
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import icons
from .audio import SR
from .common import ASSETS, log
from .vocab import COLORS, ICON_DEFAULTS

PASTELS = [(255, 236, 200), (214, 238, 255), (224, 247, 214), (255, 221, 233), (235, 224, 255), (255, 244, 190)]
MASCOTS = [(110, 200, 255), (255, 170, 90), (150, 220, 120), (255, 140, 190), (190, 150, 255)]
INK = (60, 48, 100)
BASE_DUR = {"title": 3.6, "outro": 3.8, "show": 4.0, "color": 4.0, "compare": 5.2, "pattern": 6.0, "sing": 7.5}


# ------------------------------------------------------------------ timeline
def count_item_time(i, n, d):
    span = max(0.8, d - 1.9)
    return 0.5 + i * span / n


def plan(script, voices, cfg):
    """Work out scene start/duration (driven by narration length) and the sound-effect events."""
    mx, mn = cfg["video"]["max_seconds"], cfg["video"]["min_seconds"]
    scenes_in = script["scenes"]
    for pad in (1.0, 0.6, 0.35):
        t, scenes = 0.0, []
        for i, sc in enumerate(scenes_in):
            v = voices[i] if voices else None
            if v is not None:
                d = len(v) / SR + 0.3 + pad
            elif sc["type"] == "count":
                d = 1.8 + 0.9 * sc["n"]
            else:
                d = BASE_DUR[sc["type"]]
            d = max(d, 2.8)
            if sc["type"] == "pattern":
                d = max(d, 5.0)
            if sc["type"] == "count":
                d = max(d, 1.4 + 0.55 * sc["n"])
            scenes.append({**sc, "start": t, "dur": d})
            t += d
        if t <= mx:
            break
    else:
        raise ValueError(f"video would run {t:.1f}s (limit {mx}s)")
    if t < mn:
        extra = min(mn - t, 6.0)
        scenes[-1]["dur"] += extra
        t += extra
    events = []
    for s in scenes:
        if s["type"] == "count":
            for i in range(s["n"]):
                events.append((s["start"] + count_item_time(i, s["n"], s["dur"]), "pop", i))
        elif s["type"] == "pattern":
            events.append((s["start"] + 0.65 * s["dur"], "ding", 0))
    return scenes, t, events


# ------------------------------------------------------------------ drawing helpers
@lru_cache(maxsize=64)
def font(size):
    return ImageFont.truetype(str(ASSETS / "ComicRelief-Bold.ttf"), int(size))


def ease_out_back(x):
    x = min(1.0, max(0.0, x))
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def pop(t, t0, dur=0.35):
    return ease_out_back((t - t0) / dur) if t >= t0 else 0.0


def put(img, name, color, cx, cy, size, scale=1.0):
    if scale <= 0.03:
        return
    s = max(16, int(round(size * scale / 8)) * 8)
    sp = icons.icon(name, color, s)
    img.paste(sp, (int(cx - s / 2), int(cy - s / 2)), sp)


def text(img, s, cx, cy, size, fill=(255, 255, 255), stroke=INK, maxw=None, scale=1.0):
    if scale <= 0.03 or not s:
        return
    d = ImageDraw.Draw(img)
    size = int(size * scale)
    f = font(size)
    if maxw:
        while d.textlength(s, font=f) > maxw and size > 24:
            size -= 4
            f = font(size)
    d.text((cx, cy), s, font=f, fill=fill, anchor="mm", stroke_width=max(2, size // 12), stroke_fill=stroke)


def wrap(s, size, maxw):
    d = ImageDraw.Draw(Image.new("RGB", (4, 4)))
    f = font(size)
    lines, cur = [], ""
    for w in s.split():
        trial = (cur + " " + w).strip()
        if d.textlength(trial, font=f) <= maxw or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def text_block(img, s, cx, cy, size, maxw, fill=(255, 255, 255), scale=1.0):
    lines = wrap(s, size, maxw)
    lh = size * 1.18
    y0 = cy - lh * (len(lines) - 1) / 2
    for i, ln in enumerate(lines):
        text(img, ln, cx, y0 + i * lh, size, fill=fill, scale=scale)


class Canvas:
    def __init__(self, cfg, seed):
        self.W, self.H = cfg["video"]["width"], cfg["video"]["height"]
        self.seed = seed
        self.channel = cfg["channel"]["name"]
        rng = np.random.default_rng(seed)
        self.mascot_rgb = MASCOTS[int(rng.integers(len(MASCOTS)))]
        self.dots = [(rng.random(), rng.random(), int(rng.integers(26, 70)), rng.random() * 6.28,
                      0.3 + rng.random() * 0.5) for _ in range(9)]
        self._bg = {}
        self.pal_off = int(rng.integers(len(PASTELS)))

    def bg(self, idx, tint=None):
        key = (idx, tint)
        if key not in self._bg:
            base = np.array(tint if tint else PASTELS[(idx + self.pal_off) % len(PASTELS)], dtype=np.float32)
            top = np.minimum(255, base + 22)
            bot = np.maximum(0, base - 14)
            g = np.linspace(0, 1, self.H, dtype=np.float32)[:, None, None]
            arr = top[None, None, :] * (1 - g) + bot[None, None, :] * g
            arr = np.broadcast_to(arr, (self.H, self.W, 3)).astype(np.uint8)
            self._bg[key] = Image.fromarray(np.ascontiguousarray(arr), "RGB")
        return self._bg[key]

    def base(self, idx, t, tint=None):
        img = self.bg(idx, tint).copy()
        for fx, fy, r, ph, sp in self.dots:
            x = fx * self.W + math.sin(t * sp + ph) * 30
            y = ((fy + t * 0.012 * sp) % 1.0) * self.H
            sp_img = icons.dot(r, (255, 255, 255), 85)
            img.paste(sp_img, (int(x - r), int(y - r)), sp_img)
        return img

    def mascot(self, img, t, big=1.0, cx=None, cy=None):
        size = int(200 * big)
        cx = cx if cx is not None else 130
        cy = cy if cy is not None else 1010
        hop = -abs(math.sin(t * 3.4)) * 30 * big
        blink = (t % 3.3) < 0.14
        sp = icons.mascot(self.mascot_rgb, size, blink)
        img.paste(sp, (int(cx - size / 2), int(cy - size / 2 + hop)), sp)


# ------------------------------------------------------------------ scenes
def _color_of(sc, key="color"):
    return sc.get(key) or None


def scene_title(cv, img, sc, t, d):
    s = pop(t, 0.2, 0.5)
    bob = math.sin(t * 3) * 10
    put(img, sc["icon"], _color_of(sc), 360, 480 + bob, 430, s)
    text_block(img, sc.get("text", ""), 360, 860, 84, 620, scale=pop(t, 0.7, 0.4))
    text(img, cv.channel, 360, 150, 40, fill=(255, 255, 255), maxw=560)
    cv.mascot(img, t, 1.0, 130, 1030)


def scene_show(cv, img, sc, t, d):
    put(img, sc["icon"], _color_of(sc), 360, 500 + math.sin(t * 2.6) * 12, 470, pop(t, 0.25, 0.5))
    text(img, sc.get("text", ""), 360, 880, 120, maxw=620, scale=pop(t, 0.8, 0.4))
    cv.mascot(img, t)


def scene_count(cv, img, sc, t, d):
    n, icon = sc["n"], sc["icon"]
    cols = 3 if n <= 6 else 5
    rows = math.ceil(n / cols)
    size = 190 if n <= 3 else (170 if n <= 6 else 118)
    if n <= 3:
        cols, rows = n, 1
    gx = 720 // (cols + 0.4)
    gy = size + 70
    x0 = 360 - gx * (cols - 1) / 2
    y0 = 520 - gy * (rows - 1) / 2
    shown = 0
    for i in range(n):
        ti = count_item_time(i, n, d)
        sc_i = pop(t, ti, 0.4)
        if t >= ti:
            shown += 1
        r, c = divmod(i, cols)
        cx, cy = x0 + c * gx, y0 + r * gy + math.sin(t * 3 + i) * 5 * (1 if sc_i >= 1 else 0)
        put(img, icon, _color_of(sc), cx, cy, size, sc_i)
        text(img, str(i + 1), cx, cy + size / 2 + 22, 54, scale=sc_i)
    if shown:
        text(img, str(shown), 360, 190, 190, fill=(255, 255, 255), scale=1.0)
    if t > d - 1.3 and sc.get("text"):
        text(img, sc["text"], 400, 850, 92, maxw=560, scale=pop(t, d - 1.3, 0.4))
    cv.mascot(img, t)


def scene_color(cv, img, sc, t, d):
    rgb = COLORS[sc["color"]]
    put(img, sc["icon"], sc["color"], 360, 500 + math.sin(t * 2.6) * 14, 470, pop(t, 0.25, 0.5))
    for k in range(7):
        a = t * 0.9 + k * 0.9
        put(img, "circle", sc["color"], 360 + 300 * math.cos(a), 500 + 330 * math.sin(a), 70,
            pop(t, 0.9 + k * 0.1, 0.3))
    word = sc.get("text") or sc["color"]
    text(img, word.upper(), 360, 900, 130, fill=tuple(min(255, int(v * 1.0)) for v in rgb),
         stroke=(255, 255, 255), maxw=640, scale=pop(t, 0.8, 0.45))
    cv.mascot(img, t)


def scene_compare(cv, img, sc, t, d):
    ic, col = sc["icon"], _color_of(sc)
    put(img, ic, col, 360, 410 + math.sin(t * 2) * 8, 430, pop(t, 0.3, 0.5))
    text(img, sc["a_label"], 360, 660, 90, maxw=600, scale=pop(t, 0.6, 0.4))
    t2 = 0.45 * d
    put(img, ic, col, 360, 790, 150, pop(t, t2, 0.45))
    text(img, sc["b_label"], 360, 900, 90, maxw=600, scale=pop(t, t2 + 0.3, 0.4))
    cv.mascot(img, t)


def scene_pattern(cv, img, sc, t, d):
    items = sc["items"]
    n = len(items)
    size = 600 // n if n > 4 else 128
    gap = (680 - size * n) / max(1, n - 1) if n > 1 else 0
    gap = min(gap, 40)
    total = size * n + gap * (n - 1)
    x = 360 - total / 2 + size / 2
    reveal = 0.65 * d
    for i, it in enumerate(items):
        cx = x + i * (size + gap)
        cy = 520
        last = i == n - 1
        s = pop(t, 0.3 + i * 0.45, 0.35)
        if last and t < reveal:
            if s > 0:
                w = int(size * s)
                dr = ImageDraw.Draw(img)
                dr.rounded_rectangle([cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2], radius=w // 5,
                                     fill=(255, 255, 255), outline=INK, width=6)
                text(img, "?", cx, cy, int(size * 0.8), fill=(255, 190, 40), scale=s)
        else:
            s_last = pop(t, reveal, 0.45) if last else s
            put(img, it["icon"], it["color"], cx, cy + (math.sin(t * 5) * 6 if last else 0), size, s_last)
    text(img, sc.get("text") or "What comes next?", 360, 800, 84, maxw=640, scale=pop(t, 0.4, 0.4))
    cv.mascot(img, t)


def scene_sing(cv, img, sc, t, d):
    put(img, sc["icon"], _color_of(sc), 360, 250 + math.sin(t * 4) * 18, 250, pop(t, 0.2, 0.5))
    lines = sc.get("lines") or ([sc["text"]] if sc.get("text") else [])
    for i, ln in enumerate(lines):
        ti = 0.6 + i * (d - 1.6) / max(1, len(lines))
        text(img, ln, 360, 560 + i * 130, 76, maxw=660, scale=pop(t, ti, 0.4))
    cv.mascot(img, t, 1.25, 150, 1010)


def scene_outro(cv, img, sc, t, d):
    put(img, sc["icon"], _color_of(sc), 360, 420 + math.sin(t * 3) * 12, 360, pop(t, 0.2, 0.5))
    text_block(img, sc.get("text", "Bye bye!"), 360, 740, 96, 620, scale=pop(t, 0.6, 0.4))
    text(img, cv.channel, 360, 150, 40, maxw=560)
    cv.mascot(img, t, 1.3, 360, 1010)


DRAW = {"title": scene_title, "show": scene_show, "count": scene_count, "color": scene_color,
        "compare": scene_compare, "pattern": scene_pattern, "sing": scene_sing, "outro": scene_outro}


def draw_frame(cv, scenes, idx, t_global):
    sc = scenes[idx]
    t = t_global - sc["start"]
    tint = None
    if sc["type"] == "color":
        c = COLORS[sc["color"]]
        tint = tuple(int(v * 0.35 + 255 * 0.65) for v in c)
    img = cv.base(idx, t_global, tint)
    DRAW[sc["type"]](cv, img, sc, t, sc["dur"])
    if t < 0.18:                                    # quick fade-in from white at each scene change
        img = Image.blend(img, Image.new("RGB", img.size, (255, 255, 255)), 1 - t / 0.18)
    return img


def render_video(scenes, total, wav_path, out_path, cfg, seed):
    v = cfg["video"]
    cv = Canvas(cfg, seed)
    fps = v["fps"]
    n_frames = int(round(total * fps))
    vf = f"scale={v['out_width']}:{v['out_height']}:flags=lanczos,format=yuv420p"
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{cv.W}x{cv.H}", "-r", str(fps), "-i", "-", "-i", str(wav_path),
           "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-r", str(fps),
           "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.3f}", "-movflags", "+faststart", str(out_path)]
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=err)
        idx = 0
        try:
            for f in range(n_frames):
                t = f / fps
                while idx < len(scenes) - 1 and t >= scenes[idx + 1]["start"]:
                    idx += 1
                proc.stdin.write(draw_frame(cv, scenes, idx, t).tobytes())
            proc.stdin.close()
        except BrokenPipeError:
            pass
        rc = proc.wait()
        if rc != 0:
            err.seek(0)
            raise RuntimeError("ffmpeg failed: " + err.read().decode("utf-8", "replace")[-600:])
    log.info("rendered %d frames (%.1fs) -> %s", n_frames, total, out_path)


def preview_frames(scenes, cfg, seed, out_dir, per_scene=1):
    """Save one still per scene (used by the self-test so a human or model can eyeball the look)."""
    cv = Canvas(cfg, seed)
    paths = []
    for i, sc in enumerate(scenes):
        tt = sc["start"] + sc["dur"] * 0.82
        p = f"{out_dir}/scene_{i:02d}_{sc['type']}.png"
        draw_frame(cv, scenes, i, tt).save(p)
        paths.append(p)
    return paths
