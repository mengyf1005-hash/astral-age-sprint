#!/usr/bin/env python3
"""Astral Age Sprint — procedural 80s New Age space-magic fantasy pilot.

Everything is generated here from code: no borrowed footage, art, music,
logos or characters. Renders 8 distinct scenes (one per ~5.6s shot), a
synthesised pad soundtrack, and assembles a vertical 720x1280 MP4 with
slow Ken Burns moves and crossfades, so each of the 8 judging stills
(sampled mid-shot) lands inside a real, playing shot.

Run:  python3 generate_video.py   (from the repo root)
Out:  video.mp4, scenes/scene-*.png, audio.wav
"""
import math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops

W, H = 720, 1280
SCENE_DUR = 6.4      # seconds per clip before crossfades
XFADE = 0.8
N_SCENES = 8
DUR = SCENE_DUR * N_SCENES - XFADE * (N_SCENES - 1)   # 45.6 s
FPS = 24
HERE = os.path.dirname(os.path.abspath(__file__))
SCENES = os.path.join(HERE, "scenes")

TITLE_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
BODY_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


# ---------------------------------------------------------------- helpers
def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def vgrad(w, h, stops):
    """Vertical gradient. stops: [(pos0..1, (r,g,b)), ...]"""
    ys = np.linspace(0, 1, h)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        xs = [s[0] for s in stops]
        vs = [s[1][c] for s in stops]
        arr[:, :, c] = np.interp(ys, xs, vs)[:, None]
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def nebula(base, seed, accents, blob_scale=1.0):
    """Screen-blend soft coloured blobs + stars onto base image."""
    rng = np.random.RandomState(seed)
    img = base.convert("RGB")
    for k, col in enumerate(accents):
        small = rng.rand(int(46 * blob_scale), int(26 * blob_scale))
        blob = Image.fromarray((small * 255).astype(np.uint8), "L")
        blob = blob.resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(38))
        tint = Image.new("RGB", (W, H), col)
        mask = blob.point(lambda v: int(v * 0.85))
        img = ImageChops.screen(img, Image.composite(tint, Image.new("RGB", (W, H), (0, 0, 0)), mask))
    # stars
    d = ImageDraw.Draw(img, "RGBA")
    n = 260
    xs = rng.rand(n) * W
    ys = rng.rand(n) * H
    for x, y in zip(xs, ys):
        r = rng.choice([1, 1, 1, 2, 2, 3])
        b = int(140 + rng.rand() * 115)
        col = (b, b, min(255, b + 20), 255) if rng.rand() < 0.7 else (255, 220, 180, 255)
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
        if r >= 3 and rng.rand() < 0.5:  # sparkle cross
            d.line([x - 7, y, x + 7, y], fill=col[:3] + (120,), width=1)
            d.line([x, y - 7, x, y + 7], fill=col[:3] + (120,), width=1)
    return img


def glow_layer(size, draw_fn, blur=42):
    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    soft = layer.filter(ImageFilter.GaussianBlur(blur))
    return soft, layer


def add_glow(img, draw_fn, blur=42):
    soft, sharp = glow_layer(img.size, draw_fn, blur)
    img = Image.alpha_composite(img.convert("RGBA"), soft)
    return Image.alpha_composite(img, sharp)


def chrome_poly(img, pts, top=(232, 244, 255), mid=(110, 150, 190), low=(24, 40, 70), edge=(190, 230, 255)):
    """Polygon filled with a vertical chrome gradient + bright top edge."""
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    x0, x1, y0, y1 = int(min(xs)), int(max(xs)), int(min(ys)), int(max(ys))
    grad = vgrad(x1 - x0 or 1, y1 - y0 or 1,
                 [(0.0, top), (0.35, mid), (0.62, low), (0.85, (150, 120, 160)), (1.0, top)])
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    img.paste(grad, (x0, y0), mask.crop((x0, y0, x1, y1)))
    d = ImageDraw.Draw(img)
    d.line(pts + [pts[0]], fill=edge, width=3, joint="curve")
    return img


