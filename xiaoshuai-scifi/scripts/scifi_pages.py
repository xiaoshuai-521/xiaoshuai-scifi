"""资料页渲染：目标刻度页 / 公开研究页 / 学习日志页。

每张页都是 1080x1920 整帧，圆窗由 shots.round_window 在预合成时烘进右下角，
所以页里不要再画人像。页面内容全部来自 plan 的 scifi.pages 条目，换期只改 JSON。

三种 kind 的最小字段：
- target：kicker / small / big / axis / foot
- research：kicker / title / shot / source / scope
- log：kicker / title / shot / card_caption / rows / scale
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from scifi_common import COLORS, BOLD, REG, MONO, W, H, fade, font, rgb, text

import scifi_bg

BG = COLORS["bg"]
TEXT = COLORS["text"]
SUB = COLORS["sub"]
TEAL = COLORS["teal"]
WEAK = COLORS["weak"]


def hairline(draw, x, y, width, color, alpha=255):
    if width > 0:
        draw.rectangle((x, y, x + width, y + 3), fill=rgb(color, alpha))


def kicker(draw, label, alpha=255):
    """青绿短线 + 32px 说明文字，所有页共用。"""
    hairline(draw, 64, 181, 48, TEAL, alpha)
    if alpha:
        text(draw, (128, 190), label, font(REG, 36), rgb(SUB, alpha))


def rounded_card(base, box, radius=24):
    shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (box[0], box[1] + 6, box[2], box[3] + 6), radius=radius, fill=(0, 0, 0, 90))
    return Image.alpha_composite(base, shadow.filter(ImageFilter.GaussianBlur(10)))


def card_image(path: Path, size, crop=None):
    source = Image.open(path).convert("RGB")
    if crop is not None:
        source = source.crop(tuple(crop))
    ratio = size[0] / size[1]
    crop_h = min(round(source.width / ratio), source.height)
    if crop_h < source.height and crop is None:
        source = source.crop((0, 0, source.width, crop_h))
    source = source.resize(size, Image.Resampling.LANCZOS)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, size[0] - 1, size[1] - 1), radius=14, fill=255)
    return source, mask


def image_path(spec: dict) -> str | None:
    """截图路径：image / shot / source 三种写法都认。"""
    for key in ("image", "shot", "source"):
        if spec.get(key):
            return spec[key]
    return None


def paste_card(base, spec, assets: Path):
    """白卡 + 圆角截图 + 可选说明行；返回叠加后的底图。"""
    box = spec["box"]
    inset = spec.get("inset", 20)
    base = rounded_card(base, box)
    size = (box[2] - box[0] - 2 * inset, box[3] - box[1] - 2 * inset)
    image, mask = card_image(assets / image_path(spec), size, spec.get("crop"))
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    layer.paste(image, (box[0] + inset, box[1] + inset), mask)
    return Image.alpha_composite(base, layer)


def draw_target(spec: dict, t: float) -> Image.Image:
    rel = t - spec["start"]
    base = scifi_bg.canvas(spec)
    draw = ImageDraw.Draw(base)

    kicker(draw, spec.get("kicker", "个人挑战目标"), int(255 * fade(rel, 0.05)))

    p = fade(rel, 0.08, 0.28)
    if p:
        text(draw, (64, 330 + 12 * (1 - p)), spec.get("small", "一年"),
             font(BOLD, 82), rgb(TEXT, int(255 * p)))

    p = fade(rel, 0.95, 0.24)
    if p:
        text(draw, (64, 470 + 12 * (1 - p)), spec.get("big", "10 万元"),
             font(BOLD, 140), rgb(TEAL, int(255 * p)))

    axis = spec.get("axis")
    if isinstance(axis, dict):
        axis = [axis.get("left", "今天"), axis.get("right", "一年后")]
    axis = list(axis) if axis else ["今天", "一年后"]

    p = fade(rel, 0.22, 0.4)
    if p:
        x0, x1, y = 64, 704, 900
        end = int(x0 + (x1 - x0) * p)
        draw.rectangle((x0, y, end, y + 3), fill=rgb(WEAK))
        draw.rectangle((x0, y - 20, x0 + 3, y + 20), fill=rgb(WEAK))
        draw.ellipse((x0 - 7, y - 4, x0 + 7, y + 10), fill=rgb(TEAL))
        if p > .92:
            a = int(255 * (p - .92) / .08)
            draw.rectangle((x1 - 3, y - 20, x1, y + 20), fill=rgb(SUB, a))
            left, right = axis
            text(draw, (x1, y + 62), right, font(REG, 36), rgb(SUB, a), anchor="mm")
    p = fade(rel, 0.40, 0.25)
    if p:
        a = int(255 * p)
        left, _ = axis
        text(draw, (64, 962), left, font(REG, 36), rgb(SUB, a))
        if spec.get("day"):
            text(draw, (64, 828), spec["day"], font(MONO, 32), rgb(TEAL, a))

    foot = spec.get("foot") or []
    if isinstance(foot, str):
        foot = [foot]
    if foot:
        p = fade(rel, 1.85, 0.3)
        if p:
            a = int(255 * p)
            draw.rectangle((64, 1120, 296, 1123), fill=rgb(WEAK, a))
            text(draw, (64, 1176), foot[0], font(REG, 38), rgb(SUB, a))
            if len(foot) > 1:
                text(draw, (64, 1228), foot[1], font(REG, 32), rgb(TEAL, a))
    return base.convert("RGB")


def draw_research(spec: dict, t: float, assets: Path) -> Image.Image:
    rel = t - spec["start"]
    base = scifi_bg.canvas(spec)
    draw = ImageDraw.Draw(base)

    kicker(draw, spec.get("kicker", "公开研究背景"), int(255 * fade(rel, 0.05)))

    p = fade(rel, 0.10, 0.25)
    text(draw, (64, spec.get("title_y", 270) + 12 * (1 - p)), spec.get("title", ""),
         font(BOLD, 82), rgb(TEXT, int(255 * p)))

    p = fade(rel, 0.16, 0.3)
    if p:
        spec = dict(spec)
        spec.setdefault("box", (64, 385, 1016, 945))
        base = paste_card(base, spec, assets)
        draw = ImageDraw.Draw(base)

    p = fade(rel, 0.30, 0.3)
    if p:
        a = int(255 * p)
        caption = spec.get("caption") or ""
        if caption:
            text(draw, (64, 990), caption, font(REG, 38), rgb(SUB, a))
        scope = spec.get("scope") or []
        if scope:
            text(draw, (64, 1085), scope[0], font(BOLD, 44), rgb(TEAL, a))
            for i, line in enumerate(scope[1:]):
                text(draw, (64, 1145 + i * 66), line, font(REG, 46), rgb(TEXT, a))
    return base.convert("RGB")


def draw_log(spec: dict, t: float, assets: Path) -> Image.Image:
    rel = t - spec["start"]
    base = scifi_bg.canvas(spec)
    draw = ImageDraw.Draw(base)

    kicker(draw, spec.get("kicker", "挑战日志"), int(255 * fade(rel, 0.05)))

    p = fade(rel, 0.08, 0.28)
    text(draw, (64, spec.get("title_y", 300) + 12 * (1 - p)), spec.get("title", ""),
         font(BOLD, 82), rgb(TEXT, int(255 * p)))

    p = fade(rel, spec.get("card_at", 1.0), 0.3)
    if p and image_path(spec):
        a = int(255 * p)
        caption = spec.get("card_caption") or spec.get("caption")
        if caption:
            text(draw, (64, 410), caption, font(REG, 34), rgb(SUB, a))
        spec = dict(spec)
        spec.setdefault("box", (64, 450, 1016, 672))
        spec.setdefault("inset", 16)
        base = paste_card(base, spec, assets)
        draw = ImageDraw.Draw(base)

    for index, row in enumerate(spec.get("rows") or []):
        if isinstance(row, dict):
            at, label, value = row["at"], row["label"], row["value"]
        else:
            at, label, value = row
        p = fade(rel, at, 0.25)
        if not p:
            continue
        a = int(255 * p)
        y = int(spec.get("rows_y", 740)) + 108 * index
        draw.rectangle((64, y + 8, 67, y + 40), fill=rgb(TEAL, a))
        text(draw, (88, y + 24), label, font(REG, 46), rgb(SUB, a))
        text(draw, (330, y + 24), value, font(BOLD, 54), rgb(TEXT, a))

    scale = spec.get("scale")
    if scale:
        p = fade(rel, scale.get("at", 6.4), 0.3)
        if p:
            a = int(255 * p)
            y = scale.get("y", 951)
            draw.rectangle((64, y, 67, y + 32), fill=rgb(TEAL, a))
            text(draw, (88, y + 16), scale.get("label") or scale.get("text", "日更刻度"),
                 font(REG, 46), rgb(SUB, a))
            draw.line((330, y + 16, 700, y + 16), fill=rgb(WEAK, a), width=3)
            draw.ellipse((318, y + 4, 336, y + 22), fill=rgb(TEAL, a))
            text(draw, (716, y + 16), scale.get("right", "365 天后"),
                 font(REG, 46), rgb(TEAL, a))
    return base.convert("RGB")


RENDERERS = {"target": draw_target, "research": draw_research, "log": draw_log}


def draw_page(spec: dict, t: float, assets: Path, state=None) -> Image.Image:
    kind = spec.get("kind", "target")
    if kind == "evidence":
        import scifi_evidence
        result = scifi_evidence.draw_evidence(spec, t, assets)
    elif kind == "target":
        return draw_target(spec, t)
    elif kind == "compare":
        import scifi_screens
        result = scifi_screens.draw_compare(spec, t, assets, state)
    elif kind == "screen":
        import scifi_screens
        result = scifi_screens.draw_screen(spec, t, assets)
    elif kind == "listen":
        import scifi_styles
        result = scifi_styles.draw_listen(spec, t, assets, state)
    elif kind in ("calendar", "proof", "route", "lines", "gallery"):
        import scifi_styles
        result = getattr(scifi_styles, f"draw_{kind}")(spec, t, assets)
    elif kind in ("quote", "number", "timeline", "diary"):
        import scifi_journal
        result = scifi_journal.draw_page(spec, t)
    else:
        result = RENDERERS[kind](spec, t, assets)
    if spec.get("bg") and result.mode == "RGBA":
        base = scifi_bg.paint(spec)
        base.alpha_composite(result)
        return base
    return result
