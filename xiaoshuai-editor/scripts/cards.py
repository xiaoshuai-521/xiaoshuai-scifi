"""第 3 步：按 plan.json 里的 cards / stickers / badge 渲染透明 PNG（1080x1920）。

用法: python cards.py <plan.json>
模板（template 字段）:
  badge     角标                  params: text
  name_tag  名牌胶囊              params: text
  hook      大字钩子              params: big, small
  tag       标签+标题卡           params: tag, title, accent(yellow|red), size
  stat      大数字+说明           params: big, caption
  progress  进度条卡              params: label, right, left, bottom_right, ratio(0~1)
  pill      黄色胶囊(求关注/求建议) params: text
  follow    求关注贴图(带表情)    params: text
  outro     结尾大字              params: big, small
所有顶部卡片放在 y230-450（头发上方），贴图放 y1250-1450（胸口，字幕在 y1500 以下）。
"""
import json
import os
import sys

import common  # noqa: F401  (设置 sys.path)
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
BOLD, REG = "C:/Windows/Fonts/msyhbd.ttc", "C:/Windows/Fonts/msyh.ttc"
EMOJI = "C:/Windows/Fonts/seguiemj.ttf"
YELLOW, RED = (255, 214, 0, 255), (255, 69, 58, 255)
WHITE, INK = (255, 255, 255, 255), (20, 20, 20, 255)
DARK = (14, 16, 22, 215)
CY0, CY1 = 230, 450
ACCENT = {"yellow": YELLOW, "red": RED}


def font(size, bold=True):
    return ImageFont.truetype(BOLD if bold else REG, size)


def canvas():
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def center(d, y, text, f, fill, stroke=0):
    w = d.textlength(text, font=f)
    d.text(((W - w) / 2, y), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0, 255))


def panel(d, x0, y0, x1, y1, accent=None, r=36):
    d.rounded_rectangle((x0, y0, x1, y1), r, fill=DARK)
    if accent:
        d.rounded_rectangle((x0, y0 + 24, x0 + 12, y1 - 24), 6, fill=accent)


def t_badge(p):
    im, d = canvas()
    d.rounded_rectangle((50, 110, 260, 190), 24, fill=YELLOW)
    d.text((155, 150), p["text"], font=font(46), fill=INK, anchor="mm")
    return im


def t_name_tag(p):
    im, d = canvas()
    panel(d, 340, CY0, 740, CY0 + 90, r=45)
    d.text((540, CY0 + 45), p["text"], font=font(52), fill=WHITE, anchor="mm")
    return im


def t_hook(p):
    im, d = canvas()
    center(d, 215, p["big"], font(190), YELLOW, 9)
    center(d, 430, p["small"], font(80), WHITE, 7)
    return im


def t_tag(p):
    im, d = canvas()
    acc = ACCENT[p.get("accent", "yellow")]
    panel(d, 110, CY0, 970, CY1, accent=acc)
    d.text((165, CY0 + 28), p["tag"], font=font(34, False), fill=acc)
    d.text((165, CY0 + 80), p["title"], font=font(p.get("size", 100)), fill=WHITE)
    return im


def t_stat(p):
    im, d = canvas()
    center(d, 215, p["big"], font(210), YELLOW, 9)
    center(d, 450, p["caption"], font(70), WHITE, 7)
    return im


def t_progress(p):
    im, d = canvas()
    panel(d, 90, CY0, 990, CY1)
    d.text((140, CY0 + 30), p["label"], font=font(42), fill=WHITE)
    d.text((940, CY0 + 30), p["right"], font=font(42), fill=YELLOW, anchor="ra")
    d.rounded_rectangle((140, CY0 + 105, 940, CY0 + 145), 20, fill=(255, 255, 255, 55))
    d.rounded_rectangle((140, CY0 + 105, 140 + max(20, int(800 * p.get("ratio", 0.3))), CY0 + 145),
                        20, fill=YELLOW)
    d.text((140, CY0 + 160), p["left"], font=font(50), fill=WHITE)
    d.text((940, CY0 + 172), p["bottom_right"], font=font(40, False), fill=WHITE, anchor="ra")
    return im


def t_pill(p):
    im, d = canvas()
    d.rounded_rectangle((140, CY0, 940, CY0 + 160), 48, fill=YELLOW)
    d.text((540, CY0 + 80), p["text"], font=font(58), fill=INK, anchor="mm")
    return im


def t_follow(p):
    im, d = canvas()
    d.rounded_rectangle((230, 1250, 850, 1410), 80, fill=YELLOW)
    d.text((540, 1330), p["text"], font=font(64), fill=INK, anchor="mm")
    ef = ImageFont.truetype(EMOJI, 130)
    d.text((250, 1250), "\u2764\ufe0f", font=ef, embedded_color=True, anchor="mm")
    d.text((760, 1460), "\U0001F446", font=ef, embedded_color=True, anchor="mm")
    return im


def t_outro(p):
    im, d = canvas()
    center(d, 215, p["big"], font(170), YELLOW, 9)
    d.text((540, 430), p["small"], font=font(34, False), fill=WHITE, anchor="mm",
           stroke_width=3, stroke_fill=(0, 0, 0, 255))
    return im


TEMPLATES = {"badge": t_badge, "name_tag": t_name_tag, "hook": t_hook, "tag": t_tag,
             "stat": t_stat, "progress": t_progress, "pill": t_pill, "follow": t_follow,
             "outro": t_outro}


def render_all(plan: dict, plan_dir: str) -> str:
    out = os.path.join(plan_dir, plan.get("cards_dir", "cards"))
    os.makedirs(out, exist_ok=True)
    # 镜头里头顶留白不足时，用 card_y 整体上移顶部卡片（负数向上）；贴图在胸口，不跟着动。
    offset = int(plan.get("card_y", 0))
    items = [(it, offset) for it in plan.get("cards", [])]
    if plan.get("badge"):
        items.append(({"id": "badge", **plan["badge"]}, offset))
    items += [(it, 0) for it in plan.get("stickers", [])]
    for it, shift in items:
        tpl = TEMPLATES.get(it["template"])
        if tpl is None:
            raise ValueError(f"未知模板 {it['template']}（可用: {', '.join(TEMPLATES)}）")
        image = tpl(it["params"])
        if shift:
            moved = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            moved.paste(image, (0, shift))
            image = moved
        image.save(os.path.join(out, f"{it['id']}.png"))
        print("卡片", it["id"])
    return out


if __name__ == "__main__":
    path = os.path.abspath(sys.argv[1])
    render_all(json.load(open(path, encoding="utf-8")), os.path.dirname(path))
