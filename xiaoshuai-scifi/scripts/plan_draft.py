"""从 transcript.v1.json 让模型写一版 plan.v7.draft.json，再交给 plan_compile 校验编译。

模型只负责选内容与文案；时间换算、几何、引用校验全在 plan_compile 里。
校验不过会把问题清单回喂给模型重写，最多 3 次。

用法：
    python plan_draft.py work_1129/transcript.v1.json \
        --video "D:\\剪影\\11月29日.mp4" --name 小帅_11月29日_第13天_挑战日志_v7 \
        --day "DAY 13" --ep "EP.04" \
        --draft plans/plan_11月29日_v7.draft.json --out plans/plan_11月29日_挑战日志_v7.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
EDITOR = SKILL.parent / "xiaoshuai-editor" / "scripts"
for extra in (SKILL / "scripts", EDITOR):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import common  # noqa: F401  注入 venv site-packages
from plan_compile import CompileError, audio_duration, compile_plan
from scifi_llm import ask, extract_json

MAX_ATTEMPTS = 3

PROMPT = """你是「小帅 · 科幻挑战日志」的剪辑编剧。给你一条口播原片的字幕（带时间），
请写一份分镜计划 JSON，程序会把它编译成剪映草稿。

## 本条的已知信息
- 日期：{date}，{day}，{ep}，片长 {duration:.1f} 秒。

## 硬规则（违反会被程序拒绝）
1. 只能使用字幕里出现的信息。不许编造事实、数字、人名、日期、项目名；要写数字只能照抄字幕里出现的。
2. 每个章节、每一页都必须用 `cue_ids` 引用它依据的句子（1–4 个 cue id）。
3. `chapters` 写 {min_chapters}–{max_chapters} 个：`{{"at": 秒, "label": "≤10 字"}}`，时间取所引 cue 的 start_s，必须递增。
4. `pages` 写 {min_pages}–{max_pages} 页，按时间顺序，每页：
   `{{"kind": "...", "start": 秒, "dur": 2.0–3.8, "cue_ids": [...], ...页型字段}}`
   - start 取所引第一条 cue 的 start_s（可微调 ±0.3 避开上一页），页面之间不能重叠；
   - 第一页必须是 `target`，全片只能有 1 个 `target`；
   - `calendar`、`route` 各最多 1 页，`screen` 最多 6 页，其余用 `lines`；
   - **页型分布**：`lines` 最多 6 页；全片必须至少用 1 次 `calendar`、1 次 `route`、2 次 `screen`
     （字幕里确实出现天数/时间推移才用 calendar，出现「谁交给谁、哪一步接哪一步」才用 route，
     出现做法/工具/产出才用 screen）；同一种页型连续不要超过 2 页；
   - 最后一页必须在片尾 CTA（{cta:.1f}s）之前结束。
5. 页型字段（超字数会被拒绝）：
   - target: kicker≤8, small≤12, big≤8, axis{{left≤6,right≤6}}, day≤10, foot=[最多 2 行，每行≤14 字]
   - lines: kicker≤8, title≤8, lines[2–4 行，每行≤14 字], caption≤14
   - calendar: kicker≤8, title≤8, filled=天数(int), left≤6, right≤6, caption≤14
   - route: kicker≤8, title≤8, stops[正好 3 个 {{label≤6, value≤14}}], caption≤14
   - screen: kicker≤8, title≤8, rows[3–4 个 {{label≤6,value≤12}}] 或 code[3–6 项，
     字符串或 {{"t":"一行命令或输出","style":"cmd|out"}}，每行≤26 字符],
     stats 可选（口播里确有真实数字时才写，正好 3 个 {{value≤8, label≤10}}，不要为了版式编数字）, caption≤14
6. 文案风格：第一人称、口语、短句；不要广告腔和抽象大词；title 尽量 4–7 字；每页 caption 是一句能念出来的话。
7. 内容安排：target 交代「这是第几天、在做什么」；中间用 lines/calendar/route/screen 把口播里的进展、方法、数据讲清楚；
   不要为凑页数写空洞的页面；字幕里没提的东西不要写。

## 输出
只输出一个 JSON 对象，不要解释、不要 Markdown：
{{"chapters": [...], "pages": [...]}}

## 字幕（cue 起始-结束 「文本」）
{transcript}
"""


def render_prompt(transcript: dict, duration: float, date: str, day: str, ep: str) -> str:
    lines = []
    for cue in transcript["cues"]:
        text = cue["text"].replace("\n", "")
        lines.append(f"{cue['cue_id']} {cue['start_s']:.1f}-{cue['end_s']:.1f} 「{text}」")
    short = duration < 60
    return PROMPT.format(date=date, day=day, ep=ep, duration=duration,
                         cta=duration - 3.4, transcript="\n".join(lines),
                         min_chapters=7 if short else 9, max_chapters=11 if short else 13,
                         min_pages=9 if short else 12, max_pages=13 if short else 16)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("transcript", type=Path)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--draft", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--date", default="")
    parser.add_argument("--day", default="")
    parser.add_argument("--ep", default="")
    parser.add_argument("--model", default="")
    args = parser.parse_args()

    transcript = json.loads(args.transcript.read_text(encoding="utf-8-sig"))
    duration = audio_duration(args.video)
    base = render_prompt(transcript, duration, args.date, args.day, args.ep)
    episode = {"label": "挑战日志", "day": args.day, "ep": args.ep}

    problems: list[str] = []
    for attempt in range(1, MAX_ATTEMPTS + 1):
        brief = base if not problems else (
            base + "\n\n## 上一版被程序拒绝，问题如下（请全部修掉后重新输出完整 JSON）\n"
            + "\n".join(f"- {item}" for item in problems))
        try:
            reply, usage = ask(brief, **({"model": args.model} if args.model else {}))
        except RuntimeError as error:
            problems = [f"模型接口失败：{error}"]
            print(f"  模型接口失败：{error}", flush=True)
            continue
        (args.draft.with_suffix(f".attempt{attempt}.txt")).write_text(reply, encoding="utf-8")
        print(f"[第 {attempt} 次] {usage.get('input_tokens','?')} 入 / "
              f"{usage.get('output_tokens','?')} 出，{len(reply)} 字", flush=True)
        try:
            draft = extract_json(reply)
            draft.setdefault("day", args.day)
            draft.setdefault("ep", args.ep)
            plan, report = compile_plan(draft, transcript, duration, args.name,
                                        args.video, episode)
        except (CompileError, ValueError, OSError) as error:
            problems = error.issues if isinstance(error, CompileError) else [str(error)]
            print(f"  未通过：{len(problems)} 条问题，例如 {problems[:3]}")
            continue

        args.draft.parent.mkdir(parents=True, exist_ok=True)
        args.draft.write_text(json.dumps(draft, ensure_ascii=False, indent=1), encoding="utf-8")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=1))
        print(f"草稿 → {args.draft}\n计划 → {args.out}")
        return 0

    print("三次都没通过，最后一次问题：", file=sys.stderr)
    for issue in problems:
        print(f"  - {issue}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
