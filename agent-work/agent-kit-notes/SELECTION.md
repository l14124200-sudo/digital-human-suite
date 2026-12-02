# Agent 装备选型报告：从 @zaihexx 帖子二的 8 个仓库挑 3 个

- 日期：2026-12-01
- 执行者：大象工作者（带全量上下文评审）
- 选型依据：逐个查阅 8 个仓库的 GitHub 页面/README；入选 3 个已 `git clone --depth 1` 到 `~/workspace/agent-kit/repos/` 并实查 LICENSE 与依赖文件
- 我们的现状（判断基准）：Muse 当总指挥、经用户 Chrome 浏览器调度 Grok（已通）/Codex/Gemini（待上线）；产品侧 LLM 只用 DeepSeek（用户已拍板，豆包等不接）；套件为 Python（bridge/middleware/collector），部署 Windows+WSL；收费系统已落地并通过 31 条自测断言

## 结论：入选 3 个

| # | 仓库 | 一句话定位 |
|---|------|-----------|
| 1 | addyosmani/agent-skills | 给所有干活的 Agent 立工程规矩 |
| 2 | google/elephant-goldfish-model | 把「带上下文的方案者 + 无上下文的挑刺者」双角色评审变成标准流程 |
| 3 | ChromeDevTools/chrome-devtools-mcp | 让 Agent 自己进 Chrome 看控制台/网络/截图，调试网页端 |

---

## 入选 1：addyosmani/agent-skills

- **解决我们的什么具体问题**：我们的干活模式是「Muse 派活、外援（Codex 写代码、Gemini 做研究）执行」。外援每次进仓库都是生面孔，没有统一的工程规范：怎么写代码、怎么做评审、怎么测试、怎么拆任务，全凭各自默认习惯，产出质量不稳定，总指挥验收成本高。这个仓库是 26 个生产级工程技能（实查 `skills/` 目录：`code-review-and-quality`、`test-driven-development`、`spec-driven-development`、`planning-and-task-breakdown`、`debugging-and-error-recovery`、`security-and-hardening`、`ci-cd-and-automation` 等）+ 10 个生命周期命令（/spec、/plan、/build、/test、/review、/ship），正好给派活体系立一套共同规矩：派 Codex 写收费系统新功能时先 /spec 再 /plan，交活前过 /review 五轴评审。
- **为什么是它不是别的**：候选里只有它是「纯规范层」——不绑任何模型厂商、不要求换框架，技能就是 Markdown 文件，和我们已有的 Muse 技能体系（`/opt/muse/skills` 的 SKILL.md 形态）天然同构，可直接摘编进 `~/workspace/custom-skills/`。stitch-skills 也是技能形态但绑死 Google Stitch 的 UI 设计场景（见落选理由），不解决我们的代码质量问题。
- **落地成本**：极低。零运行时、零依赖、零 API Key；用官方 skills CLI（`npx skills add addyosmani/agent-skills`）或手工拷贝技能文件夹即可；需要 Node.js 仅用于安装器本身，拷文件则连 Node 都不需要。后续成本是「挑选+本地化」：26 个技能不必全装，先摘 code-review-and-quality、test-driven-development、planning-and-task-breakdown、debugging-and-error-recovery 四个改成中文语境即可。
- **许可证**：MIT（实查 LICENSE：Copyright (c) 2025 Addy Osmani）。商用无限制，改编/再分发只需保留版权声明。对我们最友好的一档。

## 入选 2：google/elephant-goldfish-model（EGM）

- **解决我们的什么具体问题**：我们已经在用「大象（带全量上下文出方案）+ 金鱼（无上下文挑刺）」的调度格局（本次选型+评审就是按这个模式派的活），但目前全靠总指挥临场组织，没有固定流程、评审清单和产物格式。EGM 把这套模式做成了正式插件：Elephant 持项目上下文起草规格，Goldfish 在**全新子代理上下文**里只看文档和源码找未言明假设与盲点，配套技能有 brainstorm / draft / review（五阶段评审）/ review-loop / drift-report（文档与代码漂移检查）/ bootstrap / lite。本次收费系统评审就是它的第一个真实用例（见 `REVIEW-ELEPHANT.md`）；后续每次给客户套件加功能、改计费，都可以走同一条评审流水线，而不是每次从零组织。
- **为什么是它不是别的**：A2A 和 adk-python 解决的是「Agent 之间怎么通信/怎么编排」，是基础设施层；我们当前的瓶颈不是通信协议，而是**评审纪律**——收费系统这种碰钱的代码，最怕的是写的人自己觉得没问题。EGM 是 8 个里唯一直接对着「方案质量与盲点」去的，且官方同时提供 Claude Code、Codex、Antigravity、Copilot 的插件形态（实查仓库含 `.claude-plugin`、`.codex-plugin`、`.gemini` 适配目录），和我们「一个总指挥+多个外援」的编制严丝合缝。
- **落地成本**：低。本体是插件+技能+提示词，无服务端要部署；其 `pyproject.toml` 只有开发期依赖组（ruff、pytest、pyyaml，属 dependency-groups，不构成运行时依赖）。使用前提是宿主 Agent 能创建全新上下文的子代理——Muse 的 subagent 机制满足。注意 README 明示：宿主不能创建 fresh subagent 时 EGM 会停止评审（这是特性不是 bug）。无需任何 API Key（用宿主 Agent 自己的模型额度）。
- **许可证**：Apache License 2.0（实查 LICENSE 及 GitHub 仓库页标注）。商用无限制，含专利授权条款。README 注明「This is not an officially supported Google product」——可用，但别指望官方支持 SLA。

