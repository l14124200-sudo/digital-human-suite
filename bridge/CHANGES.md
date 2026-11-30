# CHANGES.md — 小雅抖音卖货版改动清单与交付说明

## 交付方式（2026-11-30 用户更新，以此为准）

- **不再**把改造推回用户 fork `l14124200-sudo/cyber-xiaoya-live` 的新分支
（原计划的 `douyin-shop` 分支方案作废）。
- 改为：由主对话**单独新建一个公开 GitHub 仓库**，把改造后的**全部代码**填进去。
- 仓库显示名（用户定）：**小雅数字人**
- ⚠ **slug 只能用英文/拼音**：GitHub 仓库名不支持中文，“小雅数字人”只能做显示名/仓库描述，
实际仓库地址建议用 slug：**`xiaoya-digital-human`**
（备选：`xiaoya-douyin-live`、`cyber-xiaoya-shop`）。
最终地址形如 `github.com/l14124200-sudo/xiaoya-digital-human`，创建时由用户确认这个 slug。
- 本稿阶段**没有**创建仓库、没有推送、没有对 GitHub 做任何写操作；
仓库里所有改造稿目前只存在于本地 `~/workspace/xiaoya-douyin/`。

---

## 改了哪些文件（改造稿 → 新仓库对应路径）

| 本地改造稿 | 新仓库路径 | 改了什么 | 为什么 |
|---|---|---|---|
| `personas/xiaoya.json` | `personas/xiaoya.json` | 整份重写。按 src/personas.py 的正式结构写（id/name/tagline/voice/avatar_note/**system_prompt**/updated）；身份改为抖音卖货主播；新增占位段、卖货答疑口径和合规铁律 | 原版是娱乐陪聊人设且用的是 `prompt` 字段，与 personas.py 读取的 `system_prompt` 不一致、很可能根本没生效（详见 AUDIT.md）；原版“不解释自己是 AI”违反抖音真人驱动+AI 标识要求，必须反转 |
| `config.example.json` | `config.example.json` | ①补上原模板缺失的 `llm.persona: "xiaoya"`；②`llm.system_prompt` 同步改卖货版作兜底；③`gift_vip.enabled`、`gift_batch.enabled` 改 false，gift_vip 模板换成产品展示动作；④新增 `session.idle_chat_seconds: 0` 关空闲搭话；⑤`danmaku.speech_block_words` 增加广告法敏感词（全网最低/最低价/第一名/国家级/百分百/包治/根治等）；⑥`tts.song_dirs/song_files` 保持空。所有密钥字段保留原占位符，一字未填真实值 | 让卖货人设真正生效；关掉会抢讲解节奏的娱乐模块；空闲话题池写死在 engine 代码里是聊歌方向，只能靠配置整体关掉；敏感词从“说出口”一侧再堵一层 |
| `product-template.json` | `product-template.json`（新增文件，放仓库根目录） | 新增产品信息模板：品名/一句话定位、直播价/日常价/优惠、3 个卖点及证据、规格、库存与发货、售后、FAQ、直播演示计划、本品类禁用词，并写明填写纪律 | 用户产品尚未确定，卖货内容全部模板化；填好后粘进人设段并生成口播稿。把“不编价格、不编功效”变成流程而不是靠自觉 |
| `KOUBO-卖货话术.md` | 建议放仓库根目录或 `docs/` | 新增：基于 src/koubo.py 切分/合成/连播机制的卖货循环话术（开场→痛点→讲解→价格锚点→售后→答疑预埋→促单→回环），全占位符，附场控操作要点 | koubo 代码本身不用改，缺的是卖货稿结构；这份就是可直接贴进工作台的稿 |
| `AUDIT.md` | 建议放仓库根目录或 `docs/` | 新增：逐文件通读结论、娱乐模块处置表、风险汇总 | 让接手的人（包括用户自己）知道每处改动的依据和没改代码的原因 |
| `CHANGES.md`（本文件） | 仓库根目录 | 新增交付说明 | 记录来源、授权、禁入清单和待办，避免新仓库被误认成原创或混入密钥 |