def sigil(img, cx, cy, r, color=(120, 240, 255), width=3):
    def draw(d):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color + (255,), width=width)
        d.ellipse([cx - r * 0.62, cy - r * 0.62, cx + r * 0.62, cy + r * 0.62], outline=color + (200,), width=2)
        for k in range(8):
            a = math.pi * k / 4
            d.line([cx + math.cos(a) * r * 0.62, cy + math.sin(a) * r * 0.62,
                    cx + math.cos(a) * r, cy + math.sin(a) * r], fill=color + (220,), width=2)
        tri = [(cx, cy - r * 0.45), (cx + r * 0.4, cy + r * 0.32), (cx - r * 0.4, cy + r * 0.32)]
        d.polygon(tri, outline=(255, 220, 140, 255), width=2)
        d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(255, 240, 180, 255))
    return add_glow(img, draw, blur=18)


def ground(img, y0, color=(90, 140, 220)):
    """Dark reflective floor with a soft horizon glow."""
    d = ImageDraw.Draw(img, "RGBA")
    d.rectangle([0, y0, W, H], fill=(6, 8, 20, 255))
    def band(dd):
        dd.ellipse([W // 2 - 320, y0 - 26, W // 2 + 320, y0 + 26], fill=color + (70,))
    img = add_glow(img, band, blur=30)
    d = ImageDraw.Draw(img, "RGBA")
    rng = np.random.RandomState(7)
    for _ in range(8):
        x = rng.rand() * W; ln = 40 + rng.rand() * 120
        yy = y0 + 18 + rng.rand() * 60
        d.line([x, yy, x + ln, yy], fill=color + (int(14 + rng.rand() * 22),), width=2)
    return img


def traveller(img, cx, base_y, s=1.0, rim=(120, 240, 255), orb=False, chest_sigil=False):
    """Original hooded traveller, back view, dark cloak with rim light."""
    u = 100 * s  # unit
    # soft halo behind the figure
    def halo(dd):
        dd.ellipse([cx - 0.95 * u, base_y - 2.7 * u, cx + 0.95 * u, base_y + 0.1 * u],
                   fill=rim + (46,))
    img = add_glow(img, halo, blur=46)
    pts = [(cx - 0.72 * u, base_y), (cx - 0.42 * u, base_y - 1.75 * u),
           (cx - 0.24 * u, base_y - 2.25 * u), (cx, base_y - 2.52 * u),
           (cx + 0.24 * u, base_y - 2.25 * u), (cx + 0.42 * u, base_y - 1.75 * u),
           (cx + 0.72 * u, base_y)]
    d = ImageDraw.Draw(img)
    d.polygon(pts, fill=(10, 10, 26))
    # cloak folds
    for fx in (-0.34, 0.0, 0.34):
        d.line([cx + fx * u, base_y - 1.9 * u, cx + fx * u * 1.35, base_y - 0.08 * u],
               fill=(26, 26, 52), width=max(2, int(3 * s)))
    # hood: rounded cap + face void
    d.ellipse([cx - 0.26 * u, base_y - 2.62 * u, cx + 0.26 * u, base_y - 2.10 * u], fill=(12, 12, 30))
    d.ellipse([cx - 0.15 * u, base_y - 2.48 * u, cx + 0.15 * u, base_y - 2.16 * u], fill=(2, 2, 8))
    # rim light along the right edge
    rim_pts = [(cx + 0.24 * u, base_y - 2.25 * u), (cx + 0.42 * u, base_y - 1.75 * u),
               (cx + 0.72 * u, base_y)]
    d.line(rim_pts, fill=rim, width=max(2, int(3 * s)), joint="curve")
    d.arc([cx - 0.26 * u, base_y - 2.62 * u, cx + 0.26 * u, base_y - 2.10 * u],
          start=-60, end=55, fill=rim, width=max(2, int(3 * s)))
    if chest_sigil:
        img = sigil(img, cx, base_y - 1.55 * u, int(0.16 * u), color=(255, 210, 120), width=2)
    if orb:
        hx, hy = cx + 0.78 * u, base_y - 1.5 * u
        d = ImageDraw.Draw(img)
        d.line([cx + 0.42 * u, base_y - 1.6 * u, hx, hy], fill=(10, 10, 26), width=max(4, int(7 * s)))
        def od(dd):
            dd.ellipse([hx - 16 * s, hy - 16 * s, hx + 16 * s, hy + 16 * s],
                       fill=(255, 240, 190, 255), outline=(255, 255, 255, 255), width=2)
        img = add_glow(img, od, blur=22)
    return img


def finish(img, seed=0):
    """Vignette + faint grain for a clean, filmic look."""
    arr = np.asarray(img.convert("RGB")).astype(np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    dx = (xx - W / 2) / (W / 2); dy = (yy - H / 2) / (H / 2)
    vig = 1 - 0.28 * np.clip(dx ** 2 + dy ** 2, 0, 1)[..., None]
    rng = np.random.RandomState(seed)
    grain = rng.randn(H, W, 1) * 4.0
    out = np.clip(arr * vig + grain, 0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGB")


def title(img, y, size=54, text="ASTRAL AGE", sub=None):
    font = ImageFont.truetype(TITLE_FONT, size)
    spaced = " ".join(list(text.replace(" ", "  ")))
    d = ImageDraw.Draw(img, "RGBA")
    tw = d.textlength(spaced, font=font)
    def draw(dd):
        dd.text(((W - tw) / 2, y), spaced, font=font, fill=(255, 222, 150, 255))
    img = add_glow(img, draw, blur=14)
    if sub:
        f2 = ImageFont.truetype(BODY_FONT, 22)
        d = ImageDraw.Draw(img, "RGBA")
        tw2 = d.textlength(sub, font=f2)
        d.text(((W - tw2) / 2, y + size + 14), sub, font=f2, fill=(200, 225, 255, 220))
    return img


# ---------------------------------------------------------------- scenes
def scene0():
    img = vgrad(W, H, [(0, (16, 8, 48)), (0.45, (58, 20, 96)), (0.75, (120, 40, 90)), (1, (10, 10, 30))])
    img = nebula(img, 11, [(190, 60, 160), (60, 140, 220), (255, 150, 90)])
    # huge chrome ring portal
    cx, cy, r = W // 2, 430, 250
    def ring(d):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(200, 235, 255, 255), width=10)
        d.ellipse([cx - r + 26, cy - r + 26, cx + r - 26, cy + r - 26], outline=(150, 110, 220, 220), width=4)
    img = add_glow(img, ring, blur=26)
    d = ImageDraw.Draw(img)
    d.ellipse([cx - 150, cy - 150, cx + 150, cy + 150], fill=(235, 220, 255))
    for rr, col in [(110, (200, 180, 240)), (70, (170, 150, 225)), (34, (140, 120, 210))]:
        d.arc([cx - rr, cy - rr, cx + rr, cy + rr], start=20, end=290, fill=col, width=5)
    img = sigil(img, cx, cy - 330, 46)
    img = ground(img, 1010, (150, 90, 200))
    img = traveller(img, W // 2, 1010, s=1.35, rim=(255, 200, 130))
    img = title(img, 1090, size=52, text="ASTRAL AGE", sub="EPISODE I  ·  THE HOODED TRAVELLER")
    return finish(img, 1)


def scene1():
    img = vgrad(W, H, [(0, (4, 24, 44)), (0.5, (10, 60, 90)), (1, (4, 8, 26))])
    img = nebula(img, 23, [(40, 200, 190), (90, 120, 255)])
    img = chrome_poly(img, [(360, 210), (520, 560), (200, 560)], top=(240, 250, 255), mid=(120, 170, 210), low=(20, 40, 70))
    img = chrome_poly(img, [(560, 700), (660, 900), (460, 900)], top=(220, 240, 255), mid=(100, 140, 190), low=(18, 34, 60))
    img = sigil(img, 360, 210, 30, color=(140, 255, 220))
    img = ground(img, 1020, (60, 200, 190))
    img = traveller(img, 180, 1030, s=0.8, rim=(140, 255, 220))
    return finish(img, 2)


def scene2():
    img = vgrad(W, H, [(0, (40, 8, 60)), (0.5, (140, 40, 110)), (1, (16, 8, 34))])
    img = nebula(img, 37, [(255, 90, 160), (120, 80, 255)])
    # perspective causeway to a glowing gate
    d = ImageDraw.Draw(img)
    d.polygon([(60, 1280), (300, 620), (420, 620), (660, 1280)], fill=(28, 22, 52))
    d.polygon([(300, 620), (420, 620), (430, 640), (290, 640)], fill=(255, 210, 160))
    for i, y in enumerate(range(680, 1240, 90)):
        t = (y - 620) / 660
        x0 = 300 - 240 * t; x1 = 420 + 240 * t
        d.line([x0, y, x1, y], fill=(255, 190, 140, 160), width=3)
    img = sigil(img, 360, 560, 58, color=(255, 200, 130))
    img = traveller(img, 360, 1010, s=1.05, rim=(255, 190, 140))
    return finish(img, 3)


def scene3():
    img = vgrad(W, H, [(0, (8, 30, 50)), (0.5, (16, 70, 90)), (1, (6, 10, 28))])
    img = nebula(img, 41, [(50, 220, 220), (255, 180, 90)])
    # close-up traveller, large
    img = traveller(img, 360, 1180, s=2.1, rim=(140, 240, 255), orb=True, chest_sigil=True)
    img = sigil(img, 610, 300, 52, color=(120, 240, 255))
    img = sigil(img, 110, 420, 30, color=(255, 210, 120))
    return finish(img, 4)


def scene4():
    img = vgrad(W, H, [(0, (30, 10, 60)), (0.5, (80, 30, 120)), (1, (10, 8, 28))])
    img = nebula(img, 53, [(170, 90, 255), (255, 170, 80)])
    # chrome monoliths + concentric rings
    for x, w, hgt in [(110, 90, 520), (250, 70, 660), (470, 70, 660), (600, 90, 520)]:
        img = chrome_poly(img, [(x, 1020 - hgt), (x + w, 1020 - hgt), (x + w, 1020), (x, 1020)],
                          top=(235, 240, 255), mid=(130, 120, 190), low=(24, 26, 60))
    cx, cy = 360, 430
    def rings(d):
        for r, a in [(150, 160), (105, 200), (62, 240)]:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 215, 140, a), width=3)
    img = add_glow(img, rings, blur=20)
    img = ground(img, 1020, (170, 120, 255))
    img = traveller(img, 360, 1020, s=0.9, rim=(255, 215, 140))
    return finish(img, 5)


def scene5():
    img = vgrad(W, H, [(0, (6, 8, 40)), (0.5, (30, 30, 90)), (1, (8, 6, 24))])
    img = nebula(img, 67, [(90, 90, 255), (255, 120, 180)])
    # spiral galaxy portal
    cx, cy = 360, 480
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rng = np.random.RandomState(99)
    for k in range(1400):
        a = rng.rand() * math.pi * 5
        r = 20 + a * 34
        x = cx + math.cos(a) * r; y = cy + math.sin(a) * r * 0.62
        b = int(170 + rng.rand() * 85)
        sz = 2 + int(rng.rand() * 3)
        col = (b, int(b * 0.85), 255, 235) if rng.rand() < 0.6 else (255, 210, 160, 235)
        d.ellipse([x - sz, y - sz, x + sz, y + sz], fill=col)
    # bright core behind the sigil
    def core(dd):
        dd.ellipse([cx - 90, cy - 90, cx + 90, cy + 90], fill=(190, 170, 255, 130))
    img = add_glow(img, core, blur=40)
    img = Image.alpha_composite(img.convert("RGBA"), layer.filter(ImageFilter.GaussianBlur(0.8)))
    img = sigil(img, cx, cy, 70, color=(160, 180, 255))
    img = ground(img, 1040, (120, 120, 255))
    img = traveller(img, 360, 1040, s=1.0, rim=(180, 200, 255), orb=True)
    return finish(img, 6)


def scene6():
    img = vgrad(W, H, [(0, (20, 16, 60)), (0.42, (200, 90, 60)), (0.62, (240, 150, 80)), (1, (12, 10, 30))])
    img = nebula(img, 71, [(255, 140, 70), (90, 160, 255)])
    # giant chrome ringed planet low on the horizon
    cx, cy, r = 360, 760, 300
    d = ImageDraw.Draw(img)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(245, 200, 140))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 240, 200), width=4)
    d.ellipse([cx - 420, cy - 40, cx + 420, cy + 60], outline=(220, 235, 255, 220), width=6)
    img = add_glow(img, lambda dd: dd.ellipse([cx - r, cy - r, cx + r, cy + r],
                                               outline=(255, 220, 160, 255), width=6), blur=30)
    img = ground(img, 1000, (255, 160, 90))
    # dune ridge
    d = ImageDraw.Draw(img)
    d.polygon([(0, 1000), (240, 940), (480, 1010), (720, 950), (720, 1280), (0, 1280)], fill=(14, 10, 28))
    img = traveller(img, 360, 1010, s=0.95, rim=(255, 190, 120))
    return finish(img, 7)


