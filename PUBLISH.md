# 发布到 GitHub 的步骤

这个目录是**可直接公开**的版本，和个人工作区没有共享文件。发布前照下面走一遍。

## 1. 先确认没带出私货

```powershell
# 目录里不该出现个人素材、草稿、账号名
Get-ChildItem -Recurse -File | Where-Object { $_.Extension -match '\.(mp4|mov|jpg|png)$' }
Select-String -Path (Get-ChildItem -Recurse -Include *.py,*.md,*.json) -Pattern 'D:\\\\|C:/Users/|素材\\\\|work_'
```

最后一条应该没有命中（示例图都在 `examples/assets/`，且被 `.gitignore` 排除）。`scripts` 里只保留
`XS_*` 环境变量这类通用写法。

## 2. 建仓推送

```powershell
cd release\xiaoshuai-scifi
git init -b main
git add .
git status --short        # 确认没有 mp4/png/草稿
git commit -m "feat: scifi challenge-log skill for Jianying drafts"
git remote add origin git@github.com:<你>/xiaoshuai-scifi.git
git push -u origin main
```

## 3. 补两样东西

- **截图**：在 `docs/` 放 2–3 张成片抽帧（1080×1920 → 缩到 540 宽），不要放含个人信息或他人肖像的帧。
- **仓库描述**：一句话说明「程序化生成剪映草稿 + 自制科幻包装」，加 topics：`jianying`、`video-editing`、`python`、`template`。

## 4. 两个取舍

- **依赖**：`xiaoshuai-scifi` 需要同仓库的 `xiaoshuai-editor`。发布时把两个目录一起带上，或分别建仓并在 README 里写清安装顺序。
- **LICENSE**：默认 MIT。想用别的（Apache-2.0 / 保留商用授权）就替换 `LICENSE` 并在 README 改一行。

## 5. 别做的事

- 不要把 `examples/assets/` 里的真实原片、截图、成片提交上去——`.gitignore` 已排除，但 `git add -f` 会绕过。
- 不要把带个人账号名、私信、后台数据的画面放进示例。
- 不要把私有工作区的 plan（含真实文案与时间轴）当成示例发布。
