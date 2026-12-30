---
name: doubao-seedance-voiceover
display-name: 豆包 Seedance 角色配音口播
description: 用豆包网页版「视频生成」(Seedance) 按人设+方言+情绪+台词生成带对白的视频，抽出音轨做真人感角色口播。剪映朗读太人机、要东北大哥/大娘这类角色音、或想复用豆包工作式配音时使用。
---

# 豆包 Seedance 角色配音口播

做「有真人感 / 方言 / 情绪 / 角色扮演」的口播配音：不选音色念稿，而是**写人设 + 台词让模型演**（和豆包工作那条「东北小猫」短片同源）。

原理与模型背景见 `references/how-it-works.md`；提示词模板与实测样例见 `references/prompt-templates.md`。

## 什么时候用

- 剪映「按音色朗读」/ edge-tts 念稿太人机、太广告，需要「像人说话」的角色口播（东北大哥、大娘、奶奶、摊主、南方小猫…）。
- 想复刻豆包工作式短片的声音：多角色对白、方言口音、带情绪语气。
- 只需要声音（音轨），不需要它的画面（画面带「豆包 AI 生成」水印，用我们自己的素材）。

## 前置条件

- 用户 Chrome（extension 环境）已登录豆包网页版 `https://www.doubao.com/chat/`。
- 浏览器自动化 CLI（示例用 `cxb browser` 命令格式：open / js / click-at / press 等）、`ffmpeg`/`ffprobe`、`python`。
- 可选：`watch` 技能（whisperx）做转写校验。

## 流程

### 1. 写提示词

按模板写「场景 + 人设（年龄/身份/服装/口音/情绪/语速）+ 台词原文 + 镜头质感」，见 `references/prompt-templates.md`。
要点：台词用中文数字写法（「一百九十八元」），口语化、带语气词；口音/情绪/语速必须明说（如「浓重东北口音、语速快、热情豪爽」）。

### 2. 一键生成（自动化）

```bash
python <skill>/scripts/doubao_gen.py --prompt-file prompt.txt --out out/clip.mp4
```

脚本做的事（都是 `cxb browser` 驱动用户 Chrome）：

1. `open https://www.doubao.com/chat/ --in extension` 拿 tab_id；等页面文本就绪。
2. 点输入区「视频生成」技能（若没带上）；模型为 Seedance 2.0 Mini / 自动·10s（9:16 竖屏 720p，免费）。
3. 用 **`\uXXXX` 转义的 JS** 把提示词写进 `.ProseMirror` 输入框（`execCommand('insertText')`）→ `press Enter` 发送。
4. 等「是否按以上参数开始生成视频？」确认卡 → 在输入框发 **「开始生成」**（卡片上没有可点按钮，只能回这句话）。
5. 轮询「你的视频已生成」→ JS 点视频卡片（点播放后 DOM 才有 `<video>`）→ 读 `video.currentSrc`（douyinvod CDN）→ 带 Referer 下载 mp4。
6. `ffmpeg` 抽出 48k 立体声 wav 到 `<out>.wav`。

### 3. 转写校验（强烈建议）

```bash
python <watch-skill>/scripts/watch.py out/clip.mp4 --detail transcript
```

核对台词是否对上。有口音时同音字偏差正常（实测：专有名词会被转写成同音字）。台词没读全或读错 → 拆短提示词重生成。

### 4. 对齐 + 进渲染管线

把抽出的 wav 当口播用（画面仍用我们自己的素材/电影感层）：

```bash
python <skill>/scripts/align_timings.py --wav out/clip.wav --lines lines.json --out-dir work/voice
```

- `lines.json`：`[{"display": "字幕显示文本", "spoken": "口播文本（用于字数比例，可省略=用 display）"}, ...]`
- 输出 `work/voice/voice.wav`（48k 立体声 + 尾部 0.6s 静音）和 `work/voice/timings.json`（`total` + 每句 `start/end/display`），与常见逐帧渲染器的输入格式一致（`voice.wav` + `timings.json`）。

## 坑（都踩过）

