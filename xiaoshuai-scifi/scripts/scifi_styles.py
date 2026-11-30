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


def draw_lines(spec: dict, t: float, assets: Path) -> Image.Image:
    """整帧大字页：不铺白卡，只有一句结论 + 两三条支撑，用来换掉模板页。"""
    layer, draw = scrim()
    rel = t - float(spec["start"])
    if spec.get("kicker"):
        screens._kicker(draw, spec["kicker"])
    title = spec.get("title", "")
    size = int(spec.get("title_size", 84))
    for index, line in enumerate(title.split("\n")):
        draw.text((MARGIN, int(spec.get("title_y", 430)) + index * (size + 20), ),
                  line, font=font(BOLD, size), fill=rgb(TEXT), anchor="la")

    y = int(spec.get("lines_y", 760))
    for index, line in enumerate(spec.get("lines") or []):
        on = rel >= 0.35 + index * 0.45
        draw.rectangle((MARGIN, y + 6, MARGIN + 4, y + 62),
                       fill=rgb(TEAL, 255 if on else 90))
        draw.text((MARGIN + 34, y), line, font=font(REG, 46),
                  fill=rgb(TEXT if on else WEAK), anchor="la")
        y += 106
    if spec.get("caption"):
        draw.text((MARGIN, int(spec.get("caption_y", 1180))), spec["caption"],
                  font=font(REG, 30), fill=rgb(SUB), anchor="la")
    if spec.get("note"):
        draw.text((MARGIN, int(spec.get("note_y", 1240))), spec["note"],
                  font=font(REG, 24), fill=rgb(WEAK), anchor="la")
    return layer


def draw_calendar(spec: dict, t: float, assets: Path) -> Image.Image:
    """第十三格：两行七格日历，说到「十三」时才点亮第 13 格，第 14 格留空位。"""
    layer, draw = scrim()
    rel = t - float(spec["start"])
    if spec.get("kicker"):
        screens._kicker(draw, spec["kicker"])
    screens._title(draw, spec.get("title", ""), size=int(spec.get("title_size", 64)),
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
                               fill=rgb(TEAL, 240) if on else rgb("#182A36", 235),
                               outline=rgb(TEAL if just else WEAK, 255 if on else 120),
                               width=3 if just else 1)
        draw.text((x + cell // 2, y + cell // 2 - 2), f"{index + 1:02d}",
                  font=font(MONO, int(cell * 0.32)),
                  fill=rgb("#08131A") if on else rgb(WEAK), anchor="mm")

    bottom = y0 + rows * (cell + gap) + 6
    draw.text((x0, bottom), spec.get("left", "已更新 13 条"), font=font(BOLD, 34),
              fill=rgb(TEXT), anchor="la")
    draw.text((x0 + grid_w, bottom), spec.get("right", "目标 365 天"), font=font(REG, 34),
              fill=rgb(SUB), anchor="ra")
    if spec.get("caption"):
        draw.text((MARGIN, bottom + 74), spec["caption"], font=font(REG, 30),
                  fill=rgb(SUB), anchor="la")
    if spec.get("note"):
        draw.text((MARGIN, bottom + 122), spec["note"], font=font(REG, 24),
                  fill=rgb(WEAK), anchor="la")
    return layer


def draw_proof(spec: dict, t: float, assets: Path) -> Image.Image:
    """网页定点取证：截图裁到固定框，关键文字落在同一视线位置，两拍硬切。"""
    layer, draw = scrim()
    if spec.get("kicker"):
        screens._kicker(draw, spec["kicker"])
    screens._title(draw, spec.get("title", ""), size=int(spec.get("title_size", 62)),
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
        screens._chip(draw, (int(pos[0]) + 30, int(pos[1]) + 26), label, size=24)
    bottom = int(pos[1]) + card.height + 20
    if spec.get("caption"):
        draw.text((MARGIN, bottom), spec["caption"], font=font(REG, 30), fill=rgb(SUB), anchor="la")
        bottom += 46
    if spec.get("note"):
        draw.text((MARGIN, bottom), spec["note"], font=font(REG, 24), fill=rgb(WEAK), anchor="la")
    return layer


def draw_route(spec: dict, t: float, assets: Path) -> Image.Image:
    """三步接力：横向三站常驻，每说一个动词点亮一站。"""
    layer, draw = scrim()
    rel = t - float(spec["start"])
    if spec.get("kicker"):
        screens._kicker(draw, spec["kicker"])
    screens._title(draw, spec.get("title", ""), size=int(spec.get("title_size", 62)),
                   y=int(spec.get("title_y", 250)))

    stops = spec.get("stops") or []
    line_y = int(spec.get("line_y", 760))
    left, right = int(spec.get("x0", 150)), int(spec.get("x1", W - 150))
    step = (right - left) // max(1, len(stops) - 1)
    draw.line((left, line_y, right, line_y), fill=rgb(WEAK, 150), width=3)
    for index, stop in enumerate(stops):
        x = left + index * step
        on = rel >= float(stop.get("at", index * 1.1))
        draw.ellipse((x - 26, line_y - 26, x + 26, line_y + 26), fill=rgb(TEAL if on else "#182A36"),
                     outline=rgb(TEAL if on else WEAK, 230), width=3)
        draw.text((x, line_y - 1), f"{index + 1}", font=font(BOLD, 30),
                  fill=rgb("#08131A") if on else rgb(WEAK), anchor="mm")
        draw.text((x, line_y - 78), stop.get("label", ""), font=font(BOLD, 36),
                  fill=rgb(TEXT if on else WEAK), anchor="mm")
        detail = stop.get("value", "")
        if detail:
            for row, line in enumerate(detail.split("\n")):
                draw.text((x, line_y + 74 + row * 44), line, font=font(REG, 28),
                          fill=rgb(SUB if on else WEAK), anchor="mm")
    if spec.get("caption"):
        draw.text((MARGIN, int(spec.get("caption_y", 1180))), spec["caption"],
                  font=font(REG, 30), fill=rgb(SUB), anchor="la")
    if spec.get("note"):
        draw.text((MARGIN, int(spec.get("note_y", 1240))), spec["note"],
                  font=font(REG, 24), fill=rgb(WEAK), anchor="la")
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
    rel = t - float(spec["start"])
    switch = float(spec.get("switch", float(spec["dur"]) / 2))
    index = 0 if rel < switch else 1
    frame = readers[index].next().convert("RGB")
    layer = frame.convert("RGBA")
    draw = ImageDraw.Draw(layer)
    label = (spec.get("labels") or ["剪前 · 原片", "剪后 · skill 出稿"])[index]
    screens._chip(draw, (64, 150), label, fill=COLORS["teal"] if index == 0 else "#F2B47A", size=30)
    if spec.get("caption"):
        draw.rectangle((0, 1500, W, 1500), fill=(0, 0, 0, 0))
        draw.text((MARGIN, int(spec.get("caption_y", 1730))), spec["caption"],
                  font=font(BOLD, 54), fill=rgb("#FFFFFF"), anchor="la")
    return layer
