"""图片插入工具：把一张图（截图/logo/网图）做成 1080x1920 透明 PNG 贴图卡片。

plan.json 里 images 的一项:
  {"id": "site", "src": "D:/.../xx.png", "start": 9.0, "dur": 5.3,
   "layout": "top",            # top=头发上方 y100起 | bottom=胸口 y1290-1560 | center
   "width": 880,               # 图片显示宽度(像素)，高度超过该版位上限会自动缩小
   "crop": [l, t, r, b],       # 可选，原图像素坐标，用来裁掉截图里的界面按钮/棋盘格
   "radius": 28,               # 可选，圆角；logo 这类原图自带圆角的，把 crop 贴着图标裁，再设 radius 抠掉四角
   "caption": "小帅的开放工坊", # 可选，图下方的说明条
   "flash": true}              # 可选，入场时叠一下"冲屏闪粉"，默认关闭
入场动画在 build_draft.py 里: 0.94 -> 1.02 -> 1.0 的弹出 + 淡入 + 停留期缓慢推近 + 淡出。
注意: 低分辨率原图(宽 < 显示宽度/2)放大会发糊，渲染时会打印提醒。
"""
import os

import common  # noqa: F401  (设置 sys.path)
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
BOLD = "C:/Windows/Fonts/msyhbd.ttc"
YELLOW, WHITE = (255, 214, 0, 255), (255, 255, 255, 255)
# 版位: (顶边 y, 允许的最大高度)。人脸大约在 y370-1280，字幕在 y1580 以下
LAYOUTS = {"top": (100, 520), "center": (560, 640), "bottom": (1290, 270)}


def render_image(spec: dict, out_path: str) -> None:
    src = spec["src"]
    im = Image.open(src).convert("RGBA")
    if spec.get("crop"):
        im = im.crop(tuple(spec["crop"]))

    top, max_h = LAYOUTS[spec.get("layout", "top")]
    cap = spec.get("caption")
    if cap:
        max_h -= 90            # 给说明条留位置
    w = spec.get("width", 880)
    h = round(im.height * w / im.width)
    if h > max_h:              # 太高就按高度缩
        h, w = max_h, round(im.width * max_h / im.height)
    if w > im.width * 2:
        print(f"提醒: {os.path.basename(src)} 原图宽 {im.width}px，放大到 {w}px，会发糊，建议换更清晰的图")
    im = im.resize((w, h), Image.LANCZOS)

    r = spec.get("radius", 28)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    im.putalpha(Image.composite(im.getchannel("A"), Image.new("L", (w, h), 0), mask))

    b = 10                     # 白边
    x0 = (W - w) // 2
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    # 阴影
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        (x0 - b, top - b + 14, x0 + w + b, top + h + b + 14), r + b, fill=(0, 0, 0, 150))
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle((x0 - b, top - b, x0 + w + b, top + h + b), r + b, fill=WHITE)
    canvas.alpha_composite(im, (x0, top))

    if cap:
        f = ImageFont.truetype(BOLD, 44)
        tw = d.textlength(cap, font=f)
        px0, py0 = (W - tw) / 2 - 36, top + h + b + 22
        d.rounded_rectangle((px0, py0, px0 + tw + 72, py0 + 70), 35, fill=(14, 16, 22, 230))
        d.text((W / 2, py0 + 35), cap, font=f, fill=YELLOW, anchor="mm")
    canvas.save(out_path)
    print("图片", spec["id"], f"{w}x{h}")


def render_all(plan: dict, card_dir: str) -> None:
    for spec in plan.get("images", []):
        render_image(spec, os.path.join(card_dir, f"{spec['id']}.png"))
