"""科幻 HUD：章节角标、结尾行动号召，以及两段烘进原片的图形片段。

- 静态层：badge / cta 出 PNG，走 plan 的 overlays（「叠加」轨）。
- 动态层：scan（扫描读数）与 spin（多重画中画旋转）直接烘进原片，走 shots 的 cutaway，
  这样不依赖 alpha 视频，30fps 不打折。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from scifi_common import COLORS, BOLD, REG, MONO, W, H, bake, font, rgb, scrim

TEXT = COLORS["text"]
SUB = COLORS["sub"]
TEAL = COLORS["teal"]
WEAK = COLORS["weak"]


def badge(episode: dict, label: str) -> Image.Image:
    """左上角章节角标：栏目标签 + 章节词 + 天数/期号，带深色底板。"""
    layer, draw = scrim()
    draw.rounded_rectangle((40, 44, 520, 250), radius=22, fill=(6, 12, 16, 132))
    draw.rectangle((64, 82, 70, 214), fill=rgb(TEAL))
    draw.text((96, 112), episode.get("label", "挑战日志"), font=font(BOLD, 42),
              fill=rgb(TEXT), anchor="lm")
    draw.text((96, 178), label, font=font(BOLD, 54), fill=rgb(TEAL), anchor="lm")
    if episode.get("day"):
        draw.text((500, 112), episode["day"], font=font(MONO, 30), fill=rgb(SUB), anchor="rm")
    if episode.get("ep"):
        draw.text((500, 178), episode["ep"], font=font(MONO, 26), fill=rgb(WEAK), anchor="rm")
    draw.line((64, 226, 496, 226), fill=rgb(WEAK, 160), width=2)
    draw.rectangle((64, 224, 168, 228), fill=rgb(TEAL))
    return layer


def cta(spec: dict) -> Image.Image:
    """结尾条：左点赞右关注，拇指用三段实心圆角块拼（RGBA 不能挖洞）。"""
    layer, draw = scrim()
    draw.rounded_rectangle((48, 1704, 1032, 1896), radius=26, fill=(6, 12, 16, 156))
    fill = rgb(TEAL)
    draw.rounded_rectangle((92, 1774, 112, 1848), radius=6, fill=fill)
    draw.rounded_rectangle((118, 1786, 190, 1848), radius=10, fill=fill)
    draw.rounded_rectangle((132, 1750, 162, 1800), radius=12, fill=fill)

    left = spec.get("left") or ["点赞", "点一下就好"]
    draw.text((214, 1798), left[0], font=font(BOLD, 52), fill=rgb(TEXT), anchor="lm")
    if len(left) > 1:
        draw.text((214, 1838), left[1], font=font(REG, 26), fill=rgb(SUB), anchor="lm")

    draw.line((416, 1740, 416, 1860), fill=rgb(WEAK), width=2)
    draw.ellipse((468, 1770, 512, 1814), outline=rgb(TEAL), width=3)
    draw.line((490, 1780, 490, 1804), fill=rgb(TEAL), width=4)
    draw.line((478, 1792, 502, 1792), fill=rgb(TEAL), width=4)

    right = spec.get("right") or ["关注", "每天更新 · 挑战 365 天"]
    draw.text((540, 1798), right[0], font=font(BOLD, 52), fill=rgb(TEXT), anchor="lm")
    if len(right) > 1:
        draw.text((540, 1838), right[1], font=font(REG, 26), fill=rgb(SUB), anchor="lm")
    return layer


def scan_frame(t: float, spec: dict) -> Image.Image:
    """扫描读取：四角括号 + 下落渐变光带 + 读数。"""
    start, end = spec["start"], spec["start"] + spec["dur"]
    layer, draw = scrim()
    p = min(1.0, max(0.0, (t - start) / max(1e-3, end - start)))
    inset = 40 + int(26 * (1 - min(1, p * 3)))
    draw.rectangle((inset, 300, inset + 90, 306), fill=rgb(TEAL, 220))
    draw.rectangle((inset, 300, inset + 6, 380), fill=rgb(TEAL, 220))
    draw.rectangle((W - inset - 90, 300, W - inset, 306), fill=rgb(TEAL, 220))
    draw.rectangle((W - inset - 6, 300, W - inset, 380), fill=rgb(TEAL, 220))
    draw.rectangle((inset, H - 700, inset + 90, H - 694), fill=rgb(TEAL, 160))
    draw.rectangle((inset, H - 780, inset + 6, H - 700), fill=rgb(TEAL, 160))
    draw.rectangle((W - inset - 90, H - 700, W - inset, H - 694), fill=rgb(TEAL, 160))
    draw.rectangle((W - inset - 6, H - 780, W - inset, H - 700), fill=rgb(TEAL, 160))

    y = 320 + int((H - 1000) * p)
    band = Image.new("RGBA", (1, 121))
    for i in range(121):
        alpha = int(78 * (1 - abs(i - 60) / 60) ** 1.6)
        band.putpixel((0, i), (135, 222, 201, alpha))
    band = band.resize((W, 121), Image.Resampling.BILINEAR)
    layer.alpha_composite(band, (0, y - 60))
    draw.line((0, y, W, y), fill=rgb(TEAL, 230), width=2)
    draw.rounded_rectangle((48, y - 120, 248, y - 72), radius=12, fill=(6, 12, 16, 150))
    draw.text((64, y - 96), f"SCAN {int(p * 100):03d}%", font=font(MONO, 28),
              fill=rgb(TEAL), anchor="lm")
    readout = spec.get("readout") or ["1080×1920 · 30 FPS", "SIGNAL OK"]
    plate = (46, 402, 46 + 16 * max(len(line) for line in readout) + 32, 506)
    draw.rounded_rectangle(plate, radius=14, fill=(6, 12, 16, 150))
    draw.text((64, 430), readout[0], font=font(MONO, 26), fill=rgb(SUB, 210), anchor="lm")
    if len(readout) > 1:
        draw.text((64, 474), readout[1], font=font(MONO, 26), fill=rgb(TEAL, 235), anchor="lm")
    return layer


def page_thumb(path: Path, size) -> Image.Image:
    return Image.open(path).convert("RGB").resize(size, Image.Resampling.LANCZOS)


def card(image: Image.Image, scale: float, size=(220, 391), label: str = "") -> Image.Image:
    """带青绿描边与软影的扇面卡；scale<0 表示翻到背面（水平镜像）。"""
    thumb_w, thumb_h = size[0] - 8, size[1] - 8
    face = Image.new("RGBA", (thumb_w, thumb_h), rgb("#12202C"))
    inner = image.resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
    mask = Image.new("L", (thumb_w, thumb_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, thumb_w - 1, thumb_h - 1), radius=12, fill=255)
    face.paste(inner, (0, 0), mask)
    pen = ImageDraw.Draw(face)
    if label:
        pen.rounded_rectangle((12, thumb_h - 62,
                               12 + pen.textlength(label, font=font(BOLD, 30)) + 32, thumb_h - 14),
                              radius=14, fill=(6, 12, 16, 190))
        pen.text((28, thumb_h - 38), label, font=font(BOLD, 30), fill=rgb(TEAL), anchor="lm")

    card_w = max(2, round((size[0] + 8) * abs(scale)))
    body = Image.new("RGBA", (size[0] + 8, size[1] + 8), (0, 0, 0, 0))
    ImageDraw.Draw(body).rounded_rectangle(
        (0, 0, body.width - 1, body.height - 1), radius=18, outline=rgb(TEAL), width=3)
    body.paste(face, (4, 4))
    body = body.resize((card_w, body.height), Image.Resampling.LANCZOS)
    if scale < 0:
        body = body.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    shadow = Image.new("RGBA", (card_w + 60, body.height + 60), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (30, 34, 30 + card_w, 34 + body.height - 1), radius=18, fill=(0, 0, 0, 150))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    shadow.alpha_composite(body, (30, 30))
    return shadow


def spin_frame(t: float, spec: dict, thumbs: list[Image.Image]) -> Image.Image:
    """多重画中画：三张资料页卡片依次翻转就位，面板压在字幕线以上、不挡嘴。"""
    start, end = spec["start"], spec["start"] + spec["dur"]
    layer, draw = scrim()
    if t < start - 1e-3:
        return layer
    p = min(1.0, max(0.0, (t - start) / max(1e-3, end - start)))
    panel = spec.get("panel", (32, 1120, 1048, 1490))
    draw.rounded_rectangle(panel, radius=24, fill=(5, 10, 15, 168))
    draw.line((64, 1170, 1016, 1170), fill=rgb(WEAK, 170), width=2)
    draw.rectangle((64, 1168, 64 + int(952 * p), 1172), fill=rgb(TEAL))
    draw.text((64, 1144), spec.get("header", "CHALLENGE LOG · 01—03"), font=font(MONO, 26),
              fill=rgb(TEAL), anchor="lm")
    draw.text((1016, 1144), f"{int(p * 100):02d}%", font=font(MONO, 26),
              fill=rgb(SUB), anchor="rm")

    labels = spec.get("labels") or ["目标", "依据", "计划"]
    for i, (thumb, label) in enumerate(zip(thumbs, labels)):
        enter = min(1.0, max(0.0, (t - start - i * 0.18) / 0.62))
        ease = enter * enter * (3 - 2 * enter)
        scale = (0.55 + 0.45 * ease) * (-1 if (1 - ease) * 90 > 45 else 1)
        tile = card(thumb, scale, size=(168, 286), label=label)
        x = 84 + i * 320 + 160 - tile.width // 2
        y = 1186 - int(18 * (1 - ease)) + int(12 * p)
        layer.alpha_composite(tile, (x, y))
    return layer


def bake_burst(name: str, spec: dict, source: Path, assets: Path, painter) -> Path:
    """烘片段：前后各留 0.2s pad，供 cutaway 的 ±3 帧窗口取帧。"""
    out = assets / name
    bake(source, out, spec["start"] - 0.2, spec["dur"] + 0.4, painter)
    return out
