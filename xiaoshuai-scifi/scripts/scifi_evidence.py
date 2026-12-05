"""真实素材页（evidence）：把带出处的截图/照片放成可读的证据卡，并按页面时长加一种主效果。

版式（layout）：
- "card"（默认） 卡片 (72, 372, 1008, 1128)，右下圆窗在，适合和口播同屏。
- "half"        卡片 (36, 372, 1044, 972)，上半屏一张图 + 下半屏 2 行说明，圆窗仍在右下。
- "full"        卡片 (36, 372, 1044, 1580)，几乎占满屏幕，页面须设 mode:"cutaway"（不放圆窗）。

字段（plan 的 scifi.pages 条目）：
- kind: "evidence"
- layout: "card" | "half" | "full"
- kicker / title            页眉（36px 小标 + 76px 标题）
- src                        原图绝对路径（build_scifi 会先解析相对路径）
- crop: [x, y, w, h]         原图上的取景框，缺省整图；取景框比例最好贴合卡片比例，缩放最少最清晰
- tags: ["开源", "10 次提交"] 标题下方的小胶囊，最多 4 个
- note: "两行说明"            half/full 版式的说明文字，用 \n 换行（最多 3 行）
- source                      出处标签（域名 + 截图日期）
- effect: "box" | "detail" | "zoom" | "none"（full/half 一般用 none，图大不用再强调）
- 其余沿用旧字段：focus / effect_at / radius / inset / source。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from scifi_common import COLORS, REG, W, H, fade, font, rgb, text
from scifi_screens import _kicker, _title

CARD_BOX = (72, 372, 1008, 1128)
HALF_BOX = (36, 372, 1044, 1123)
FULL_BOX = (36, 372, 1044, 1580)
BOX = CARD_BOX
CARD = COLORS["card"]
SUB = COLORS["sub"]
TEXT = COLORS["text"]
TEAL = COLORS["teal"]
DARK = "#061018"
SHADOW = 22


def _box(spec: dict) -> tuple[int, int, int, int]:
    layout = (spec.get("layout") or "card").lower()
    if layout == "full":
        return tuple(int(v) for v in spec.get("box", FULL_BOX))  # type: ignore[return-value]
    if layout == "half":
        return tuple(int(v) for v in spec.get("box", HALF_BOX))  # type: ignore[return-value]
    return tuple(int(v) for v in spec.get("box", CARD_BOX))  # type: ignore[return-value]


def source_box(spec: dict | None = None) -> tuple[int, int, int, int]:
    return _box(spec or {})


def _open(spec: dict) -> Image.Image:
    path = spec.get("src")
    if not path:
        raise ValueError("evidence 页缺少 src")
    image = Image.open(path).convert("RGB")
    crop = spec.get("crop")
    if crop:
        x, y, width, height = (int(v) for v in crop)
        if not (0 <= x < x + width <= image.width and 0 <= y < y + height <= image.height):
            raise ValueError(f"evidence 取景框超出原图：{crop} vs {image.size}")
        image = image.crop((x, y, x + width, y + height))
    return image


def geometry(spec: dict) -> dict:
    """返回取景尺寸与显示尺寸，供绘制与校验共用。"""
    box = _box(spec)
    image = _open(spec)
    inset = int(spec.get("inset", 10 if (spec.get("layout") or "card") == "card" else 0))
    box_w = box[2] - box[0] - 2 * inset
    box_h = box[3] - box[1] - 2 * inset
    scale = min(box_w / image.width, box_h / image.height)
    return {
        "crop_w": image.width,
        "crop_h": image.height,
        "display_w": round(image.width * scale),
        "display_h": round(image.height * scale),
        "scale": scale,
        "box": box,
        "inset": inset,
        "image": image,
    }


def _focus_rect(spec: dict, geo: dict, scale: float) -> tuple[int, int, int, int] | None:
    focus = spec.get("focus")
    if not focus:
        return None
    box, inset = geo["box"], geo["inset"]
    x, y, width, height = (int(v) for v in focus)
    left = box[0] + inset + (box[2] - box[0] - 2 * inset - geo["display_w"]) // 2
    top = box[1] + inset + (box[3] - box[1] - 2 * inset - geo["display_h"]) // 2
    return (left + round(x * scale), top + round(y * scale),
            left + round((x + width) * scale), top + round((y + height) * scale))


def _fit(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """等比缩放进显示框（只缩不放），留白用白卡底色，避免把截图拉模糊。"""
    copy = image.copy()
    copy.thumbnail(size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", size, (255, 255, 255))
    canvas.paste(copy, ((size[0] - copy.width) // 2, (size[1] - copy.height) // 2))
    return canvas


def _cover(image: Image.Image, size: tuple[int, int]) -> Image.Image:
    """按短边铺满显示框再居中裁切；取景框已按卡片比例准备时裁切量最小。"""
    ratio = max(size[0] / image.width, size[1] / image.height)
    resized = image.resize((round(image.width * ratio), round(image.height * ratio)),
                           Image.Resampling.LANCZOS)
    left = (resized.width - size[0]) // 2
    top = (resized.height - size[1]) // 2
    return resized.crop((left, top, left + size[0], top + size[1]))


def _tags(pen: ImageDraw.ImageDraw, tags: list[str], y: int) -> None:
    x = 72
    face = font(REG, 27)
    for tag in tags[:4]:
        width = int(face.getlength(tag)) + 34
        pen.rounded_rectangle((x, y - 23, x + width, y + 23), radius=23,
                              fill=rgb("#0B141A", 210), outline=rgb(TEAL, 200), width=2)
        pen.text((x + 17, y), tag, font=face, fill=rgb(TEAL, 255), anchor="lm")
        x += width + 12


def draw_evidence(spec: dict, t: float, assets: Path) -> Image.Image:
    dur = float(spec.get("dur") or 2.6)
    start = float(spec.get("start") or 0.0)
    rel = min(1.0, max(0.0, (t - start) / dur)) if dur else 0.0
    layout = (spec.get("layout") or "card").lower()
    effect = spec.get("effect", "box" if layout == "card" else "none")
    at = float(spec.get("effect_at", 0.45))
    radius = int(spec.get("radius", 24 if layout == "card" else 18))

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pen = ImageDraw.Draw(layer)
    _kicker(pen, spec.get("kicker") or "真实截图")
    _title(pen, spec.get("title") or "", size=int(spec.get("title_size", 76)),
           y=int(spec.get("title_y", 258)))
    tags = spec.get("tags") or []
    if tags:
        _tags(pen, tags, int(spec.get("tags_y", 336)))

    box = _box(spec)
    geo = geometry(spec)
    scale = geo["scale"]
    card_w = box[2] - box[0]
    card_h = box[3] - box[1]

    # 取图：full/half 按卡片比例铺满（取景框比例贴合时几乎不裁），card 版等比放入
    crop_spec = dict(spec)
    if effect == "zoom":
        progress = fade(t, 0.0, min(0.8, dur)) if dur else 0.0
        zoom = 1.0 + 0.04 * progress
        if spec.get("focus"):
            fx, fy, fw, fh = (int(v) for v in spec["focus"])
            nw, nh = round(fw / zoom), round(fh / zoom)
            cx, cy = fx + fw / 2, fy + fh / 2
            base = spec.get("crop") or [0, 0, geo["crop_w"], geo["crop_h"]]
            crop_spec["crop"] = [int(base[0] + cx - nw / 2), int(base[1] + cy - nh / 2), nw, nh]
    image = _open(crop_spec)
    if layout == "card":
        shown = _cover(image, (geo["display_w"], geo["display_h"])) if effect == "zoom" \
            else _fit(image, (geo["display_w"], geo["display_h"]))
    else:
        shown = _cover(image, (card_w, card_h))

    # 卡片：白底 + 圆角 + 细描边（full/half 不投大阴影，避免和圆窗抢视觉）
    if layout == "card":
        card_img = Image.new("RGBA", (card_w + 2 * SHADOW, card_h + 2 * SHADOW), (0, 0, 0, 0))
        ImageDraw.Draw(card_img).rounded_rectangle(
            (SHADOW, SHADOW + 8, SHADOW + card_w, SHADOW + card_h + 8),
            radius=radius, fill=(0, 0, 0, 110))
        card_img = card_img.filter(ImageFilter.GaussianBlur(10))
        layer.alpha_composite(card_img)
        pos = (box[0], box[1])
    else:
        pos = (box[0], box[1])

    face = Image.new("RGBA", (card_w, card_h), rgb(CARD))
    mask = Image.new("L", (card_w, card_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, card_w - 1, card_h - 1), radius=radius, fill=255)
    if shown.size != (card_w, card_h):
        canvas = Image.new("RGB", (card_w, card_h), (255, 255, 255))
        canvas.paste(shown, ((card_w - shown.width) // 2, (card_h - shown.height) // 2))
        shown = canvas
    face.paste(shown, (0, 0))
    face.putalpha(mask)
    frame = ImageDraw.Draw(face)
    frame.rounded_rectangle((0, 0, card_w - 1, card_h - 1), radius=radius,
                            outline=rgb("#FFFFFF", 80), width=3)
    layer.alpha_composite(face, pos)

    # card 版保留定位框 / 全图切细节
    if layout == "card" and effect in {"box", "detail"} and spec.get("focus"):
        focused = effect == "box" or rel >= at
        if focused:
            rect = _focus_rect(spec, geo, scale)
            if rect:
                pen.rectangle((rect[0] - 8, rect[1] - 8, rect[2] + 8, rect[3] + 8),
                              outline=rgb(TEAL, 255), width=5)
                pen.rectangle((rect[0] - 8, rect[1] - 8, rect[2] + 8, rect[3] + 8),
                              outline=rgb(DARK, 120), width=1)
                label = spec.get("focus_label") or ""
                if label:
                    label_face = font(REG, 30)
                    width = int(label_face.getlength(label)) + 28
                    pen.rectangle((rect[0] - 8, rect[1] - 56, rect[0] - 8 + width, rect[1] - 12),
                                  fill=rgb(TEAL, 235))
                    text(pen, (rect[0] + 6, rect[1] - 34), label, label_face, rgb("#06202A"))

    # half/full：图下方说明文字
    note = spec.get("note") or ""
    note_lines = note.split("\n")[:3] if note else []
    note_y = int(spec.get("note_y", box[3] + 64))
    step = int(spec.get("note_step", 56))
    if layout in {"half", "full"} and note_lines:
        note_face = font(REG, int(spec.get("note_size", 38)))
        max_w = 660 if layout == "half" else 940
        for index, line in enumerate(note_lines):
            while line and note_face.getlength(line) > max_w and len(line) > 8:
                line = line[:-2]
            text(pen, (box[0], note_y + index * step), line, note_face, rgb(TEXT, 235))

    # 出处
    if spec.get("source"):
        source = spec["source"]
        face_font = font(REG, 28)
        raw_source = source
        while face_font.getlength(source) > 900 and len(source) > 12:
            source = source[:-2]
        if source != raw_source:
            source = source + "…"
        if note_lines:
            source_y = note_y + len(note_lines) * step + 30
        else:
            source_y = box[3] + int(spec.get("source_gap", 40))
        text(pen, (box[0], source_y), source, face_font, rgb(SUB, 220))
    return layer
