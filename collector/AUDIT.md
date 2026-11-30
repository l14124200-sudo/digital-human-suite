# 弹幕采集器审计报告 — cyber-xiaoya/cyber-xiaoya-danmaku

- 审计对象：https://github.com/cyber-xiaoya/cyber-xiaoya-danmaku （已克隆到 ~/workspace/danmaku-collector/）
- 审计方式：纯静态文本阅读，未运行任何代码、未安装依赖
- 配套对照：小雅主仓库本地源码 ~/workspace/xiaoya-source/（src/bridge.py、tools/douyin_relay.py）
- 许可：AGPL-3.0（NOTICE 另声明：项目名/Logo 不在授权内、第三方采集工具 douyinLive.exe 版权归其作者）

## 1. 仓库结构与抖音腿实现

仓库是一个 **Python 多平台弹幕转发器**（不是抖音协议实现本身）：

| 文件 | 作用 |
|---|---|
| `reader.py`（1171 行） | 主程序：汇聚各平台事件，做昵称缩写、敏感词丢弃、去重、连击礼物合并、VIP 插队、节流，然后 POST 给数字人桥 |
| `douyin_client.py` | 抖音适配器：只连本地 douyinLive 服务，解析其 JSON 事件流并归一化 |
| `wsclient.py` | 零依赖 WebSocket 客户端（RFC6455，纯标准库实现） |
| `bilibili_client.py` / `youtube_client.py` / `wechat_client.py` | B站（官方弹幕 WS）/ YouTube（InnerTube 长轮询）/ 视频号（CDP 读浏览器面板） |
| `bin/config.example.yaml` | douyinLive 服务的配置模板（端口、Cookie） |
| `start.cmd` / `start-danmaku-stack.ps1` 等 | Windows 启动脚本（.cmd 为 GBK 编码） |

**抖音腿的真实构成（关键）**：抖音弹幕需要签名，本仓库**不含**抖音协议/签名代码。它依赖一个外部 Go 服务：

- 上游项目：`jwwsjlm/douyinLive`（Go，自带 ws + http），需自行下载 `douyinLive.exe` 放到 `bin/`，**仓库不附带此 exe**（README 明示：体积大、上游版权、无签名）
- douyinLive 默认监听 **1089** 端口：弹幕流 `ws://127.0.0.1:1089/ws/<房间号>`，状态接口 `http://127.0.0.1:1089/api/v1/rooms/<房间号>/status`
- `douyin_client.py` 会自动拉起该 exe（`ensure_service()`）、探活状态接口、订阅 ws；内置**断流自愈**：直播中 180 秒零事件自动 taskkill 重启采集服务（修「下播再开播后静默断流」）
- 启动命令：`python reader.py`（或双击 `启动-弹幕朗读全链路.cmd`）；先验证链路可用 `python reader.py --print-only`

**依赖**：Python 标准库为主（reader.py / douyin_client.py / wsclient.py 均为标准库 + 本地模块）；README 称第三方仅需 `requests` / `websockets`（仓库未附 requirements.txt，需手动 `pip install requests websockets`）。

## 2. Cookie 与外部连接审计

**Cookie 怎么拿**：
- 抖音 Cookie **只存在于 douyinLive 的 `bin/config.yaml`**（`cookie.douyin` 字段，或 `use_stored: true` 复用其存储），由用户在演示机本地填入；本仓库的 Python 代码**不接触**抖音 Cookie
- B站 Cookie 在 `config.json`（含 SESSDATA，等同登录凭证）；`config.json` 与 `bin/config.yaml` 均已被 .gitignore 排除，仓库内不含作者的任何 key/cookie/房间号（已核对示例文件全为占位）

**代码中出现的全部外部域名**（逐个核对，无遗漏）：

| 域名 | 用途 | 性质 |
|---|---|---|
| `127.0.0.1`（端口 1089/8795/8765/9877/9223） | 本地 douyinLive / 数字人桥 / 旧语音桥 / OmniVoice / 浏览器 CDP | 本地回环 |
| `api.bilibili.com`、`api.live.bilibili.com`、`live.bilibili.com`、`broadcastlv.chat.bilibili.com` | B站官方弹幕接口与弹幕 WS | 平台官方 |
| `www.youtube.com`、`studio.youtube.com`、`youtu.be` | YouTube InnerTube 直播聊天 | 平台官方 |
| `channels.weixin.qq.com` | 视频号助手页面（经本地 CDP 浏览器读取） | 平台官方 |

**结论：本仓库代码内未发现向任何可疑第三方地址外发数据的行为** — 无遥测、无 webhook、无内网穿透、无数据上报；出站连接只有各平台官方接口和本地回环。对 `telemetry|analytics|webhook|pastebin|穿透` 等关键词全文检索为零命中。

