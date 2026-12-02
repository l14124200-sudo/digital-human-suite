# 入库批次笔记 — 2026-12-02 晚间（Scrapling + last30days-skill）

用户当晚连发的一批链接中的两件新品（其余为已入库的重复项：muse-skills、ScrapeCreators 技能包、Concat、女娲；另两件 kgmkm/muse-grokx-search 查无此仓库、win4r/MuseAI-Skills 为他人运行环境转储，均已按既定处置处理，不在本批内）。本批两件均已全量读完并按规矩处置如下。

---

## 1. D4Vinci/Scrapling — 抓数据神器（只存档，未安装未运行）

- **来源**：https://github.com/D4Vinci/Scrapling（用户原话「动态网页照样抓，可以自动拦截，贼好用」）
- **许可**：BSD 3-Clause（LICENSE 原文核实，Copyright 2024 Karim Shoair）— 可商用，保留版权声明即可。
- **存放位置**：源码全量存档 `~/workspace/agent-kit/repos/Scrapling/`（codeload tarball 解压，约 12M）。
- **用途**：Python 网页抓取框架，一个库打通「抓取 → 解析 → 爬取 → 导出」全流程。
- **核心能力**：
  - 三种 Fetcher：`Fetcher`（高速 HTTP，可模拟浏览器 TLS 指纹/请求头、HTTP/3）；`DynamicFetcher` / `StealthyFetcher`（Playwright Chromium/Chrome 全浏览器自动化、JS 渲染、页面交互、后台 API 捕获）。
  - 反爬绕过：StealthyFetcher 指纹伪装 + 自动过 Cloudflare Turnstile/Interstitial（`solve_cloudflare=True`）；会话持久化、代理轮换、自动重试、AutoThrottle。
  - **自适应解析（招牌功能）**：元素定位可保存特征，网站改版后按相似度自动重新定位元素（adaptive element tracking + similar-element matching），比 AutoScraper 快约 5.5 倍（其自测）；CSS/XPath/文本/正则选择器，整页转干净 Markdown。
  - Spider 爬虫框架：并发、暂停/恢复、流式输出，导出 JSON/JSONL/CSV/XML；自带 CLI、交互 shell、MCP server 和 Agent Skill（仓库内 `agent-skill/` 有 Scrapling-Skill，本次按指令未装）。
- **依赖与安装方式（仅记录，未执行）**：Python ≥3.10；`pip install scrapling` 只装解析引擎（核心依赖仅 lxml/cssselect/orjson/tld/w3lib）；抓取器要 `pip install "scrapling[fetchers]"` 再 `scrapling install` 下载浏览器及指纹依赖；另有 `[shell]`、`[ai]`（MCP）、`[rag]` 可选档；官方 Docker 镜像 pyd4vinci/scrapling。
- **与我们业务的相关点**：
  - 数字人竞品调研：抓竞品官网/定价页/榜单页做结构化留档，改版后自适应定位能降低维护成本。
  - 热点抓取：新闻、热榜、活动页的动态渲染内容（普通 requests 抓不到的那种）可直接取。
  - 社媒数据补充：ScrapeCreators API 的 Key 未注册期间，公开网页层面的数据（网页版帖子、评论、YouTube 页等）可用它补位，与浏览器线互为备份。
- **硬约束**：本批只存档学习，**未安装、未运行**；日后真启用需单独装浏览器依赖（体积大），且抓取须守目标站规则与频率，别拿它去碰登录态和高频批量抓取。

## 2. mvanhorn/last30days-skill — 近30天全网调研技能（已安装）

