# X 上热传的 AI 应用类开源项目 — 2026-12-01 搜寻报告

搜寻方式：Muse 指挥 Grok（Expert 模型）扫 X 近期帖子，取回 9 条；Muse 再逐个用 GitHub API / git 协议核验：**9 条全部真实存在**，星数与许可证如下（2026-12-01 核验）。
注：Grok 常规模型（Auto/Fast）本周额度已用完（12 月 3 日 6:22 重置），本单由 Expert 模型完成。

## 一、视频创作类（对咱们客户短视频支线最有用）

1. **MoneyPrinterTurbo** — 146.9K★，MIT，活跃
   https://github.com/harry0703/MoneyPrinterTurbo
   干什么：给一个主题/关键词，自动写脚本、配音、加字幕、配素材、合成高清短视频，一键出片。
   作用：短视频批量生产（带货种草、TikTok/Shorts），替代付费剪辑流程。

2. **HyperFrames**（HeyGen 开源） — 93.4K★，Apache-2.0，活跃
   https://github.com/heygen-com/hyperframes
   干什么：用 HTML/CSS/JS 写画面和动画，直接渲染成 MP4 的视频框架，自带给 Agent 用的 Skills。
   作用：程序化视频（产品演示、解说、知识视频），让 Agent 直接出片的工作室组件。

3. **autoclip** — 19.5K★，MIT，活跃
   https://github.com/zhouxiaoka/autoclip
   干什么：长视频自动剪成带字幕/封面的短视频片段，OpusClip 的开源替代，本地运行、带 MCP。
   作用：直播回放/长视频二次分发，一条长内容拆成多条短视频。

4. **chao-remotion** — 新仓库（作者今日刚开源）
   https://github.com/itwanger/chao-remotion
   干什么：一套用 Remotion 生成知识类/讲解类视频的 Skill。
   作用：知识视频自媒体生产；作者称用它在抖音跑出多条 10 万+ 播放（含单条 18.9 万）。

5. **local-montage** — 小众新项目
   https://github.com/sanky369/local-montage
   干什么：本地运行的 Agentic 视频流水线，串起 Claude/Codex、Blender、Manim、TTS 等从脚本到成片。
   作用：不依赖云的完整视频生产管线，理念参考为主。

## 二、智能体 / 调度类（对 Muse 的指挥体系有用）

6. **agency-agents** — 172.3K★，MIT
   https://github.com/msitarzewski/agency-agents
   干什么：140+ 专业角色 Agent 提示词库（CEO、律师、程序员、营销、增长等），带专业背景和任务框架。
   作用：给外援派活时套角色、多角色协同决策；是这批里星数最高的。

7. **last30days-skill** — 78.2K★，MIT，活跃
   https://github.com/mvanhorn/last30days-skill
   干什么：给 Agent 的调研 Skill，自动聚合最近 30 天 Reddit、X、YouTube、Hacker News、Polymarket 的讨论，生成带来源的综述。
   作用：竞品分析、热点追踪、报告撰写的前置调研 —— 和咱们「派 Grok 扫 X」是同一类活，可固化成标准调研流程（注：咱们仓库里已有 Polymarket 相关代码，与它的信息源重合）。

8. **Pipecat** — 老牌项目（Daily 团队）
   https://github.com/pipecat-ai/pipecat
   干什么：开源实时语音与多模态 Agent 框架，低延迟对话、可打断、语音识别/合成一体。
   作用：AI 客服、语音助手、直播互动的语音层 —— 与咱们数字人的语音链路、自建渲染终局路线相关，值得长期收藏研究。

## 三、办公自动化类

9. **OfficeCLI** — 33.7K★，Apache-2.0，活跃
   https://github.com/iOfficeAI/OfficeCLI
   干什么：让 AI Agent 通过命令行直接读写 .docx/.xlsx/.pptx（不用装 Office），支持 MCP 和渲染预览。
   作用：自动生成报表、PPT、合同草稿、数据整理 —— Muse 给用户做月结报表/客户材料时可直接用。

## Muse 的总评

- X 近期热传的 AI 应用开源明显偏向「视频创作 + Agent 技能」两条线；纯直播带货、纯客服、教育专用工具很少被单独推，电商多靠短视频工具间接覆盖（与 Grok 的观察一致）。
- 对咱们的优先级：**Pipecat**（语音层，关乎主线技术储备）> **MoneyPrinterTurbo / autoclip / chao-remotion**（客户短视频支线，随时能变现）> **last30days-skill / agency-agents / OfficeCLI**（强化我自己的调度与办公）> HyperFrames / local-montage（先收藏）。
- 许可证除 chao-remotion、local-montage 未核（新/小仓库）外均为 MIT 或 Apache-2.0，商用友好；真要引入哪个，先单独验一遍许可证和依赖再动手。
