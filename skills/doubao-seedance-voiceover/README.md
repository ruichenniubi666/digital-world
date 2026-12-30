# doubao-seedance-voiceover · 豆包 Seedance 角色配音

用豆包网页版「视频生成」（Seedance）按 **人设 + 口音 + 情绪 + 台词** 生成带对白的视频，再抽出音轨，当作「真人感」口播用（画面仍用你自己的素材）。

**为什么这么做**：选一个音色让 TTS 念稿，很容易「人机感 / 广告腔」；把台词写成剧本、让人设（年龄、身份、口音、脾气）带着情绪去「演」，出来的声音更像真人在说话。

## 流程（4 步）

1. **写提示词** —— 场景 + 人设（年龄 / 身份 / 服装 / 口音 / 情绪 / 语速）+ 台词 + 镜头质感；台词用中文数字（「一百九十八元」）、像人话。一条 10 秒约 40–55 字。模板见 `references/prompt-templates.md`。
2. **生成** —— `python scripts/doubao_gen.py --prompt-file 提示词.txt --out 片段.mp4`，脚本用浏览器自动化在豆包里点「视频生成」、发提示词、确认「开始生成」、等结果、下载 mp4 并抽 48k wav。
3. **转写校验** —— 模型可能加词 / 漏词 / 句尾重复，每段都核对；有口音时同音字偏差正常。
4. **对齐进片子** —— `python scripts/align_timings.py --wav 片段.wav --lines lines.json --out-dir work/voice`，产出 `voice.wav`（48k + 尾部 0.6s 静音）和 `timings.json`（每句 start/end/display）。一条 30 秒视频通常要生成 2–4 段再拼装（多段拼装、变速的参数见 `SKILL.md` 末尾）。

## 限制

- 豆包网页版「视频生成」：每条最长 10 秒、9:16 竖屏 720p、有免费额度（7 天滚动）。
- 音轨是对白 + 音效/配乐的混音，不是干声；需要纯干声可以换 Seed Audio 等付费接口。
- 画面带「豆包 AI 生成」水印 —— 所以只取声音，画面走自己的素材/渲染。

## 目录

| 路径 | 内容 |
|---|---|
| `SKILL.md` | 完整使用说明：前置条件、流程、踩过的坑、多段拼装参数 |
| `references/how-it-works.md` | 原理：这类「很真实」的声音是怎么来的、背后模型与可用入口 |
| `references/prompt-templates.md` | 提示词模板 + 实测样例（东北大哥 / 东北大娘 / 南方小猫…） |
| `scripts/doubao_gen.py` | 一条命令自动生成一段口播音频（浏览器自动化，需要 Chrome 已登录豆包网页版） |
| `scripts/align_timings.py` | 把音频与字幕文本对齐成 voice.wav + 句级时间轴 |

> 个人实践记录（2026-12），与豆包 / 字节跳动官方无关；脚本里的浏览器自动化命令按 `cxb browser` 的命令格式写（open / js / click-at / press），换成你自己的浏览器自动化工具也可以。