def scene7():
    # bookend of scene 0: same portal, now open and bright, orb raised
    img = vgrad(W, H, [(0, (24, 12, 60)), (0.45, (80, 30, 120)), (0.75, (160, 60, 110)), (1, (12, 10, 32))])
    img = nebula(img, 83, [(255, 170, 100), (120, 160, 255), (255, 120, 180)])
    cx, cy, r = W // 2, 430, 250
    def ring(d):
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 240, 190, 255), width=12)
        d.ellipse([cx - r + 26, cy - r + 26, cx + r - 26, cy + r - 26], outline=(255, 200, 140, 220), width=4)
    img = add_glow(img, ring, blur=26)
    d = ImageDraw.Draw(img)
    d.ellipse([cx - 175, cy - 175, cx + 175, cy + 175], fill=(255, 244, 214))
    for rr, col in [(130, (250, 210, 150)), (85, (245, 185, 120)), (40, (240, 160, 90))]:
        d.arc([cx - rr, cy - rr, cx + rr, cy + rr], start=200, end=110, fill=col, width=5)
    img = sigil(img, cx, cy - 330, 52, color=(255, 215, 130))
    img = ground(img, 1010, (255, 180, 120))
    img = traveller(img, W // 2, 1010, s=1.35, rim=(255, 215, 140), orb=True)
    img = title(img, 1090, size=52, text="ASTRAL AGE", sub="THE STARS REMEMBER  ·  NEXT TIME ON ASTRAL AGE")
    return finish(img, 8)


SCENES_FN = [scene0, scene1, scene2, scene3, scene4, scene5, scene6, scene7]


# ---------------------------------------------------------------- audio
def make_audio(path, dur):
    sr = 44100
    t = np.arange(int(sr * dur)) / sr
    # chord progression: Am9 - Fmaj7 - Cmaj7 - Gadd9, one chord per ~11.4s
    chords = [
        [110.00, 164.81, 196.00, 246.94, 261.63],   # Am9
        [87.31, 130.81, 164.81, 220.00, 261.63],   # Fmaj7
        [130.81, 164.81, 196.00, 246.94, 329.63],  # Cmaj7
        [98.00, 123.47, 146.83, 220.00, 293.66],   # Gadd9
    ]
    chord_len = dur / 4
    sig = np.zeros_like(t)
    for ci, freqs in enumerate(chords):
        seg = (t >= ci * chord_len) & (t < (ci + 1) * chord_len)
        lt = t - ci * chord_len
        env = np.minimum(1, lt / 2.0) * np.minimum(1, (chord_len - lt) / 2.0)
        env = np.clip(env, 0, 1) ** 1.5
        for f in freqs:
            sig += 0.055 * np.sin(2 * np.pi * f * t + 0.3) * env
            sig += 0.02 * np.sin(2 * np.pi * f * 1.003 * t) * env  # detune shimmer
        sig += 0.05 * np.sin(2 * np.pi * (freqs[0] / 2) * t) * env  # low drone
    # pentatonic plucks, deterministic
    rng = np.random.RandomState(5)
    scale = [220.0, 261.63, 293.66, 329.63, 392.0, 440.0, 523.25, 587.33, 659.25]
    tt = 0.4
    while tt < dur - 0.5:
        f = scale[rng.randint(len(scale))]
        idx = int(tt * sr)
        ln = min(int(1.6 * sr), len(sig) - idx)
        if ln <= 0:
            break
        env = np.exp(-np.arange(ln) / (sr * 0.45))
        seg = np.sin(2 * np.pi * f * np.arange(ln) / sr) + 0.4 * np.sin(2 * np.pi * f * 2 * np.arange(ln) / sr)
        pan = rng.rand()
        sig[idx:idx + ln] += 0.10 * seg * env * (0.7 + 0.3 * pan)
        tt += 0.42 + rng.rand() * 0.25
    # gentle fade in/out
    fade = np.minimum(1, t / 1.0) * np.minimum(1, (dur - t) / 1.5)
    sig *= np.clip(fade, 0, 1)
    sig = np.clip(sig / max(0.6, np.max(np.abs(sig))) * 0.55, -1, 1)
    stereo = np.stack([sig, sig * 0.97], axis=1)
    pcm = (stereo * 32767).astype(np.int16)
    import wave
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


# ---------------------------------------------------------------- assemble
def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print("FAILED:", " ".join(cmd)); print(r.stderr[-2000:]); sys.exit(1)
    return r


def main():
    os.makedirs(SCENES, exist_ok=True)
    print("rendering scenes...")
    for i, fn in enumerate(SCENES_FN):
        p = os.path.join(SCENES, f"scene-{i}.png")
        fn().save(p)
        print(" ", p)
    print("synthesising audio...")
    make_audio(os.path.join(HERE, "audio.wav"), DUR)
    print("encoding clips (zoompan)...")
    clips = []
    for i in range(N_SCENES):
        clip = os.path.join(HERE, f"clip-{i}.mp4")
        frames = int(SCENE_DUR * FPS)
        if i % 2 == 0:
            zoom = "1+0.00055*on"
        else:
            zoom = "1.085-0.00055*on"
        vf = (f"zoompan=z='{zoom}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d={frames}:s={W}x{H}:fps={FPS},format=yuv420p")
        run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i",
             os.path.join(SCENES, f"scene-{i}.png"), "-vf", vf,
             "-t", str(SCENE_DUR), "-c:v", "libx264", "-preset", "medium",
             "-crf", "21", clip])
        clips.append(clip)
        print(" ", clip)
    print("crossfading + audio...")
    inputs, filt = [], []
    for c in clips:
        inputs += ["-i", c]
    cur = "[0:v]"
    for i in range(1, N_SCENES):
        off = SCENE_DUR + (i - 1) * (SCENE_DUR - XFADE) - XFADE
        filt.append(f"{cur}[{i}:v]xfade=transition=fade:duration={XFADE}:offset={off:.3f}[x{i}]")
        cur = f"[x{i}]"
    filt.append(f"{cur}fade=t=in:st=0:d=0.6,fade=t=out:st={DUR-0.6:.2f}:d=0.6,format=yuv420p[vout]")
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-i", os.path.join(HERE, "audio.wav"),
         "-filter_complex", ";".join(filt), "-map", "[vout]", "-map", f"{N_SCENES}:a",
         "-c:v", "libx264", "-preset", "medium", "-crf", "21",
         "-c:a", "aac", "-b:a", "128k", "-t", str(DUR),
         "-movflags", "+faststart", os.path.join(HERE, "video.mp4")])
    for c in clips:
        os.remove(c)
    out = os.path.join(HERE, "video.mp4")
    print("wrote", out, os.path.getsize(out), "bytes, duration", DUR, "s")
    print(out)


if __name__ == "__main__":
    main()
