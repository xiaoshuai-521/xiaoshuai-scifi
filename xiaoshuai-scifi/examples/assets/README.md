# examples/assets

模板计划引用的素材放在这里，跑之前先补三个文件：

| 文件 | 用途 | 要求 |
| --- | --- | --- |
| `clip.mp4` | 原片 | 1080×1920、30fps 竖屏口播，**字幕已烧进画面**（白粗体 + 黑描边） |
| `research.png` | 研究页截图 | 1080 宽的网页整页或标题区截图 |
| `course.png` | 学习/产品页截图 | 同上，建议只截标题带，避免按钮和横幅 |

抓截图（Playwright + 本机 Chrome）：

```python
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    page = p.chromium.launch(channel="chrome", headless=True).new_page(
        viewport={"width": 1080, "height": 1400})
    page.goto("https://example.com", wait_until="networkidle")
    page.screenshot(path="research.png")
```

注意：

- 这三张图不进仓库（`.gitignore` 已排除），换素材只在本机放。
- 截图里如果含他人照片、个人数据或未公开内容，别公开分发。
- 引用外部资料时在 `caption` 里写清机构、编号与日期，片子里只讲研究范围，不替别人下结论。