- **来源**：https://github.com/mvanhorn/last30days-skill（作者 Matt Van Horn；用户原话「最近30天 Reddit、X、YouTube 和新闻网站的讨论全扒」）。本次存档版本 SKILL.md 标注 v4.8.1。
- **许可**：MIT（LICENSE 原文核实）— 可商用。
- **存放位置**：原仓库全量存档 `~/workspace/agent-kit/repos/last30days-skill/`（约 19M，含插件清单、Go MCP、Rust CLI 等，本次均未装）；**技能本体已装入** `~/workspace/custom-skills/last30days-skill/`（SKILL.md + references/ 17 篇 + scripts/ 引擎，共 200 个文件），补了 skill.yaml（include_in_prompt: false），并在装入的 SKILL.md 末尾加了「本地应用说明」。
- **用途**：给一个话题，自动跑遍近 30 天的 Reddit、X、YouTube、TikTok、Instagram、Hacker News、Polymarket 与新闻/web 搜索，产出带引用的调研简报；另有趋势发现（discovery)、竞品对比（--competitors)、招聘/专利信号、人物深挖等模式。引擎为 Python 脚本（scripts/last30days.py + lib/)，要求 Python 3.12+ 与 node，配置存 ~/.config/last30days/.env。
- **数据来源与凭据（逐项，已写进技能的本地应用说明）**：
  - **无 Key 地板（现在就能跑）**：Hacker News、Polymarket 免 Key 永远可用；YouTube 走本地 yt-dlp（需装该二进制、免 Key）；Reddit 公开帖直接抓；宿主 web 搜索补强。代价是 X/TikTok/Instagram 覆盖薄。
  - **SCRAPECREATORS_API_KEY（主 Key，用户尚未注册）**：TikTok/Instagram 正规搜索必需（否则降级 yt-dlp），兼 Reddit 补量、YouTube 评论/字幕回填；官方给 10,000 次免费额度、之后按量付费。**与已装的 ScrapeCreators 技能包共用同一把 Key**，注册一次两边解锁——这是目前唯一值得用户补办的凭据，注册付款由用户本人办，绝不在聊天里要 Key。
  - X 通道（任选其一、非必需）：X_BEARER_TOKEN（官方 X API)、XAI_API_KEY（xAI)、AUTH_TOKEN+CT0(X 网页 cookie)，或设置时明确同意读浏览器 cookie。
  - OPENAI_API_KEY：无 ScrapeCreators Key 时的旧版 Reddit 发现回退。
  - 可选增强（全非必需）：PERPLEXITY_API_KEY / BRAVE_API_KEY / PARALLEL_API_KEY / OPENROUTER_API_KEY（搜索与合成后端）、APIFY_API_TOKEN（Apify 后端，不启用 TikTok)、BSKY_HANDLE+BSKY_APP_PASSWORD、TRUTHSOCIAL_TOKEN、DEEPLINE_API_KEY（人物深挖、耗额度）、XIAOHONGSHU_API_BASE（自建小红书后端地址）。
- **分工区别（已写进本地应用说明）**：
  - 对 ScrapeCreators 13 技能：那边是单平台深挖工作流（评论挖掘、竞品拆解、广告库、达人筛选），按 API 次数计费；last30days 是跨平台近 30 天时效引擎，强在「最近全网在说什么」。先 last30days 发现，再用 ScrapeCreators 技能深挖单个平台。
  - 对 x_thread(x_post_fetch)：那边是给定 X 链接精确读单帖/串文/长文全文，免 Key；last30days 按关键词跨源发现帖子，发现后再用 x_thread 深读具体串文。
- **硬约束**：首次运行有 consent 门（读浏览器 cookie 前必须征得同意、ScrapeCreators 注册引导等），按 SKILL.md 的 setup 流程走，不得静默读 cookie；Key 只进 ~/.config/last30days/.env 或环境变量，不写进任何输出文件。

---

## 本批结论

- 两件均已按规矩入库：Scrapling 存档待用（BSD-3，启用前需单独安装评估）；last30days 已装成可调用技能（MIT)，无 Key 即可跑基础版。
- **需要用户补办的凭据只有一件**：ScrapeCreators API Key（尚未注册）——同时解锁 last30days 的 TikTok/Instagram/回填能力和已装的 ScrapeCreators 技能包。其余 Key 全部可选，不办不影响基础使用。
