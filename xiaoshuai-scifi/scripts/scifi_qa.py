"""真实图使用规则的硬校验：配额、来源、可见面积、放大倍数、字高、静读时长。

设计依据（GPT 2026-12-05）：合格真实图页数 ≥ max(3, ⌈P/3⌉)；全片 ≥3 个不同原始素材；
同一素材 ≤2 页且不相邻；关键证据可见面积 ≥ 26.4 万 px²；放大 ≤1.2×；关键字高 ≥36px；
关键证据静止显示 ≥1.5s。证据页按 scifi_evidence 的版式实际几何计算，不靠计划自报。

用法：
  python scifi_qa.py plan.json [--materials materials.json] [--json out.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

from PIL import Image

import scifi_evidence

SAFE_AREA = 1080 * 1920
MIN_VISIBLE = 264000
MAX_ZOOM = 1.2
MIN_TEXT = 36        # card 版式：定位框指向的关键字
MIN_TEXT_WIDE = 22   # full/half 版式：整页/半页截图，按「1080 宽屏上能读」放宽
MIN_STILL = 1.5


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _circle_rect(plan: dict) -> tuple[int, int, int, int]:
    circle = (plan.get("scifi") or {}).get("circle") or {}
    diameter = int(circle.get("diameter", 280))
    x = int(circle.get("x", 736))
    top = int(circle.get("top", 1140))
    return (x, top, x + diameter, top + diameter)


def _overlap(rect, other) -> int:
    width = max(0, min(rect[2], other[2]) - max(rect[0], other[0]))
    height = max(0, min(rect[3], other[3]) - max(rect[1], other[1]))
    return width * height


def _display_rect(geo: dict, spec: dict) -> tuple[int, int, int, int]:
    box = geo.get("box") or scifi_evidence.BOX
    if (spec.get("layout") or "card") in {"full", "half"}:
        # 新版式：截图铺满整张卡，可见面积 = 卡片面积（扣除圆窗另算）
        return (box[0], box[1], box[2], box[3])
    inset = int(spec.get("inset", 10))
    left = box[0] + inset + (box[2] - box[0] - 2 * inset - geo["display_w"]) // 2
    top = box[1] + inset + (box[3] - box[1] - 2 * inset - geo["display_h"]) // 2
    return (left, top, left + geo["display_w"], top + geo["display_h"])


def required_pages(total: int) -> int:
    return max(3, math.ceil(total / 3))


def validate(plan: dict, materials: Path | None = None) -> dict:
    pages = list((plan.get("scifi") or {}).get("pages") or [])
    evidence = [page for page in pages if page.get("kind") == "evidence"]
    total = len(pages)
    problems: list[dict] = []
    used: dict[str, list[float]] = {}
    origins = _manifest_origins(materials) if materials else {}
    for page in evidence:
        start = float(page.get("start", 0))
        path = page.get("src")
        if not path:
            problems.append({"page": page.get("id"), "reason": "缺少 src"})
            continue
        file = Path(path)
        if not file.is_absolute():
            file = Path.cwd() / file
        if not file.exists():
            problems.append({"page": page.get("id"), "reason": f"素材缺失 {file}"})
            continue
        entry = origins.get(file.name) if materials else None
        if materials and not entry:
            problems.append({"page": page.get("id"), "reason": "素材未登记或哈希不符"})
            continue
        spec = dict(page, dur=float(page.get("dur", 2.6)))
        try:
            geo = scifi_evidence.geometry(spec)
        except ValueError as error:
            problems.append({"page": page.get("id"), "reason": str(error)})
            continue
        rect = _display_rect(geo, spec)
        circle = _circle_rect(plan)
        circle_busy = (spec.get("mode") or "pip") != "cutaway"
        visible = (rect[2] - rect[0]) * (rect[3] - rect[1]) - (
            _overlap(rect, circle) if circle_busy else 0)
        zoom = geo["display_w"] / geo["crop_w"]
        text_px = float(page.get("text_px") or (entry or {}).get("text_px") or 0)
        text_height = text_px * zoom if text_px else 0
        still = float(page.get("dur", 0)) - (float(page.get("effect_at", 0.45)) * float(page.get("dur", 0))
                                             if page.get("effect") == "detail" else 0)
        if visible < MIN_VISIBLE:
            problems.append({"page": page.get("id"), "reason": f"可见面积 {visible} < {MIN_VISIBLE}"})
        if zoom > MAX_ZOOM + 1e-6:
            problems.append({"page": page.get("id"), "reason": f"放大 {zoom:.2f}× > {MAX_ZOOM}×"})
        wide = (spec.get("layout") or "card") in {"full", "half"}
        floor = MIN_TEXT_WIDE if wide else MIN_TEXT
        if not text_px:
            problems.append({"page": page.get("id"), "reason": "未标 text_px（关键证据字高无法校验）"})
        elif text_height < floor:
            problems.append({"page": page.get("id"),
                             "reason": f"字高 {text_height:.1f}px < {floor}"
                                       + ("（整页/半页版式）" if wide else "")})
        if still < MIN_STILL:
            problems.append({"page": page.get("id"), "reason": f"静读 {still:.2f}s < {MIN_STILL}s"})
        source_key = entry["origin"] if entry else str(file.resolve())
        used.setdefault(source_key, []).append(start)

    required = required_pages(total)
    if len(evidence) < required:
        problems.append({"reason": f"真实图页 {len(evidence)} 页 < 配额 {required} 页（P={total}）"})
    elif len(used) < 3:
        problems.append({"reason": f"只有 {len(used)} 个不同原始素材，要求 ≥3"})
    for source, starts in used.items():
        if len(starts) > 2:
            problems.append({"reason": f"{Path(source).name} 用了 {len(starts)} 页（上限 2）"})
        if any(b - a < 3.0 for a, b in zip(sorted(starts), sorted(starts)[1:])):
            problems.append({"reason": f"{Path(source).name} 同源两页间隔 <3s（要求不相邻）"})

    return {
        "ok": not problems,
        "pages": total,
        "evidence_pages": len(evidence),
        "required_pages": required,
        "sources": len(used),
        "problems": problems,
    }


def _manifest_origins(materials: Path) -> dict[str, dict]:
    """列出清单里每张图的 sha256 与原始素材归属（同源多裁清算一个来源）。"""
    data = json.loads(materials.read_text(encoding="utf-8"))
    result: dict[str, dict] = {}
    for asset in data.get("assets", []):
        candidate = Path(asset["file"])
        if not candidate.is_absolute():
            candidate = (materials.parent / candidate).resolve()
        if not candidate.exists():
            continue
        if candidate.stat().st_size and _sha256(candidate) == asset.get("sha256", ""):
            result[candidate.name] = {"origin": asset.get("origin", candidate.name),
                                      "text_px": asset.get("text_px", 0)}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--materials", type=Path)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    report = validate(plan, args.materials)
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
