"""调模型写文案/计划的极简客户端：千问 3.7 Plus（opencode-go 网关）。

只用标准库：读 DSH 凭据 → POST Anthropic Messages 格式 → 返回文本与用量。
凭据来自 C:\\Users\\dong\\.dsh\\.credentials.yaml 里 oc_sk_ 开头的 DSH_OPENCODE_GO_ACCOUNT_*。

用法（脚本内）：
    from scifi_llm import ask, extract_json
    reply, usage = ask("……简报……")
    data = extract_json(reply)
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ENDPOINT = "https://opencode.ai/zen/go/v1/messages"
DEFAULT_MODEL = os.environ.get("XS_LLM_MODEL", "qwen3.7-plus")
CREDENTIALS = Path.home() / ".dsh" / ".credentials.yaml"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


def api_key() -> str:
    """从 DSH 凭据里取出 oc_sk_ 密钥。"""
    override = os.environ.get("XS_LLM_KEY")
    if override:
        return override
    text = CREDENTIALS.read_text(encoding="utf-8")
    for line in text.splitlines():
        if "DSH_OPENCODE_GO_ACCOUNT" in line and "oc_sk_" in line:
            tail = line.split("oc_sk_", 1)[1].strip().strip('"').strip("'")
            return "oc_sk_" + tail
    raise SystemExit(f"在 {CREDENTIALS} 里找不到 oc_sk_ 密钥，可用 XS_LLM_KEY 指定")


def ask(brief: str, model: str = DEFAULT_MODEL, max_tokens: int = 6000,
        timeout: int = 300, attempts: int = 4) -> tuple[str, dict]:
    """发一条 user 消息，返回 (文本, usage)。超时/网络错误自动重发。

    非流式请求要等整段生成完才返回，服务端偶尔会卡住不响应（读超时）。
    这里按「短超时 + 多次重发」处理，避免一次卡死把整轮计划生成拖没。
    """
    last: Exception | None = None
    for index in range(1, attempts + 1):
        try:
            return _ask_once(brief, model, max_tokens, timeout)
        except (TimeoutError, urllib.error.URLError) as error:
            last = error
            if index < attempts:
                print(f"  [第 {index}/{attempts} 次请求失败] {type(error).__name__}: {error}，重发", flush=True)
                time.sleep(3)
    raise RuntimeError(f"模型接口连续 {attempts} 次超时/网络失败：{last}") from last


def _ask_once(brief: str, model: str, max_tokens: int, timeout: int) -> tuple[str, dict]:
    body = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": brief}],
    }
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "content-type": "application/json; charset=utf-8",
            "accept": "application/json",
            "anthropic-version": "2023-06-01",
            "x-api-key": api_key(),
            "x-opencode-session": str(uuid.uuid4()),
            "user-agent": UA,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:500]
        raise SystemExit(f"模型接口返回 HTTP {error.code}: {detail}") from error
    text = "".join(block.get("text", "") for block in payload.get("content", []))
    usage = dict(payload.get("usage", {}))
    usage.setdefault("model", payload.get("model", model))
    return text, usage


FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def extract_json(text: str) -> dict:
    """从回复里抠出 JSON（允许 ```json 围栏，或前后有解释性文字）。"""
    fenced = FENCE.search(text)
    candidate = fenced.group(1) if fenced else text
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("回复里没有 JSON 对象")
    return json.loads(candidate[start:end + 1])