- **中文不要走 CLI `--value`**：Git Bash 下会 GBK 乱码。用 `\uXXXX` 转义的 JS + `document.execCommand('insertText', false, ...)` 写入；回读 `document.body.innerText` 校验。
- **确认卡要回「开始生成」**：卡片上没按钮；发提示词后必须等确认卡出现、再发「开始生成」，否则一直不动。
- **生成完先点视频卡片**：不点播放 DOM 里没有 `<video>`；点完读 `video.currentSrc` 下载（`curl -e https://www.doubao.com/`）。
- **别对豆包/抖音 tab 调 `cxb browser screenshot`**：这类重 SPA 会挂住 60s+ 并阻塞后续 JS。只用 `cxb browser js` 读 `document.body.innerText`。
- **聊天区是滚动容器**（`scrollHeight > clientHeight`）：确认卡/结果可能在折叠区，必要时 `scrollTop = scrollHeight`。
- **10 秒/条**：豆包网页版视频生成一条最长 10s；30s 成片要拆 2–3 段生成（或只取需要的句子）。
- **音轨是混音**：对白 + 音效/配乐混在一起，不是干净干声；需要纯口播/克隆音色时用 Seed Audio 1.5 / Seed TTS 3.0（火山方舟 API 或即梦，需开通/登录）。
- **画面水印**：「豆包 AI 生成」，所以只取音轨，画面走自己的素材/渲染。
- **豆包网页版「视频生成」是 Seedance 2.0 Mini**（免费额度）；更长的整条短片/多角色对白是豆包工作桌面端（Agent 编排 Seedance/Seedream/Seed Audio），要整片才用它。
- 豆包/抖音视频抓取不要用 yt-dlp（403 需 cookie，Chrome cookie 库被锁）→ 一律浏览器 JS 读 `video.currentSrc` 再下载。
- **聊天页只保留最近 ~2 条消息（虚拟化）**：`你的视频已生成` 出现次数 +1 的计数法会失效（旧消息被挤掉，计数不涨）。改成：取 `document.body.innerText` 里**最后出现 probe 之后的片段**判断——probe 选台词里一段连续纯中文（8 字左右，别带 APP/数字/标点），片段里有「你的视频已生成」= 完成、有「开始生成视频」= 确认卡出现。
- **别同时开两个豆包标签并发生成**：实测一个标签在生成中崩掉/被关（Tab not found）。串行跑。
- **点卡片播放要真实点击 + 视口内**：卡片可能在视口外（rect.top < 0），JS `b.click()` 不生效。先 `b.scrollIntoView({block:'center'})`，取卡片里 `[class*=play-icon]` 的 rect 中心，用 `cxb browser click-at <x> <y> --tab <tab>`（注意语法是位置参数，不是 `--x/--y`）。点完 DOM 会出现多个 `<video>`（旧段的也在）→ 逐个下载按 md5 去重，取没见过的那个。
- **生成结果会加词/漏词/重复**（实测：多送一句口头禅、句尾重复半个词、漏掉一个关键词）→ 每段都转写核对；句尾重复可截掉（只取前 N 秒）；漏关键词就在引号后台词外加表演提示重生成（如「台词里的关键词要咬字清楚、加重语气」）；多送的语气词/顺口溜语义无碍可保留（更真人）。
- **多条拼装（30s 成片）**：每段 10s 里有效语音只有 4–9s。用 20ms 窗 RMS 找语音区间（底噪 0.01–0.03，语音 0.1–0.5）→ 段内停顿压到 ≤0.35s、段间 0.30s、头 0.10s / 尾 0.60s；两句一段的按字数比例找最近停顿切分（不规则时手动指定）。Seedance 语速比 TTS+30% 慢（~0.2–0.27s/字 vs ~0.16s/字）→ 拼完超目标时长用 `ffmpeg atempo`（如 1.3x，不改音高）整条变速，timings 同步除以系数。
- 参考实现：完整流程 = 提示词（人设+台词）→ `doubao_gen.py` 生成 → 转写校验 → `align_timings.py` 对齐 → 多段拼装（20ms 窗 RMS 找语音区间，段内停顿 ≤0.35s、段间 0.30s、头 0.10s / 尾 0.60s；两句一段按字数比例找最近停顿切分；整条超 30s 用 `ffmpeg atempo` 变速、timings 同步除以系数）。
