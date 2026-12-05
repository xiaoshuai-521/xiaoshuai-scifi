"""资料卡页与前后对比页：把截图、代码、列表、成片对照放进 1080×1920。

两类页面：
- `screen`：标题 + 白卡（截图 / 文字行 / 代码）+ 说明，右下留给圆窗人像；
- `compare`：左右两段视频并排（剪辑前 / 剪辑后），同一时间点逐帧播放。

两者都由 build_scifi 渲染成整帧 MP4，再走 shots 的 pip+circle 合成人像圆窗。
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from scifi_common import COLORS, BOLD, REG, MONO, W, H, FPS, font, rgb, scrim
from scifi_common import ffmpeg_exe

TEXT = COLORS["text"]
SUB = COLORS["sub"]
TEAL = COLORS["teal"]
WEAK = COLORS["weak"]
BG = COLORS["bg"]
PANEL = COLORS["panel"]
CARD = COLORS["card"]

MARGIN = 64


class VideoFrames:
    """顺序读一段视频的 30fps 帧，供 compare 页面逐帧取用。"""

    def __init__(self, path: Path, start: float, size: tuple[int, int], crop=None):
        self.size = size
        exe, _codec = ffmpeg_exe()
        source = ""
        if crop:
            x, y, w, h = crop
            source = f"crop={w}:{h}:{x}:{y},"
        cmd = [
            exe, "-v", "error", "-nostdin", "-ss", f"{max(0.0, start):.3f}", "-i", str(path),
            "-vf", f"{source}scale={size[0]}:{size[1]}:force_original_aspect_ratio=increase,"
                   f"crop={size[0]}:{size[1]},fps={FPS}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.frame_bytes = size[0] * size[1] * 3
        self.last = Image.new("RGB", size, rgb(BG))

    def next(self) -> Image.Image:
        raw = self.proc.stdout.read(self.frame_bytes)
        if len(raw) == self.frame_bytes:
            self.last = Image.frombytes("RGB", self.size, raw)
        return self.last

    def close(self):
        if self.proc.stdout:
            self.proc.stdout.close()
        self.proc.kill()
        self.proc.wait()


def _shadowed(size, radius: int):
    box = Image.new("RGBA", (size[0] + 44, size[1] + 44), (0, 0, 0, 0))
    ImageDraw.Draw(box).rounded_rectangle(
        (22, 28, 22 + size[0], 28 + size[1]), radius=radius, fill=(0, 0, 0, 140))
    return box.filter(ImageFilter.GaussianBlur(12))


def white_card(image: Image.Image, size: tuple[int, int], radius: int = 24) -> Image.Image:
    inner = image.convert("RGB").resize(size, Image.Resampling.LANCZOS)
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius - 8, fill=255)
    face = Image.new("RGBA", size, rgb(CARD))
    face.paste(inner, (0, 0), mask)
    frame = Image.new("RGBA", (size[0] + 16, size[1] + 16), (0, 0, 0, 0))
    ImageDraw.Draw(frame).rounded_rectangle(
        (0, 0, frame.width - 1, frame.height - 1), radius=radius, fill=rgb("#EDEAE0"))
    frame.paste(face, (8, 8), face)
    box = _shadowed(frame.size, radius)
    box.alpha_composite(frame, (22, 22))
    return box


def _kicker(draw, text: str):
    draw.rectangle((MARGIN, 181, MARGIN + 48, 184), fill=rgb(TEAL))
    draw.text((MARGIN + 64, 168), text, font=font(REG, 38), fill=rgb(TEAL), anchor="lm")


def _title(draw, text: str, size: int = 76, y: int = 258):
    lines = text.split("\n")
    for index, line in enumerate(lines):
        draw.text((MARGIN, y + index * (size + 12)), line, font=font(BOLD, size),
                  fill=rgb(TEXT), anchor="lm")


def _code_font(text: str, size: int):
    """等宽字体没有中文字形，含中文的行退回常规体，避免整行变成方块。"""
    return font(MONO, size) if text.isascii() else font(REG, size)


def _chip(draw, xy, text: str, fill=TEAL, fg=None, size: int = 28, dim: bool = False):
    alpha = 90 if dim else 210
    w = int(draw.textlength(text, font=font(BOLD, size))) + 34
    top = xy[1] - size // 2 - 10
    draw.rounded_rectangle((xy[0], top, xy[0] + w, xy[1] + size // 2 + 10),
                           radius=(size // 2 + 10), fill=rgb("#0B141A", 150 if dim else 200),
                           outline=rgb(fill, alpha), width=2)
    draw.text((xy[0] + 17, xy[1]), text, font=font(BOLD, size),
              fill=rgb(fg or fill, 150 if dim else 255), anchor="lm")


def draw_screen(spec: dict, t: float, assets: Path) -> Image.Image:
    layer, draw = scrim()
    start = float(spec["start"])
    p = max(0.0, min(1.0, (t - start - 0.10) / 0.45))  # 卡片轻微上浮
    if spec.get("kicker"):
        _kicker(draw, spec["kicker"])
    _title(draw, spec.get("title", ""), size=int(spec.get("title_size", 76)))

    tags = spec.get("tags") or []
    if tags:
        size = 26
        cursor = W - MARGIN
        for label in reversed(tags[:3]):
            width = int(draw.textlength(label, font=font(BOLD, size))) + 34
            _chip(draw, (cursor - width, 198), label, size=size)
            cursor -= width + 12

    top = int(spec.get("card_y", 350))
    rows = spec.get("rows")
    code = spec.get("code")
    if code:
        # 兼容 plan 里直接写字符串的写法：["npm run build", ...]
        code = [{"t": item} if isinstance(item, str) else item for item in code]
    image_path = spec.get("image")

    if image_path:
        path = (assets / image_path) if not Path(image_path).is_absolute() else Path(image_path)
        source = Image.open(path).convert("RGB")
        crop = spec.get("crop")
        if crop:
            source = source.crop(tuple(int(v) for v in crop))
        height = int(spec.get("card_h", 680))
        width = 952
        card = white_card(source, (width, height))
    elif rows or code:
        width = 952
        if code:
            step = max(int(line.get("gap", 52)) for line in code)
            height = min(int(spec.get("card_h", 700)), 84 + step * len(code) + 46)
        else:
            height = min(int(spec.get("card_h", 660)), 96 + 92 * len(rows) + 54)
        card = Image.new("RGBA", (width + 44, height + 44), (0, 0, 0, 0))
        ImageDraw.Draw(card).rounded_rectangle(
            (22, 26, 22 + width, 26 + height), radius=26, fill=(9, 17, 23, 178))
        pen = ImageDraw.Draw(card)
        pen.rounded_rectangle((22, 26, 22 + width, 26 + height), radius=26, outline=rgb(WEAK, 150), width=2)
        if code:
            y = 78
            for line in code:
                style = line.get("style", "cmd")
                colour = {"cmd": TEAL, "out": SUB, "dim": WEAK, "ok": "#9BE3C6"}.get(style, SUB)
                pen.text((60, y), line["t"], font=_code_font(line["t"], int(line.get("size", 32))),
                         fill=rgb(colour), anchor="lm")
                y += int(line.get("gap", 52))
        else:
            y = 96
            for row in rows:
                pen.text((60, y), row["label"], font=font(REG, 34), fill=rgb(SUB), anchor="lm")
                pen.text((22 + width - 46, y), row["value"], font=font(BOLD, 40),
                         fill=rgb(row.get("accent") or TEXT), anchor="rm")
                pen.line((60, y + 48, 22 + width - 46, y + 48), fill=rgb(WEAK, 90), width=1)
                y += 92
    else:
        layer2, draw2 = scrim()
        return layer2

    x = (W - card.width) // 2
    y = top - 22 + int(16 * (1 - p))
    layer.alpha_composite(card, (x, y))

    bottom = y + card.height + 34
    if spec.get("caption"):
        draw.text((MARGIN, bottom), spec["caption"], font=font(REG, 34),
                  fill=rgb(SUB), anchor="lm")
        bottom += 46
    if spec.get("note"):
        draw.text((MARGIN, bottom), spec["note"], font=font(REG, 28),
                  fill=rgb(WEAK), anchor="lm")
    for index, chip in enumerate(spec.get("chips") or []):
        _chip(draw, (MARGIN + index * 236, 1216), chip, size=30)
    for index, stat in enumerate(spec.get("stats") or []):
        x = MARGIN + index * 226
        draw.text((x, 1272), str(stat["value"]), font=font(BOLD, 72),
                  fill=rgb(TEAL), anchor="lm")
        draw.text((x, 1330), stat["label"], font=font(REG, 28),
                  fill=rgb(SUB), anchor="lm")
        draw.line((x, 1372, x + 190, 1372), fill=rgb(WEAK, 120), width=2)
    return layer


def prepare_compare(spec: dict, assets: Path):
    """按页面区间提前打开前后两段视频的读取器。"""
    lead = 0.2
    start = float(spec["start"])
    panels = (440, 782)
    before = spec["before"]
    after = spec["after"]
    readers = [
        VideoFrames(Path(before["src"]).resolve(), float(before["start"]) - lead, panels,
                    before.get("crop")),
        VideoFrames(Path(after["src"]).resolve(), float(after["start"]) - lead, panels,
                    after.get("crop")),
    ]
    return readers


def draw_compare(spec: dict, t: float, assets: Path, readers) -> Image.Image:
    layer, draw = scrim()
    if spec.get("kicker"):
        _kicker(draw, spec["kicker"])
    _title(draw, spec.get("title", ""), size=int(spec.get("title_size", 72)),
           y=int(spec.get("title_y", 232)))

    labels = spec.get("labels") or ["剪辑前", "剪辑后"]
    panel_w, panel_h = 456, 800
    gap = 40
    total = panel_w * 2 + gap
    left = (W - total) // 2
    top = int(spec.get("panel_y", 360))
    for index, label in enumerate(labels):
        x = left + index * (panel_w + gap)
        frame = readers[index].next()
        card = white_card(frame, (panel_w, panel_h), radius=22)
        layer.alpha_composite(card, (x - 22, top - 22))
        accent = TEAL if index == 0 else "#F2B47A"
        _chip(draw, (x, top - 56), label, fill=accent, size=28)
    note = spec.get("note")
    if note:
        draw.text((MARGIN, top + panel_h + 40), note, font=font(REG, 28),
                  fill=rgb(WEAK), anchor="lm")
    return layer
