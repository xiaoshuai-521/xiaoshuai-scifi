"""把烧死在画面里的字幕轨转成 transcript.v1.json，并可与手写 plan 对账。

原片（4K60 竖屏）→ ffmpeg 按 5fps 解码底部字幕带（1080 宽）→ 用「白字掩码」找字幕切换点
→ 只对切换点 OCR（rapidocr，行切分 + rec-only，比整图 det 快 10 倍以上）→ 文本相近且
连续的样本合成一条 cue，cue 内多帧投票去掉偶发错字。

输出 transcript.v1.json：
  schema_version / source / extractor / cues[]
  cue: cue_id, start_s, end_s, text（校正后）, raw_text（识别原文）, confidence, evidence（证据帧）

用法：
  python transcript.py 素材/11月29日.mp4 --out work_1129/transcript.v1.json
  python transcript.py 素材/11月29日.mp4 --out t.json --plan plans/plan_11月29日_挑战日志_v6.json
  python transcript.py --check t.json --plan plans/plan_11月29日_挑战日志_v6.json
  python transcript.py --apply t.json corrections.json      # 把人工校正写回 text
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from PIL import Image

SKILL = Path(__file__).resolve().parents[1]
EDITOR = SKILL.parent / "xiaoshuai-editor" / "scripts"
for extra in (SKILL / "scripts", EDITOR):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from scifi_common import W, ffmpeg_exe, load_plan
import common  # noqa: F401  只为把 skill-dev/.venv 的 site-packages 加进 sys.path

BAND_TOP, BAND_BOTTOM = 1400, 1800
SAMPLE_FPS = 5.0
CHANGE_PIXELS = 800  # 白字掩码异或像素数超过它才算换句（1080×220 的 0.5%）
SAFETY_EVERY = 10  # 每 2 秒强制 OCR 一次，兜住渐隐/慢变
MIN_CUE = 0.15
SAME_CUE = 0.8  # 与当前 cue 代表文本的字符重合度超过它就算同一句
WHITE = 232
TZ = timezone(timedelta(hours=8))


def band_frames(source: Path, fps: float, band: tuple[int, int]):
    """按 fps 解码字幕带，逐帧返回 (时间, PIL.Image)。"""
    ffmpeg, _ = ffmpeg_exe()
    top, bottom = band
    height = bottom - top
    # 先在原分辨率上裁字幕带再缩到 1080 宽：4K 片源直接缩到 1080 再裁会把字压成一半
    top_ratio = top / 1920
    height_ratio = height / 1920
    cmd = [
        ffmpeg, "-v", "error", "-nostdin", "-i", str(source),
        "-vf", f"fps={fps},crop=iw:ih*{height_ratio:.4f}:0:ih*{top_ratio:.4f},scale={W}:-2",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    size = W * height * 3
    index = 0
    try:
        while True:
            raw = proc.stdout.read(size)
            if len(raw) < size:
                return
            yield index / fps, Image.frombytes("RGB", (W, height), raw)
            index += 1
    finally:
        if proc.stdout:
            proc.stdout.close()
        proc.wait()


def row_bands(gray: np.ndarray) -> list[tuple[int, int]]:
    """按亮像素投影切出每行字幕的 y 区间；两行粘在一起时从最空的一行劈开。"""
    rows = (gray > WHITE).sum(axis=1)
    rows = np.where(rows >= 25, rows, 0)
    runs, inside = [], False
    for y, count in enumerate(rows):
        if count >= 3 and not inside:
            start, inside = y, True
        elif count < 3 and inside:
            runs.append([start, y])
            inside = False
    if inside:
        runs.append([start, len(rows)])
    merged: list[list[int]] = []
    for start, end in runs:
        if merged and start - merged[-1][1] <= 6:
            merged[-1][1] = end
        else:
            merged.append([start, end])
    bands: list[tuple[int, int]] = []
    for start, end in merged:
        if end - start > 80:
            middle = rows[start + 20:end - 20]
            cut = start + 20 + int(np.argmin(middle)) if len(middle) else (start + end) // 2
            bands.append((start, cut))
            bands.append((cut, end))
        else:
            bands.append((start, end))
    return [band for band in bands if band[1] - band[0] >= 22]


def read_text(engine, image: Image.Image) -> tuple[str, float]:
    """行切分后逐行 rec-only 识别，返回 (两行用换行拼起的文本, 平均置信度)。"""
    gray = np.asarray(image.convert("L"))
    pieces, scores = [], []
    for top, bottom in row_bands(gray):
        mask = gray[top:bottom] > 160
        columns = np.where(mask.any(axis=0))[0]
        if len(columns) == 0:
            continue
        left, right = max(0, int(columns[0]) - 8), min(image.width, int(columns[-1]) + 8)
        crop = image.crop((left, max(0, top - 8), right, min(image.height, bottom + 8)))
        crop = crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.LANCZOS)
        result, _ = engine(np.array(crop), use_det=False, use_cls=False, use_rec=True)
        if not result:
            continue
        item = result[0]
        content = item[0] if isinstance(item, (list, tuple)) else str(item)
        score = float(item[1]) if isinstance(item, (list, tuple)) and len(item) > 1 else 0.0
        pieces.append(content)
        scores.append(score)
    text = "\n".join(pieces)
    confidence = sum(scores) / len(scores) if scores else 0.0
    return text, confidence


def normalize(text: str) -> str:
    return "".join(ch for ch in text if not ch.isspace())


def overlap_ratio(reference: str, hypothesis: str) -> float:
    """按字符多重集重合度算相似度：够判「是不是同一句」，不追求编辑距离。"""
    left, right = Counter(reference), Counter(hypothesis)
    shared = sum((left & right).values())
    return shared / max(1, max(len(reference), len(hypothesis)))


def pick_representative(samples: list[dict]) -> dict:
    """cue 内多帧投票：取与其他样本平均相似度最高的那条，压掉偶发错字。"""
    best, best_score = samples[0], -1.0
    for candidate in samples:
        score = sum(overlap_ratio(normalize(candidate["text"]), normalize(other["text"]))
                    for other in samples)
        if score > best_score:
            best, best_score = candidate, score
    return best


def merge_fragments(groups: list[dict]) -> list[dict]:
    """OCR 在换句瞬间会读到残句：与上一条时间相接且文字相近的，并进去；取更完整的那句。"""
    merged: list[dict] = []
    for group in groups:
        if not merged:
            merged.append(group)
            continue
        previous = merged[-1]
        gap = group["samples"][0]["t"] - (previous["samples"][-1]["t"] + 0.2)
        left = normalize(pick_representative(previous["samples"])["text"])
        right = normalize(pick_representative(group["samples"])["text"])
        if gap <= 0.45 or (gap <= 0.9 and overlap_ratio(left, right) >= 0.6):
            previous["samples"].extend(group["samples"])
            previous["end"] = group.get("end")
            if len(right) > len(left):
                previous["frame"] = group["frame"]
            continue
        merged.append(group)
    return merged


def extract(source: Path, out: Path, band=(BAND_TOP, BAND_BOTTOM), fps=SAMPLE_FPS,
            change_pixels=CHANGE_PIXELS) -> dict:
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as error:  # pragma: no cover - 环境相关
        raise SystemExit("缺少 rapidocr-onnxruntime：pip install rapidocr-onnxruntime") from error

    engine = RapidOCR()
    evidence_dir = out.parent / f"{out.stem}_evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)

    groups: list[dict] = []
    current = None
    previous_mask = None
    started = time.monotonic()
    for count, (moment, image) in enumerate(band_frames(source, fps, band)):
        gray = np.asarray(image.convert("L"))
        mask = gray > WHITE
        changed = previous_mask is None or np.count_nonzero(mask ^ previous_mask) >= change_pixels
        previous_mask = mask
        if not changed and count % SAFETY_EVERY:
            continue
        text, confidence = read_text(engine, image)
        key = normalize(text)
        same = bool(current and key and overlap_ratio(
            key, normalize(pick_representative(current["samples"])["text"])) >= SAME_CUE)
        if same:
            current["samples"].append({"t": moment, "text": text, "confidence": confidence})
            continue
        if current:
            current["end"] = moment
            groups.append(current)
            current = None
        if key:
            current = {"samples": [{"t": moment, "text": text, "confidence": confidence}],
                       "frame": image, "end": None}
        if count % 25 == 0:
            print(f"  {moment:6.1f}s / OCR {count // 25} 次切换点 / {time.monotonic() - started:.0f}s", flush=True)
    if current:
        current["end"] = current["samples"][-1]["t"] + 1.0 / fps
        groups.append(current)

    cues: list[dict] = []
    for group in merge_fragments(groups):
        samples = group["samples"]
        best = pick_representative(samples)
        start = samples[0]["t"]
        end = group.get("end") or samples[-1]["t"] + 1.0 / fps
        if end - start < MIN_CUE:
            continue
        cue_id = f"c{len(cues) + 1:03d}"
        name = f"{cue_id}.png"
        frame = group["frame"]
        frame.save(evidence_dir / name)
        cues.append({
            "cue_id": cue_id,
            "start_s": round(start, 3),
            "end_s": round(end, 3),
            "text": "\n".join(line for line in best["text"].splitlines() if line.strip()),
            "raw_text": "\n".join(line for line in best["text"].splitlines() if line.strip()),
            "confidence": round(max(item["confidence"] for item in samples), 3),
            "evidence": f"{evidence_dir.name}/{name}",
        })

    payload = {
        "schema_version": "transcript.v1",
        "source": {"path": str(source), "band": list(band), "sample_fps": fps},
        "extractor": {
            "name": "rapidocr-onnxruntime",
            "version": _rapidocr_version(),
            "change_pixels": change_pixels,
            "created_at": datetime.now(TZ).isoformat(timespec="seconds"),
        },
        "cues": cues,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"共 {len(cues)} 条 cue，写入 {out}")
    return payload


def _rapidocr_version() -> str:
    try:
        from importlib.metadata import version
        return version("rapidocr-onnxruntime")
    except Exception:  # pragma: no cover
        return "unknown"


def check(transcript_path: Path, plan_path: Path) -> dict:
    transcript = json.loads(Path(transcript_path).read_text(encoding="utf-8-sig"))
    plan = load_plan(plan_path)
    cues = transcript["cues"]
    captions = plan.get("shot_captions", [])
    matched, ratios, errors = 0, [], []
    for start, end, content in captions:
        window = [cue for cue in cues if cue["end_s"] > start - 0.05 and cue["start_s"] < end + 0.05]
        hypothesis = normalize("".join(cue["text"] for cue in window))
        reference = normalize(content)
        ratio = overlap_ratio(reference, hypothesis)
        ratios.append(ratio)
        if window and ratio >= 0.8:
            matched += 1
            errors.append(abs(window[0]["start_s"] - start))
        flag = "ok " if ratio >= 0.8 else "!! "
        print(f"{flag}{start:5.1f}-{end:5.1f} {ratio:.2f} 期望「{reference}」← 识别「{hypothesis}」")
    errors.sort()
    p95 = errors[max(0, int(len(errors) * 0.95) - 1)] if errors else float("nan")
    gaps = []
    for previous, current in zip(cues, cues[1:]):
        gap = current["start_s"] - previous["end_s"]
        if gap > 2.5:
            gaps.append([round(previous["end_s"], 2), round(current["start_s"], 2)])
    report = {
        "cues": len(cues),
        "captions": len(captions),
        "matched": matched,
        "recall": round(matched / max(1, len(captions)), 3),
        "mean_char_ratio": round(sum(ratios) / max(1, len(ratios)), 3),
        "boundary_error_p95_s": round(p95, 3) if errors else None,
        "blank_gaps": gaps,
    }
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return report


def apply_corrections(transcript_path: Path, corrections_path: Path) -> None:
    transcript = json.loads(Path(transcript_path).read_text(encoding="utf-8-sig"))
    corrections = load_plan(corrections_path)
    applied = 0
    for cue in transcript["cues"]:
        if cue["cue_id"] in corrections:
            cue["text"] = corrections[cue["cue_id"]]
            applied += 1
    Path(transcript_path).write_text(json.dumps(transcript, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"已校正 {applied} 条 → {transcript_path}")


def verify(transcript_path: Path, sample: int) -> dict:
    """抽若干 cue 的证据帧，用 det+rec 的慢速识别当参照，估行切分识别的字符准确率。"""
    from rapidocr_onnxruntime import RapidOCR

    transcript = json.loads(Path(transcript_path).read_text(encoding="utf-8-sig"))
    engine = RapidOCR()
    cues = [cue for cue in transcript["cues"] if cue["evidence"]]
    step = max(1, len(cues) // max(1, sample))
    ratios = []
    for cue in cues[::step][:sample]:
        image = Image.open(Path(transcript_path).parent / cue["evidence"]).convert("RGB")
        result, _ = engine(np.array(image))
        truth = normalize("".join(item[1] for item in (result or [])))
        guess = normalize(cue["text"])
        ratio = overlap_ratio(truth, guess)
        ratios.append(ratio)
        flag = "ok " if ratio >= 0.85 else "!! "
        print(f"{flag}{cue['cue_id']} {cue['start_s']:5.1f}s {ratio:.2f} 参照「{truth}」← 行识别「{guess}」")
    report = {
        "sampled": len(ratios),
        "mean_ratio": round(sum(ratios) / max(1, len(ratios)), 3),
        "min_ratio": round(min(ratios), 3) if ratios else None,
        "pass_rate": round(sum(1 for value in ratios if value >= 0.85) / max(1, len(ratios)), 3),
    }
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return report


def to_markdown(transcript_path: Path, markdown_path: Path) -> None:
    """给人工校对用：一条一行，带证据帧路径。"""
    transcript = json.loads(Path(transcript_path).read_text(encoding="utf-8-sig"))
    lines = [f"# 字幕转写（{transcript['source']['path']}）", "",
             "校对：改 `text` 后写进 `corrections.json`（键=cue_id），"
             f"再执行 `python transcript.py --apply {transcript_path.name} corrections.json`。", "",
             "| cue | 起止 | 置信度 | 文本 | 证据帧 |", "|---|---|---|---|---|"]
    for cue in transcript["cues"]:
        content = cue["text"].replace("|", "\\|").replace("\n", " / ")
        lines.append(f"| {cue['cue_id']} | {cue['start_s']:.2f}–{cue['end_s']:.2f} | "
                     f"{cue['confidence']:.2f} | {content} | {cue['evidence']} |")
    markdown_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"校对表写入 {markdown_path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", nargs="?", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--plan", type=Path, help="对账用手写 plan（抽 shot_captions 当真值）")
    parser.add_argument("--check", type=Path, help="跳过抽取，直接对账已有 transcript")
    parser.add_argument("--verify", nargs=2, type=Path, metavar=("TRANSCRIPT", "SAMPLE"))
    parser.add_argument("--markdown", nargs=2, type=Path, metavar=("TRANSCRIPT", "OUT"))
    parser.add_argument("--apply", nargs=2, type=Path, metavar=("TRANSCRIPT", "CORRECTIONS"))
    parser.add_argument("--band", nargs=2, type=int, default=[BAND_TOP, BAND_BOTTOM])
    parser.add_argument("--fps", type=float, default=SAMPLE_FPS)
    parser.add_argument("--change-pixels", type=int, default=CHANGE_PIXELS)
    args = parser.parse_args()

    if args.apply:
        apply_corrections(*args.apply)
        return 0
    if args.markdown:
        to_markdown(args.markdown[0], args.markdown[1])
        return 0
    if args.verify:
        verify(args.verify[0], int(str(args.verify[1])))
        return 0
    if args.check:
        check(args.check, args.plan)
        return 0
    if not args.source or not args.out:
        parser.error("需要源视频与 --out，或用 --check / --verify / --apply")
    extract(args.source, args.out, tuple(args.band), args.fps, args.change_pixels)
    if args.plan:
        check(args.out, args.plan)
    return 0


if __name__ == "__main__":
    sys.exit(main())
