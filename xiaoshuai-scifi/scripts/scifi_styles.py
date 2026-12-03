"""新原型库：日历、定点取证、三步接力、同句剪前剪后。

与 `scifi_screens` 的分工：那边是「标题 + 白卡 + 圆窗」的模板页，这边是每期该换的
不同视觉原型。四类页面都按整帧 1080×1920 渲染，由 build_scifi 决定走 cutaway（无圆窗）
还是 pip（保留圆窗）。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

import scifi_screens as screens
from scifi_common import BOLD, MONO, REG, COLORS, H, W, font, rgb, scrim

TEXT = COLORS["text"]
SUB = COLORS["sub"]
TEAL = COLORS["teal"]
WEAK = COLORS["weak"]
BG = COLORS["bg"]
MARGIN = 64


def _image(spec: dict, assets: Path) -> Image.Image:
    raw = spec.get("image") or spec.get("shot") or spec.get("source")
    path = Path(raw) if Path(raw).is_absolute() else assets / raw
    image = Image.open(path).convert("RGB")
    crop = spec.get("crop")
    if crop:
        image = image.crop(tuple(int(v) for v in crop))
    return image


def _flat_card(image: Image.Image, size, radius: int = 18) -> Image.Image:
    """无外扩阴影的紧凑卡：图鉴页一格一格紧挨着排，不能被 22px 软影撑出重叠。"""
    width, height = int(size[0]), int(size[1])
    inner = image.resize((width - 6, height - 6), Image.Resampling.LANCZOS)
    card = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    mask = Image.new("L", (width - 6, height - 6), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 7, height - 7), radius=radius - 4, fill=255)
    card.paste(inner, (3, 3), mask)
    ImageDraw.Draw(card).rounded_rectangle((0, 0, width - 1, height - 1), radius=radius,
                                           outline=rgb("#E7EFE9", 235), width=3)
    return card


def draw_lines(spec: dict, t: float, assets: Path) -> Image.Image:
    """整帧大字页：不铺白卡，只有一句结论 + 两三条支撑，用来换掉模板页。"""
    layer, draw = scrim()
    rel = t - float(spec["start"])
    if spec.get("kicker"):
        screens._kicker(draw, spec["kicker"])
    title = spec.get("title", "")
    size = int(spec.get("title_size", 100))
    for index, line in enumerate(title.split("\n")):
        draw.text((MARGIN, int(spec.get("title_y", 430)) + index * (size + 14), ),
                  line, font=font(BOLD, size), fill=rgb(TEXT), anchor="la")

    y = int(spec.get("lines_y", 760))
    for index, line in enumerate(spec.get("lines") or []):
        on = rel >= 0.35 + index * 0.45
        draw.rectangle((MARGIN, y + 6, MARGIN + 6, y + 76),
                       fill=rgb(TEAL, 255 if on else 90))
        draw.text((MARGIN + 40, y), line, font=font(REG, 56),
                  fill=rgb(TEXT if on else WEAK), anchor="la")
        y += 120
    if spec.get("caption"):
        draw.text((MARGIN, int(spec.get("caption_y", 1180))), spec["caption"],
                  font=font(REG, 36), fill=rgb(SUB), anchor="la")
    if spec.get("note"):
        draw.text((MARGIN, int(spec.get("note_y", 1240))), spec["note"],
                  font=font(REG, 28), fill=rgb(WEAK), anchor="la")
    return layer


def draw_calendar(spec: dict, t: float, assets: Path) -> Image.Image:
    """第十三格：两行七格日历，说到「十三」时才点亮第 13 格，第 14 格留空位。"""
    layer, draw = scrim()
    rel = t - float(spec["start"])
    if spec.get("kicker"):
        screens._kicker(draw, spec["kicker"])
    screens._title(draw, spec.get("title", ""), size=int(spec.get("title_size", 78)),
                   y=int(spec.get("title_y", 250)))

    total = int(spec.get("cells", 14))
    filled = int(spec.get("filled", 12))
    light_at = float(spec.get("light_at", 1.0))
    cols = int(spec.get("cols", 7))
    cell = int(spec.get("cell", 106))
    gap = int(spec.get("gap", 14))
    rows = (total + cols - 1) // cols
    grid_w = cols * cell + (cols - 1) * gap
    x0 = (W - grid_w) // 2
    y0 = int(spec.get("grid_y", 420))
    lit = filled + (1 if rel >= light_at else 0)

    for index in range(total):
        row, col = divmod(index, cols)
        x = x0 + col * (cell + gap)
        y = y0 + row * (cell + gap)
        on = index < lit
        just = on and index == filled
        draw.rounded_rectangle((x, y, x + cell, y + cell), radius=16,
                               fill=rgb(TEAL, 245) if just else rgb("#13242F", 240),
                               outline=rgb(TEAL if on else WEAK, 255 if just else 150),
                               width=3 if just else 2)
        draw.text((x + cell // 2, y + cell // 2 - 2), f"{index + 1:02d}",
                  font=font(MONO, int(cell * 0.34)),
                  fill=rgb("#08131A") if just else (rgb(TEAL) if on else rgb(WEAK)), anchor="mm")

    bottom = y0 + rows * (cell + gap) + 6
    draw.text((x0, bottom), spec.get("left", "已更新 13 条"), font=font(BOLD, 40),
              fill=rgb(TEXT), anchor="la")
    draw.text((x0 + grid_w, bottom), spec.get("right", "目标 365 天"), font=font(REG, 40),
              fill=rgb(SUB), anchor="ra")
    if spec.get("caption"):
        draw.text((MARGIN, bottom + 74), spec["caption"], font=font(REG, 34),
                  fill=rgb(SUB), anchor="la")
    if spec.get("note"):
        draw.text((MARGIN, bottom + 122), spec["note"], font=font(REG, 28),
                  fill=rgb(WEAK), anchor="la")
    return layer


def draw_proof(spec: dict, t: float, assets: Path) -> Image.Image:
    """网页定点取证：截图裁到固定框，关键文字落在同一视线位置，两拍硬切。"""
    layer, draw = scrim()
    if spec.get("kicker"):
        screens._kicker(draw, spec["kicker"])
    screens._title(draw, spec.get("title", ""), size=int(spec.get("title_size", 72)),
                   y=int(spec.get("title_y", 232)))

    image = _image(spec, assets)
    width = int(spec.get("width", 952))
    height = int(spec.get("height", round(image.height * width / image.width)))
    card = screens.white_card(image, (width, height), radius=22)
    pos = spec.get("pos") or [(W - width) // 2 - 22, int(spec.get("card_y", 330)) - 22]
    layer.alpha_composite(card, (int(pos[0]), int(pos[1])))

    ring = spec.get("ring")
    if ring:
        x, y, w, h = (int(v) for v in ring)
        draw.rounded_rectangle((x, y, x + w, y + h), radius=10, outline=rgb(TEAL), width=4)
    label = spec.get("label")
    if label:
        screens._chip(draw, (int(pos[0]) + 30, int(pos[1]) + 26), label, size=28)
    bottom = int(pos[1]) + card.height + 20
    if spec.get("caption"):
        draw.text((MARGIN, bottom), spec["caption"], font=font(REG, 34), fill=rgb(SUB), anchor="la")
        bottom += 46
    if spec.get("note"):
        draw.text((MARGIN, bottom), spec["note"], font=font(REG, 28), fill=rgb(WEAK), anchor="la")
    return layer


def draw_route(spec: dict, t: float, assets: Path) -> Image.Image:
    """三步接力：横向三站常驻，每说一个动词点亮一站，站上可挂真实缩略图。"""
    layer, draw = scrim()
    rel = t - float(spec["start"])
    if spec.get("kicker"):
        screens._kicker(draw, spec["kicker"])
    screens._title(draw, spec.get("title", ""), size=int(spec.get("title_size", 72)),
                   y=int(spec.get("title_y", 250)))

    stops = spec.get("stops") or []
    line_y = int(spec.get("line_y", 800))
    left, right = int(spec.get("x0", 160)), int(spec.get("x1", W - 160))
    step = (right - left) // max(1, len(stops) - 1)
    thumb_w = int(spec.get("thumb_w", 216))
    thumb_h = int(spec.get("thumb_h", 384))
    draw.line((left, line_y, right, line_y), fill=rgb(WEAK, 170), width=4)
    for index, stop in enumerate(stops):
        x = left + index * step
        on = rel >= float(stop.get("at", index * 1.1))
        thumb = stop.get("thumb")
        if thumb:
            path = Path(thumb) if Path(thumb).is_absolute() else assets / thumb
            image = Image.open(path).convert("RGB")
            card = screens.white_card(image, (thumb_w, thumb_h), radius=18)
            card.putalpha(card.getchannel("A").point(lambda v: int(v * (1.0 if on else 0.45))))
            layer.alpha_composite(card, (x - card.width // 2, line_y - 132 - card.height))
        draw.ellipse((x - 36, line_y - 36, x + 36, line_y + 36),
                     fill=rgb(TEAL if on else "#182A36"),
                     outline=rgb(TEAL if on else WEAK, 230), width=4)
        draw.text((x, line_y - 1), f"{index + 1}", font=font(BOLD, 40),
                  fill=rgb("#08131A") if on else rgb(WEAK), anchor="mm")
        draw.text((x, line_y - 76), stop.get("label", ""), font=font(BOLD, 50),
                  fill=rgb(TEXT if on else WEAK), anchor="mm")
        detail = stop.get("value", "")
        if detail:
            for row, line in enumerate(detail.split("\n")):
                draw.text((x, line_y + 96 + row * 56), line, font=font(REG, 38),
                          fill=rgb(SUB if on else WEAK), anchor="mm")
    if spec.get("caption"):
        draw.text((MARGIN, int(spec.get("caption_y", 1180))), spec["caption"],
                  font=font(REG, 34), fill=rgb(SUB), anchor="la")
    if spec.get("note"):
        draw.text((MARGIN, int(spec.get("note_y", 1240))), spec["note"],
                  font=font(REG, 28), fill=rgb(WEAK), anchor="la")
    return layer


def draw_gallery(spec: dict, t: float, assets: Path) -> Image.Image:
    """图鉴页：一排/多排真实缩略图，逐张淡入，用来展示页面原型或成稿样本。"""
    layer, draw = scrim()
    rel = t - float(spec["start"])
    if spec.get("kicker"):
        screens._kicker(draw, spec["kicker"])
    screens._title(draw, spec.get("title", ""), size=int(spec.get("title_size", 72)),
                   y=int(spec.get("title_y", 250)))

    items = spec.get("items") or []
    cols = max(1, int(spec.get("cols", len(items) or 1)))
    gap = int(spec.get("gap", 18))
    width = min(int(spec.get("width", W - 2 * MARGIN)), W - 2 * MARGIN)
    tile_w = (width - (cols - 1) * gap) // cols
    tile_h = int(spec.get("tile_h", round(tile_w * 16 / 9)))
    y0 = int(spec.get("grid_y", 430))
    label_size = int(spec.get("label_size", 32))
    for index, item in enumerate(items):
        row, col = divmod(index, cols)
        x = MARGIN + col * (tile_w + gap)
        y = y0 + row * (tile_h + gap + 52)
        on = rel >= 0.15 + 0.12 * index
        path = Path(item["src"]) if Path(item["src"]).is_absolute() else assets / item["src"]
        image = Image.open(path).convert("RGB")
        crop = item.get("crop")
        if crop:
            image = image.crop(tuple(int(v) for v in crop))
        card = _flat_card(image, (tile_w, tile_h), radius=18)
        card.putalpha(card.getchannel("A").point(lambda v: int(v * (1.0 if on else 0.35))))
        layer.alpha_composite(card, (x, y + int(14 * (1 - on))))
        if item.get("label"):
            draw.text((x + tile_w // 2, y + tile_h + 52), item["label"],
                      font=font(BOLD if on else REG, label_size),
                      fill=rgb(TEXT if on else WEAK), anchor="mm")
    if spec.get("caption"):
        draw.text((MARGIN, int(spec.get("caption_y", 1180))), spec["caption"],
                  font=font(REG, 34), fill=rgb(SUB), anchor="la")
    if spec.get("note"):
        draw.text((MARGIN, int(spec.get("note_y", 1240))), spec["note"],
                  font=font(REG, 28), fill=rgb(WEAK), anchor="la")
    return layer


def prepare_listen(spec: dict, assets: Path):
    """同句剪前 / 剪后：两路整帧视频，按 switch 时刻硬切。"""
    lead = 0.2
    before, after = spec["before"], spec["after"]
    return [
        screens.VideoFrames(Path(before["src"]).resolve(), float(before["start"]) - lead,
                            (W, H), before.get("crop")),
        screens.VideoFrames(Path(after["src"]).resolve(), float(after["start"]) - lead,
                            (W, H), after.get("crop")),
    ]


def draw_listen(spec: dict, t: float, assets: Path, readers) -> Image.Image:
    """同句剪前 / 剪后：两块面板并排、按 switch 硬切，右侧留给圆窗。"""
    rel = t - float(spec["start"])
    switch = float(spec.get("switch", float(spec["dur"]) / 2))
    index = 0 if rel < switch else 1

    layer, draw = scrim()
    if spec.get("kicker"):
        screens._kicker(draw, spec["kicker"])
    screens._title(draw, spec.get("title", ""), size=int(spec.get("title_size", 70)),
                   y=int(spec.get("title_y", 236)))

    panel_w = int(spec.get("panel_w", 466))
    panel_h = int(spec.get("panel_h", 760))
    panel_y = int(spec.get("panel_y", 330))
    gap = int(spec.get("gap", 14))
    xs = [MARGIN, MARGIN + panel_w + gap]
    names = spec.get("labels") or ["剪前 · 原片", "剪后 · skill 出稿"]

    for i, x in enumerate(xs):
        frame = readers[i].next().convert("RGB")
        ratio = max(panel_w / frame.width, panel_h / frame.height)
        size = (round(frame.width * ratio), round(frame.height * ratio))
        frame = frame.resize(size, Image.Resampling.LANCZOS)
        left = (frame.width - panel_w) // 2
        top = (frame.height - panel_h) // 2
        frame = frame.crop((left, top, left + panel_w, top + panel_h))
        mask = Image.new("L", (panel_w, panel_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, panel_w - 1, panel_h - 1), radius=18, fill=255)
        layer.paste(frame, (x, panel_y), mask)
        is_active = i == index
        draw.rounded_rectangle((x, panel_y, x + panel_w, panel_y + panel_h), radius=18,
                               outline=rgb(TEAL if is_active else WEAK, 255 if is_active else 150),
                               width=4 if is_active else 2)
        screens._chip(draw, (x + 16, panel_y - 54), names[i],
                      fill=COLORS["teal"] if i == 0 else "#F2B47A",
                      size=30, dim=not is_active)

    if spec.get("caption"):
        draw.text((MARGIN, int(spec.get("caption_y", 1076))), spec["caption"],
                  font=font(BOLD, 56), fill=rgb(TEXT), anchor="la")
    if spec.get("note"):
        draw.text((MARGIN, int(spec.get("note_y", 1140))), spec["note"],
                  font=font(REG, 30), fill=rgb(SUB), anchor="la")
    return layer