**没有改任何.py 源码**：engine.py / llm.py / koubo.py / dm_router.py / config.py / personas.py
全部原样保留。卖货化靠的是人设、配置开关和话术稿三层——这是通读后的结论：
现有代码的开关足够关掉娱乐模块，硬改源码反而会破坏它调好的分句、打断和弹幕过滤逻辑。
唯一建议后续按产品再做的代码外工作：逐条排查 `tools/dm-aliases.json`、`tools/dm-filter.json`
的动作触发词与产品名的冲突（需等产品确定）。

---

## 新仓库要装什么：全量复制，不是只放改动文件

新仓库必须包含**原仓库的全部文件**（否则跑不起来），再用上表改造稿覆盖对应文件：

全量清单 = 原仓库 main 分支所有内容，包括但不限于：
`README.md`、`LICENSE`、`NOTICE`、`.gitattributes`、`.gitignore`、`.python-version`、
`requirements.txt`、`config.example.json`（被改造稿覆盖）、`assets/`、`audio/`、`data/`、
`personas/`（xiaoya.json 被改造稿覆盖，xiaoxi.json 等其他人设原样保留）、
`refs/`、`src/`（全部源码，含 tts/、vidu/ 子包）、`stage/`、`tools/`、
`start-component-stack.ps1`、`启动-组件版DEV.cmd`、`启动-组件版全链路.cmd`。

**全量复制时的注意事项**：
1. **以用户的 fork 为准复制，不要重新拉上游**：fork 是用户已确认的快照版本，
上游可能已有新提交，混版本会引入没审过的变化。
2. **覆盖顺序**：先全量复制原文件，最后覆盖本稿的 personas/xiaoya.json 和 config.example.json，
并新增 product-template.json、AUDIT.md、KOUBO-卖货话术.md、CHANGES.md，防止改造稿被原版冲掉。
3. **复制的是 GitHub 上的仓库文件，不是用户电脑上的运行目录**：本机部署目录里会有
config.json、key.txt、koubo/ 运行数据、下载的模型和音频缓存——那些**都不属于仓库内容**
（见下方禁入清单），绝不能从本机目录打包上传。
4. 二进制/资源目录（assets、audio、refs）要原样带齐，漏文件会让舞台页和启动链路报错；
复制后按 README 的自检步骤在本地跑一遍再对外宣称可用。
5. `.gitignore` 原样保留——它已经把 config.json 等排除在外，是防密钥误传的最后一道闸，
不要删改。
6. 配套仓库 cyber-xiaoya-danmaku（弹幕采集器）**不在**本仓库内，新仓库 README/说明里
要注明弹幕功能需另行安装它，不要把它的代码并进来冒充本仓库功能。

---

## AGPL-3.0 合规（硬性要求）

本项目基于开源项目二次改造，许可证是 **AGPL-3.0**，新公开仓库必须：

1. **原样保留 `LICENSE`**（AGPL-3.0 全文，34KB 那个文件），一字不改、不删除、不换成其他协议。
2. **原样保留 `NOTICE`** 文件。
3. **保留原作者署名与官方来源说明**：原 README 顶部的作者信息
（作者：天工开帧，抖音/B站/YouTube 同名）、“本项目永久免费开源、唯一官方来源
https://github.com/cyber-xiaoya/cyber-xiaoya-live”等声明**不得删除、不得改写成自己原创**。
4. 新仓库的仓库描述和 README 改造说明里必须标注：
**“基于 cyber-xiaoya-live（作者：天工开帧）二次改造 · 抖音卖货版”**，
并附上游仓库链接。改造稿（AUDIT/CHANGES/话术）里也已按此口径表述。
5. AGPL-3.0 意味着：改造版公开提供使用/分发时，源码必须同样以 AGPL-3.0 公开——
这正是本次用**公开**仓库交付的原因；不要后续转私有商用分发而不提供源码。
6. 原项目声明“任何付费售卖、代下载、代部署均未经授权”——新仓库不得用于付费售卖这套代码本身。

