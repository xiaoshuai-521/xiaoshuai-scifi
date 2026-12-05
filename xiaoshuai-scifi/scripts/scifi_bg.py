"""背景变体：一条片最多两种，同章沿用，强度只靠亮度增量控制。

设计依据（GPT 2026-12-05 决定）：
- A 偏心柔光：光心 (220,440)、椭圆 700×520、#528A99、中心 9%、增量 ≤10；
- B 稀疏点阵：点径 3、间距 56、#779AA8、峰值 9%、只铺右上半区；
- C 局部工程网格：间距 96、线宽 2、#6C929F、透明度 7%；
- D 斜向光带：单条 360、偏垂直 18°、#518B9A、峰值 8%。
截图/代码/密集表格页强度减半（STRENGTH_HALF）。
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

from scifi_common import COLORS, W, H, rgb

VARIANTS = ("A", "B", "C", "D")
STRENGTH_HALF_KINDS = {"screen", "evidence", "compare", "code", "gallery"}


def _blank():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))


def _draw_a(strength: float) -> Image.Image:
    layer = _blank()
    mask = Image.new("L", (W // 4, H // 4), 0)
    pen = ImageDraw.Draw(mask)
    pen.ellipse((10, 30, 10 + 700 // 4, 30 + 520 // 4), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(24)).resize((W, H), Image.Resampling.BILINEAR)
    peak = int(round(255 * 0.09 * strength))
    tint = Image.new("RGBA", (W, H), rgb("#528A99", peak))
    layer.paste(tint, (0, 0), mask)
    return layer


def _draw_b(strength: float) -> Image.Image:
    layer = _blank()
    alpha = int(round(255 * 0.09 * strength))
    color = rgb("#779AA8", alpha)
    pen = ImageDraw.Draw(layer)
    radius = 1
    for y in range(0, 900, 56):
        for x in range(220, W, 56):
            pen.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color)
    fade = Image.new("L", (W, H), 0)
    ImageDraw.Draw(fade).rectangle((0, 0, W, 900), fill=255)
    fade = fade.filter(ImageFilter.GaussianBlur(60))
    keep = fade.point(lambda value: value)
    layer.putalpha(Image.composite(layer.getchannel("A"), Image.new("L", (W, H), 0), keep))
    return layer


def _draw_c(strength: float) -> Image.Image:
    layer = _blank()
    alpha = int(round(255 * 0.07 * strength))
    pen = ImageDraw.Draw(layer)
    for x in range(0, W + 1, 96):
        pen.line((x, 0, x, 1480), fill=rgb("#6C929F", alpha), width=2)
    for y in range(0, 1481, 96):
        pen.line((0, y, W, y), fill=rgb("#6C929F", alpha), width=2)
    return layer


def _draw_d(strength: float) -> Image.Image:
    band = 2400
    canvas = Image.new("RGBA", (band, band), (0, 0, 0, 0))
    pen = ImageDraw.Draw(canvas)
    width = 360
    left = (band - width) // 2
    peak = 255 * 0.08 * strength
    for offset in range(width):
        ratio = 1 - abs(offset - width / 2) / (width / 2)
        edge = min(1.0, (width / 2 - abs(offset - width / 2)) / 140)
        alpha = int(round(peak * ratio * min(1.0, edge)))
        pen.line((left + offset, 0, left + offset, band), fill=rgb("#518B9A", alpha))
    canvas = canvas.rotate(18, resample=Image.Resampling.BICUBIC, expand=False)
    return canvas.crop(((band - W) // 2, (band - H) // 2,
                        (band - W) // 2 + W, (band - H) // 2 + H))


_DRAWERS = {"A": _draw_a, "B": _draw_b, "C": _draw_c, "D": _draw_d}


def paint(spec: dict, default: str = "A") -> Image.Image:
    """按 spec 画整帧背景（RGBA，透明底 + 很淡的光）。"""
    name = str(spec.get("bg") or default).upper()
    if name not in _DRAWERS:
        name = default
    strength = float(spec.get("bg_strength", 1.0))
    kind = spec.get("kind", "")
    if kind in STRENGTH_HALF_KINDS:
        strength *= 0.5
    return _DRAWERS[name](strength)


def canvas(spec: dict, default: str = "A", bg_color: str | None = None) -> Image.Image:
    """给「自己填底色」的页面用：底色 + 变体背景。"""
    base = Image.new("RGBA", (W, H), rgb(bg_color or COLORS["bg"]))
    base.alpha_composite(paint(spec, default))
    return base


def variant_for(spec: dict, chapters: list, variants: list[str], default: str = "A") -> str:
    """同章沿用同一种变体：章节序号对变体列表取模。"""
    if not variants:
        return default
    start = float(spec.get("start", 0))
    index = 0
    for position, chapter in enumerate(chapters or []):
        if float(chapter[0]) <= start + 1e-6:
            index = position
    return str(variants[index % len(variants)]).upper()