## 入选 3：ChromeDevTools/chrome-devtools-mcp

- **解决我们的什么具体问题**：我们的运维面高度依赖浏览器：数字人舞台页（stage）在浏览器里跑、客户用量 dashboard 是本地网页、Vidu 控制台查 `billed_seconds` 和余额、抖音直播伴侣的网页源捕获，全在 Chrome 里。现在 Agent 调试网页只能靠人转述或截图猜。chrome-devtools-mcp 是 Chrome DevTools 官方的 MCP 服务器，让编程 Agent 直接控制和检查一个活的 Chrome：读控制台报错（带源码映射堆栈）、看网络请求、截图、录性能 trace、自动等待的 Puppeteer 自动化。它自带的 `cookie-debugging` 技能还正对我们的痛点——弹幕采集器靠抖音登录 Cookie 工作，Cookie 失效排查是部署日高频问题。等 Codex 上线后，它在用户仓库里写前端/调试舞台页时就能自己进 Chrome 验证，而不是改完盲交。
- **为什么是它不是别的**：8 个里唯一补「浏览器实操」这一块的，而浏览器恰是我们的主战场（调度外援走 Chrome、产品舞台在 Chrome、平台控制台在 Chrome）。EGM 管评审纪律、agent-skills 管工程规范，都不碰浏览器运行时；三者正好不重叠。
- **落地成本**：中低。需要 Node.js LTS（package.json engines：`^20.19.0 || ^22.12.0 || >=23`）+ 当前稳定版 Chrome + npm；接入方式是给 MCP 客户端加一段配置（`npx -y chrome-devtools-mcp@latest`），无需 API Key。两个注意点：① 默认开启 Google 使用统计与更新检查，商用部署时应加 `--no-usage-statistics` 并视情况设 `CHROME_DEVTOOLS_MCP_NO_UPDATE_CHECKS`；② 官方声明它会把浏览器实例内容暴露给 MCP 客户端——只能接在我们自己的调试环境，不要对着存有客户密钥/支付页面的浏览器配置乱开。
- **许可证**：Apache License 2.0（实查 LICENSE 及仓库页标注，59,970 Star、66 个 release，Chrome DevTools 官方组织维护）。商用无限制。

---

## 落选 5 个（各一句话）

| 仓库 | 落选理由 |
|------|---------|
| google-gemini/cookbook | 全是 Gemini API 的示例教程，而我们产品侧 LLM 已拍板只用 DeepSeek、Gemini 只走浏览器订阅调度，用不上它的 API 代码。 |
| google-labs-code/stitch-skills | 技能全部绑 Google Stitch 这个 UI 设计工具和它的 MCP 服务，我们没有 Stitch 工作流，dashboard 只是功能型页面，为它引入一整套设计管线不值。 |
| google-gemini/gemini-cli | 它本身就是一个终端 Agent，和 Muse 总指挥角色重叠；且其 README 已声明免费层迁往 Antigravity、现定位企业版 Code Assist，我们的 Gemini 路线是浏览器订阅，认证体系对不上。 |
| a2aproject/A2A | 是 Agent 间通信的协议规范（Linux 基金会托管），解决「不同服务器上的 Agent 互操作」，而我们的调度是总指挥经浏览器派活、没有自建 Agent 服务端要互联，现在引入等于先修路再找车；等将来 Codex/Gemini 走 API 直连、自建中间层需要对外暴露 Agent 服务时再评估。 |
| google/adk-python | 是构建新 Agent 应用的全套框架（为 Gemini 优化、依赖树重），引入它意味着把我们已跑通的手写中间层和调度体系推倒重来，收益不抵迁移成本；真要自建编排时可再议。 |

## 依赖与许可证汇总（入选 3 个，实查结论）

| 仓库 | 许可证 | 商用限制 | 运行时依赖 | 需要的 Key/账号 |
|------|--------|---------|-----------|----------------|
| agent-skills | MIT | 无（保留版权声明即可） | 无（纯 Markdown 技能）；安装器可选 Node.js | 无 |
| elephant-goldfish-model | Apache-2.0 | 无 | 无服务端；开发依赖仅 ruff/pytest/pyyaml（dependency-groups） | 无（用宿主 Agent 额度）；宿主须支持 fresh 子代理上下文 |
| chrome-devtools-mcp | Apache-2.0 | 无 | Node.js LTS（^20.19 / ^22.12 / ≥23）+ Chrome 稳定版 + npm | 无；建议关默认统计上报 |

三者许可证均为宽松型（MIT / Apache-2.0），**不限制商用、不限制向客户收费提供服务**，和我们之前踩过的 Duix 社区许可证（商用须书面授权）有本质区别，可以放心纳入自有装备。