**但有一个审计盲区（重要）**：真正与抖音服务器通信、处理签名和 Cookie 的是闭源二进制 `douyinLive.exe`，它**不在本仓库内、本次未审计**。其风险须单独对待：只从上游官方仓库（jwwsjlm/douyinLive）获取、核对发布页校验信息、在演示机上先以小号/测试号运行观察，再上正式账号。

## 3. 与小雅本地桥的对接（已逐字段核对）

桥侧契约（~/workspace/xiaoya-source/src/bridge.py 的 `DanmakuBody`）：`POST http://127.0.0.1:8795/api/danmaku`，字段 `text / priority / answer_only / nick / content / platform / kind / gift_item / gift_num / gift_value / say_nick`。

两条对接路径，**格式都对得上，无需改代码**：

1. **主路径（本仓库 reader.py）**：`reader.py::_dh_say()` POST 的请求体为 `{text, priority}` + 非空的 `answer_only/nick/content/platform`，礼物事件带 `kind:"gift"` 及结构化礼物字段 — 与 DanmakuBody 逐字段吻合。桥返回 `{queued, depth, reason}`，reader 有对应的未连线提示逻辑。**只需改配置**：`config.json` 里填 `douyin.room_id`、`tts.output="dh"`、`tts.dh_url="http://127.0.0.1:8795"`。
2. **备用路径（主仓库 tools/douyin_relay.py）**：绕过 reader.py，直接订阅 douyinLive 的 ws，把 `WebcastChatMessage / WebcastGiftMessage` 等翻译成 `{nick, content, text, platform, kind, gift_*}` POST 到同一端点 — 同样吻合 DanmakuBody。代价是丢掉 reader 的过滤/模板/VIP/节流逻辑，仅作排障或极简部署用。

**装之前要改的配置项清单**（均为配置层，无代码改动）：
- `config.example.json` → 复制为 `config.json`：填抖音 `room_id`；把不用的平台关掉（示例里 `bilibili.enabled` 与 `wechat.enabled` 默认都是 true，抖音单平台演示必须置 false，否则会空转报错）
- `bin/config.example.yaml` → 复制为 `bin/config.yaml`：填演示机登录态的抖音 Cookie（用户本人在演示机操作，不经聊天传递）
- `bin/` 放入从上游获取的 `douyinLive.exe`

## 4. Windows 演示机部署前置条件与已知坑

**前置条件**：Windows 10/11；Python 3.10+（README 推荐 3.12，start.cmd 按 `py -3` 探测）；手动 `pip install requests websockets`（无 requirements.txt）；1089 与 8795 端口空闲；douyinLive.exe 需自行从上游下载放入 bin/。

**已知坑**：
- douyinLive.exe 未签名，Windows SmartScreen/杀软可能拦截，需手动放行（在演示机本地操作）
- 直播中长时间零事件是上游已知毛病，已有 180 秒静默自动重启兜底，但重启期间弹幕会丢
- 抖音 Cookie 会过期，失效表现为采集服务连不上/房间状态异常，需重新在演示机更新 config.yaml
- .cmd 启动脚本是 GBK 编码，在非中文系统区域设置下会乱码（仅显示问题，不影响运行）
- config.json / config.yaml 含账号凭证：不得进 Git、不得经聊天/网盘传递，只在演示机本地编辑

## 5. 维护风险点（签名/协议失效时改什么）

- **抖音签名/协议**：完全在上游 douyinLive（Go 二进制）内部，本仓库无对应文件。抖音改签名时，本仓库**改不了也无需改** — 应对动作是等上游发新版 douyinLive 并替换 bin/ 里的 exe；若上游停更，抖音腿即断，需另找采集服务（只要新服务的 ws JSON 格式与 douyinLive 一致，douyin_client.py 与 douyin_relay.py 都不用动）
- **本仓库侧可能要改的**：只有上游 JSON 事件结构变化时，才需改 `douyin_client.py` 的 `_handle()` 归一化映射（method 名/字段名）
- B站 wbi 签名在本仓库 `bilibili_client.py` + `docs-ref/wbi.md`（抖音演示用不上）

## 6. 审计结论

- **能不能装：能。** 本仓库代码干净、无可疑外发、与本地桥格式零改动对接，装它只是复制两个配置文件 + 放一个上游 exe + 填房间号。
- **装之前要改什么**：仅配置层 — config.json（房间号、关掉 B站/视频号、dh_url）、bin/config.yaml（演示机本地填抖音 Cookie）、bin/ 放 douyinLive.exe。
- **风险等级一句话**：本仓库本身低风险；整条抖音腿的风险等级为**中**，集中在未审计的上游闭源 douyinLive.exe 与非官方协议采集的账号风险（与此前报告结论一致，须合同披露 + 先用测试号验证）。