---

## 绝不能进新仓库的东西（禁入清单）

新仓库是**公开**的，进了就等于发给全世界，且 Git 历史里删不干净。以下一律禁止：

| 禁入项 | 说明 |
|---|---|
| `config.json`（填好后的） | 含 Vidu API Key 明文、avatar_id、RTC app_key/secret_key（src/config.py 是明文存储） |
| `key.txt` 及任何存 LLM Key 的文件 | DeepSeek Key 明文文件，config 里 `llm.key_file` 指向它 |
| 任何 API Key / 密钥 / 令牌 | 包括 Vidu `vda_` 开头的 key、DeepSeek key、ARTC/TRTC 密钥、环境变量导出文件、.env |
| 用户个人形象素材 | 数字人形象照片/视频、Vidu 形象源文件——只放形象 ID 的**占位符**，ID 本身也建议不写进公开仓库 |
| 用户个人音色素材 | 克隆音色样本、voices 目录里的本人录音、koubo 合成的含真实信息的音频 |
| 运行数据 | koubo/project.json 里的真实产品稿（如含未公开价格策略）、日志、录播文件、模型文件（约 10GB 的 OmniVoice 模型更不属于仓库） |

新仓库里与配置有关的**只能有 `config.example.json` 占位模板**（本稿版本，所有密钥位都是
`<在这里填...>` 占位符）。推送前必须按本清单逐项核对一遍文件列表再提交。

---

## 需要用户批准的步骤清单（创建与推送是两步，分开批）

以下每一步都由主对话发起、用户在 GitHub/批准卡上确认后才执行，本稿未执行任何一步：

**第一步：创建仓库（需用户批准）**
1. 用户确认仓库 slug（建议 `xiaoya-digital-human`）和可见性（公开）。
2. 主对话发起创建仓库的授权请求 → 用户在批准卡/GitHub 页面上确认。
3. 创建完成、拿到新仓库地址后回报用户。

**第二步：填充与推送（需用户再次批准，与第一步分开）**
4. 主对话备齐待推送文件：原仓库全量文件 + 本稿覆盖/新增文件，
并按禁入清单核对（无 config.json、无 key.txt、无个人素材）。
5. 主对话展示最终文件清单 → 用户确认。
6. 用户在推送的批准卡上确认后，才执行推送（GitHub 写操作逐次批准，不预授权批量推）。
7. 推送后回报：新仓库链接、实际提交的文件数、覆盖了哪几个改造文件。

**用户本人必须做的仅剩事项（任何人都替代不了）**
- 在自己电脑上把新仓库代码拉下来部署：Windows + NVIDIA 环境、WSL2 + OmniVoice、ffmpeg、Python 3.12（按原 README，约 1 小时）。
- 注册 Vidu、充值、创建**自己的**数字人形象拿到 avatar_id；生成 Vidu API Key。
- 注册 DeepSeek 拿到 API Key，存成本机 key.txt。
- 把 Key 和 avatar_id 填进**本机**的 config.json（从 config.example.json 复制），**不要回传、不要发到聊天里**。
- 准备并录制自己的克隆音色素材，放本机 voices 目录。
- 另行安装配套弹幕采集器 cyber-xiaoya-danmaku 并接抖音直播间。
- 抖音侧：账号实名、数字人直播的真人驱动安排、直播间全程 AI 生成标识、
小店商品上架与购物车挂载——都需账号本人操作。
- 填 `product-template.json`：真实产品名、价格、卖点、发货售后（产品未定，本稿全是占位符），
填好后把核心字段粘进人设段、按 KOUBO-卖货话术.md 生成第一份口播稿。
