"""低落版「手写日志」页：保留 bright 的骨架（资料页 + 右下圆窗 + 角标 + 重绘字幕），
只把纸面、明度和动效速度往下调，不做整屏压黑、不丢技能元素。

页面是 1080x1920 不透明整帧：深蓝页边 + 低亮度灰白纸卡，圆窗由 shots.round_window
在预合成时叠到右下，页内不要再画人像。四种版式：
- quote   ：一句自述 / 引语（大字 + 迟半拍的注）
- number  ：一个数字（目标、金额）
- timeline：三条路径 / 三个节点
- diary   ：日记式两难（处境 → 顾虑）

两段全屏图形（cutaway）：readout（日志读数：进展 / 流量 / 方向）、flip（三张路径卡翻面）。
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

from scifi_common import BOLD, MONO, REG, W, H, fade, font, rgb, text

# —— 低落版 token（与 bright 同族：深蓝页边 + 青绿刻度，只是纸面压暗）——
NAVY = "#101B26"
PAPER = "#DCE1DF"
PAPER_EDGE = "#C9D0CD"
INK = "#202D34"
INK_SUB = "#485960"
ACCENT = "#37695E"
TICK = "#88BBAF"
BAR = "#17252D"

PAPER_BOX = (56, 170, 1024, 1460)
PAPER_RADIUS = 28
PAD_X = 112
TITLE_Y = 300
BODY_Y = 470

CAPTION_Y = 1478
CAPTION_SIZE = 46
CAPTION_LEAD = 60
CAPTION_MAX_W = 900
TITLE_W = 856


# ---------------------------------------------------------------- helpers
def _paper(base: Image.Image) -> Image.Image:
    """深蓝页边 + 灰白纸卡（带很轻的投影）。"""
    draw = ImageDraw.Draw(base)
    draw.rectangle((0, 0, W, H), fill=rgb(NAVY))
    x0, y0, x1, y1 = PAPER_BOX
    shadow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (x0, y0 + 8, x1, y1 + 8), radius=PAPER_RADIUS, fill=(0, 0, 0, 70))
    base = Image.alpha_composite(base, shadow.filter(ImageFilter.GaussianBlur(12)))
    draw = ImageDraw.Draw(base)
    draw.rounded_rectangle(PAPER_BOX, radius=PAPER_RADIUS, fill=rgb(PAPER))
    draw.rounded_rectangle(PAPER_BOX, radius=PAPER_RADIUS, outline=rgb(PAPER_EDGE), width=2)
    # 淡淡的横线纸 + 一条竖向页边线：让空版面有「日志本」的质感
    x0, _, x1, _ = PAPER_BOX
    for ly in range(360, 1330, 72):
        draw.rectangle((PAD_X - 40, ly, x1 - 40, ly + 1), fill=rgb(PAPER_EDGE, 80))
    draw.rectangle((PAD_X - 40, 300, PAD_X - 39, 1330), fill=rgb(TICK, 70))
    # 纸面左上角一枚小刻度，与 bright 的细线语言一致
    draw.rectangle((PAD_X, 224, PAD_X + 46, 228), fill=rgb(ACCENT, 220))
    return base


def _kicker(draw, label: str, alpha: int = 255):
    if not label:
        return
    text(draw, (PAD_X + 62, 226), label, font(REG, 32), rgb(INK_SUB, alpha))


def _wrap(draw, content: str, face, max_w: int) -> list[str]:
    lines, current = [], ""
    for ch in content:
        trial = current + ch
        if draw.textlength(trial, font=face) > max_w and current:
            lines.append(current)
            current = ch
        else:
            current = trial
    if current:
        lines.append(current)
    return lines


def _fit_title(draw, content: str, face_name: str, size: int, max_w: int = TITLE_W,
               max_lines: int = 2, min_size: int = 50):
    """标题优先一行；一行放不下就均衡折成两行，别让末行只剩一两个字。"""
    while True:
        face = font(face_name, size)
        lines = _wrap(draw, content, face, max_w)
        if len(lines) <= 1:
            return lines, size
        if len(lines) <= max_lines and size <= min_size:
            return _balance(draw, content, face, max_w), size
        if size > min_size:
            size -= 4
            continue
        return _balance(draw, content, face, max_w)[:max_lines], size


def _balance(draw, content: str, face, max_w: int) -> list[str]:
    """两行时按视觉长度均分，避免「最后一个字单独掉下来」。"""
    total = len(content)
    best, best_score = None, None
    for k in range(4, total - 3):
        head, tail = content[:k], content[k:]
        if draw.textlength(head, font=face) > max_w or draw.textlength(tail, font=face) > max_w:
            continue
        score = abs(draw.textlength(head, font=face) - draw.textlength(tail, font=face))
        if best_score is None or score < best_score:
            best, best_score = [head, tail], score
    return best or _wrap(draw, content, face, max_w)


def caption_bar(draw, content: str, alpha: int = 255):
    """重绘字幕条：纸面下方、深色圆角条，最多两行、两行均衡。"""
    if not content:
        return
    face = font(BOLD, CAPTION_SIZE)
    max_w = CAPTION_MAX_W - 44
    lines = _wrap(draw, content, face, max_w)
    if len(lines) == 2 and draw.textlength(lines[1], font=face) < 0.45 * draw.textlength(lines[0], font=face):
        lines = _balance(draw, content, face, max_w)
    lines = lines[:2]
    width = max(draw.textlength(line, font=face) for line in lines) + 44
    width = min(width, CAPTION_MAX_W)
    height = CAPTION_LEAD * len(lines) + 24
    x = (W - width) / 2
    draw.rounded_rectangle((x, CAPTION_Y, x + width, CAPTION_Y + height),
                           radius=18, fill=rgb(BAR, int(218 * alpha / 255)))
    for i, line in enumerate(lines):
        text(draw, (W / 2, CAPTION_Y + 12 + CAPTION_LEAD * i + CAPTION_LEAD / 2 - 4),
             line, face, rgb("#F2F5F3", alpha), anchor="mm")


def _opaque(frame: Image.Image) -> Image.Image:
    """把带 alpha 的帧压到 NAVY 底色上，避免 bake 时透明处漏出原片字幕。"""
    base = Image.new("RGBA", (W, H), rgb(NAVY))
    base.alpha_composite(frame)
    return base


def _meta(draw, spec: dict, alpha: int = 255):
    """纸面底部左边署名、右上角页码，收住版面且避开右下圆窗。"""
    x0, _, x1, y1 = PAPER_BOX
    draw.rectangle((PAD_X, y1 - 92, PAD_X + 92, y1 - 89), fill=rgb(TICK, int(150 * alpha / 255)))
    text(draw, (PAD_X, y1 - 76), "郭小帅 · 挑战日志", font(REG, 28),
         rgb(INK_SUB, int(190 * alpha / 255)), anchor="lt")
    no, total = spec.get("_no"), spec.get("_total")
    if no:
        label = f"{int(no):02d}" + (f" / {int(total):02d}" if total else "")
        text(draw, (x1 - 44, 236), label, font(MONO, 28),
             rgb(INK_SUB, int(200 * alpha / 255)), anchor="rt")


def _num(value) -> str:
    return str(value)


# ---------------------------------------------------------------- 页面
def draw_quote(spec: dict, t: float) -> Image.Image:
    rel = t - spec["start"]
    base = _paper(Image.new("RGBA", (W, H), rgb(NAVY)))
    draw = ImageDraw.Draw(base)
    _kicker(draw, spec.get("kicker", "挑战日志 · 12.05"), int(255 * fade(rel, 0.04)))

    title = spec.get("title", "")
    p = fade(rel, 0.10, 0.34)
    y = float(spec.get("title_y", 640))
    if p and title:
        lines, size = _fit_title(draw, title, BOLD, int(spec.get("title_size", 64)))
        face = font(BOLD, size)
        # 引语页左边一根细刻度 + 一枚很淡的引号，给空版面一点呼吸
        draw.rectangle((PAD_X - 24, y + 6, PAD_X - 20, y + 12 + 88 * (len(lines) - 1) + size),
                       fill=rgb(ACCENT, int(170 * p)))
        text(draw, (PAD_X - 4, y - 140), "「", font(BOLD, 100), rgb(ACCENT, int(90 * p)), anchor="lt")
        for i, line in enumerate(lines):
            text(draw, (PAD_X, y + i * 88 + 10 * (1 - p)), line, face,
                 rgb(INK, int(255 * p)), anchor="lt")

    note = spec.get("note")
    note_y = spec.get("note_y") or (y + 88 * max(1, len(spec.get("title", "")) // 12 + 1) + 74)
    p = fade(rel, float(spec.get("note_at", 0.55)), 0.3)
    if note and p:
        text(draw, (PAD_X, float(note_y) + 8 * (1 - p)), note,
             font(REG, 34), rgb(INK_SUB, int(255 * p)), anchor="lt")

    footer = spec.get("foot")
    p = fade(rel, float(spec.get("foot_at", 1.1)), 0.3)
    if footer and p:
        draw.rectangle((PAD_X, 1128, PAD_X + 120, 1131), fill=rgb(TICK, int(200 * p)))
        text(draw, (PAD_X, 1160), footer, font(REG, 32), rgb(INK_SUB, int(255 * p)), anchor="lt")

    _meta(draw, spec)
    caption_bar(draw, spec.get("caption", ""), int(255 * fade(rel, 0.0)))
    return base.convert("RGB")


def draw_number(spec: dict, t: float) -> Image.Image:
    rel = t - spec["start"]
    base = _paper(Image.new("RGBA", (W, H), rgb(NAVY)))
    draw = ImageDraw.Draw(base)
    _kicker(draw, spec.get("kicker", "挑战日志 · 12.05"), int(255 * fade(rel, 0.04)))

    title = spec.get("title", "")
    p = fade(rel, 0.08, 0.3)
    if title and p:
        text(draw, (PAD_X, 430 + 10 * (1 - p)), title, font(BOLD, 58),
             rgb(INK, int(255 * p)), anchor="lt")

    p = fade(rel, 0.20, 0.3)
    if p:
        text(draw, (PAD_X, 556 + 14 * (1 - p)), spec.get("small", ""), font(REG, 44),
             rgb(INK_SUB, int(255 * p)), anchor="lt")

    p = fade(rel, float(spec.get("big_at", 0.50)), 0.3)
    if p:
        text(draw, (PAD_X, 646 + 16 * (1 - p)), spec.get("big", ""), font(BOLD, 120),
             rgb(ACCENT, int(255 * p)), anchor="lt")

    p = fade(rel, float(spec.get("foot_at", 0.95)), 0.3)
    if p:
        draw.rectangle((PAD_X, 900, PAD_X + 120, 903), fill=rgb(TICK, int(200 * p)))
        text(draw, (PAD_X, 932), spec.get("foot", ""), font(REG, 36),
             rgb(INK_SUB, int(255 * p)), anchor="lt")

    prog = spec.get("progress")
    if prog:
        p = fade(rel, float(spec.get("progress_at", 1.15)), 0.35)
        if p:
            y = int(spec.get("progress_y", 1074))
            track_w = (PAPER_BOX[2] - 40) - PAD_X
            text(draw, (PAD_X, y - 50), str(prog.get("label", "目前进度")), font(REG, 30),
                 rgb(INK_SUB, int(215 * p)), anchor="lt")
            draw.rectangle((PAD_X, y, PAD_X + track_w, y + 4), fill=rgb(PAPER_EDGE, int(235 * p)))
            frac = max(0.0, min(1.0, float(prog.get("fraction", 0))))
            draw.rectangle((PAD_X, y - 3, PAD_X + 10 + int((track_w - 10) * frac), y + 7),
                           fill=rgb(ACCENT, int(255 * p)))
            text(draw, (PAD_X, y + 30), str(prog.get("value", "")), font(BOLD, 38),
                 rgb(ACCENT, int(255 * p)), anchor="lt")
            if prog.get("goal"):
                text(draw, (PAPER_BOX[2] - 40, y + 34), str(prog["goal"]), font(REG, 30),
                     rgb(INK_SUB, int(215 * p)), anchor="rt")

    _meta(draw, spec)
    caption_bar(draw, spec.get("caption", ""))
    return base.convert("RGB")


def draw_timeline(spec: dict, t: float) -> Image.Image:
    rel = t - spec["start"]
    base = _paper(Image.new("RGBA", (W, H), rgb(NAVY)))
    draw = ImageDraw.Draw(base)
    _kicker(draw, spec.get("kicker", "挑战日志 · 12.05"), int(255 * fade(rel, 0.04)))

    title = spec.get("title", "")
    p = fade(rel, 0.08, 0.3)
    if title and p:
        text(draw, (PAD_X, 400 + 10 * (1 - p)), title, font(BOLD, 58),
             rgb(INK, int(255 * p)), anchor="lt")

    nodes = spec.get("nodes") or []
    x_line = PAD_X + 26
    x_text = PAD_X + 72
    y0 = spec.get("nodes_y", 540)
    step = spec.get("node_step", 220)
    for index, node in enumerate(nodes):
        at = float(spec.get("node_at", 0.30 + 0.22 * index))
        p = fade(rel, at, 0.28)
        if not p:
            continue
        y = y0 + step * index
        draw.rectangle((x_line - 2, y - 18, x_line + 2, y + step - 34),
                       fill=rgb(TICK, int(90 * p)))
        draw.ellipse((x_line - 9, y - 9, x_line + 9, y + 9), fill=rgb(ACCENT, int(255 * p)))
        head = node.get("head", "") if isinstance(node, dict) else str(node)
        sub = node.get("sub", "") if isinstance(node, dict) else ""
        text(draw, (x_text, y - 6), head, font(BOLD, 46), rgb(INK, int(255 * p)), anchor="lt")
        if sub:
            text(draw, (x_text, y + 54), sub, font(REG, 34), rgb(INK_SUB, int(255 * p)), anchor="lt")

    p = fade(rel, 0.12, 0.3)
    if spec.get("foot") and p:
        text(draw, (x_text, y0 + step * max(1, len(nodes)) - 20), spec["foot"],
             font(REG, 32), rgb(INK_SUB, int(255 * p)), anchor="lt")

    _meta(draw, spec)
    caption_bar(draw, spec.get("caption", ""))
    return base.convert("RGB")


def draw_diary(spec: dict, t: float) -> Image.Image:
    rel = t - spec["start"]
    base = _paper(Image.new("RGBA", (W, H), rgb(NAVY)))
    draw = ImageDraw.Draw(base)
    _kicker(draw, spec.get("kicker", "挑战日志 · 12.05"), int(255 * fade(rel, 0.04)))

    title = spec.get("title", "")
    p = fade(rel, 0.06, 0.28)
    if title and p:
        text(draw, (PAD_X, 430 + 10 * (1 - p)), title, font(BOLD, 58), rgb(INK, int(255 * p)), anchor="lt")

    if spec.get("date"):
        p = fade(rel, 0.16, 0.26)
        text(draw, (PAD_X, 522), spec["date"], font(MONO, 34),
             rgb(ACCENT, int(255 * p)), anchor="lt")

    groups = spec.get("groups") or []
    for index, group in enumerate(groups):
        at = float(spec.get("group_at", 0.42 + 0.30 * index))
        p = fade(rel, at, 0.30)
        if not p:
            continue
        y = spec.get("groups_y", 640) + index * spec.get("group_step", 230)
        if isinstance(group, dict):
            label = group.get("label", "")
            body = group.get("text", "")
        else:
            label, body = group[0], group[1]
        if label:
            draw.rectangle((PAD_X, y - 14, PAD_X + 62, y - 11), fill=rgb(TICK, int(170 * p)))
            text(draw, (PAD_X, y), label, font(REG, 34), rgb(INK_SUB, int(255 * p)), anchor="lt")
        text(draw, (PAD_X, y + 54 + 6 * (1 - p)), body, font(BOLD, 50),
             rgb(INK, int(255 * p)), anchor="lt")

    if spec.get("foot"):
        p = fade(rel, 1.4, 0.3)
        draw.rectangle((PAD_X, 1180, PAD_X + 120, 1183), fill=rgb(TICK, int(200 * p)))
        text(draw, (PAD_X, 1212), spec["foot"], font(REG, 32), rgb(INK_SUB, int(255 * p)), anchor="lt")

    _meta(draw, spec)
    caption_bar(draw, spec.get("caption", ""))
    return base.convert("RGB")


# ---------------------------------------------------------------- 全屏图形
def _graphic_base() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    base = Image.new("RGBA", (W, H), rgb(NAVY))
    draw = ImageDraw.Draw(base)
    # 页边细刻度：与资料页同一套语言
    draw.rectangle((56, 170, 60, 1460), fill=rgb(TICK, 120))
    draw.rectangle((56, 170, 200, 174), fill=rgb(TICK, 120))
    # 深色整屏页的页脚：左边署名、右边日期，避免下半屏空着
    draw.rectangle((96, 1746, 188, 1749), fill=rgb(TICK, 150))
    text(draw, (96, 1780), "郭小帅 · 挑战日志", font(REG, 28), rgb("#5E6A70"))
    text(draw, (984, 1780), "12.05", font(MONO, 28), rgb("#5E6A70"), anchor="rt")
    return base, draw


def readout_frame(t: float, spec: dict) -> Image.Image:
    """日志读数：进展 / 流量 / 方向，逐项点亮。"""
    start = spec["start"]
    rel = t - start
    base, draw = _graphic_base()
    draw.text((96, 250), spec.get("kicker", "自述 · 读数"), font=font(REG, 34),
              fill=rgb(TICK))
    draw.text((96, 316), spec.get("title", "这段时间的三个数"), font=font(BOLD, 64),
              fill=rgb("#E6EAE8"))

    rows = spec.get("rows") or []
    y0 = 548
    for index, row in enumerate(rows):
        at = 0.15 + 0.30 * index
        p = fade(rel, at, 0.3)
        if not p:
            continue
        y = y0 + index * 202
        draw.text((96, y), str(row.get("label", "")), font=font(REG, 32),
                  fill=rgb(TICK, int(220 * p)))
        draw.text((96, y + 44), str(row.get("value", "")), font=font(BOLD, 64),
                  fill=rgb("#E6EAE8", int(255 * p)))
        if row.get("note"):
            draw.text((96, y + 124), str(row["note"]), font=font(REG, 28),
                      fill=rgb("#8E99A0", int(235 * p)))
        draw.rectangle((96, y + 166, 96 + int(560 * p), y + 169), fill=rgb(ACCENT, int(220 * p)))

    if spec.get("caption"):
        caption_bar(draw, spec["caption"], int(255 * fade(rel, 0.0)))
    return _opaque(base)


def flip_frame(t: float, spec: dict) -> Image.Image:
    """三张路径卡先后翻面：漫剧 / 接单 / 卖课，各带一句为什么不顺。"""
    start = spec["start"]
    rel = t - start
    base, draw = _graphic_base()
    draw.text((96, 250), spec.get("kicker", "已经试过的三条路"), font=font(REG, 34),
              fill=rgb(TICK))
    draw.text((96, 316), spec.get("title", "每条都有人在走"), font=font(BOLD, 64),
              fill=rgb("#E6EAE8"))

    cards = spec.get("cards") or []
    for index, card_spec in enumerate(cards):
        at = 0.10 + 0.26 * index
        p = fade(rel, at, 0.26)
        if not p:
            continue
        y = 520 + index * 246
        flip = max(0.0, min(1.0, (rel - at - 0.5) / 0.30))
        width = int(832 * (1 - 0.18 * abs(flip * 2 - 1)))
        x0 = 96 + (832 - width) // 2
        draw.rounded_rectangle((x0, y, x0 + width, y + 218), radius=22,
                               fill=rgb(PAPER, int(255 * p)), outline=rgb(ACCENT, int(120 * p)))
        draw.text((x0 + 40, y + 40), str(card_spec.get("name", "")), font=font(BOLD, 52),
                  fill=rgb(INK, int(255 * p)))
        draw.text((x0 + 40, y + 126), str(card_spec.get("note", "")), font=font(REG, 34),
                  fill=rgb(INK_SUB, int(255 * p)))
        draw.text((x0 + width - 40, y + 40), f"0{index + 1}", font=font(MONO, 34),
                  fill=rgb(ACCENT, int(200 * p)), anchor="ra")

    if spec.get("caption"):
        caption_bar(draw, spec["caption"], int(255 * fade(rel, 0.0)))
    return _opaque(base)


# ---------------------------------------------------------------- CTA（透明图层）
def cta(spec: dict) -> Image.Image:
    """低落版收尾：底部压暗一层 + 一根细线 + 一句话。"""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    top, bottom = 1360, 1920
    for y in range(top, bottom):
        k = (y - top) / (bottom - top)
        draw.line((0, y, W, y), fill=(6, 9, 11, int(188 * k * k)))
    draw.rectangle((96, 1720, 984, 1723), fill=rgb(TICK, 200))
    text(draw, (96, 1762), spec.get("line", "有建议，留言告诉我"),
         font(BOLD, 52), rgb("#E6EAE8"))
    text(draw, (96, 1836), spec.get("sub", "谢谢你看完 · 12 月 5 日"),
         font(REG, 32), rgb("#8E99A0"))
    return layer


RENDERERS = {
    "quote": draw_quote,
    "number": draw_number,
    "timeline": draw_timeline,
    "diary": draw_diary,
}


def draw_page(spec: dict, t: float) -> Image.Image:
    return RENDERERS[spec.get("kind", "quote")](spec, t)
