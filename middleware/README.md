# 自研中间层 MVP（演示间方案 · 阶段 C / 步骤 11–13）

在小雅开源链路之外旁路运行的最小中间层，只做三件事：**客户配置隔离、场次用量台账、月结导出**。
不侵入 engine 主链路；全部用 Python 标准库实现，无第三方依赖（启动脚本拉起桥接时，
桥接本身仍按小雅原要求用 uvicorn 运行）。

依据：`~/workspace/demo-room/PLAN.md` 第 2.3 节与步骤 11–13。

## 目录规范

```
middleware/
├── README.md              本文件
├── SELFTEST.md            自测过程与结果
├── ledger.py              场次台账模块（步骤 12）
├── monthly_export.py      月结导出脚本（步骤 13）
├── launch_client.py       按客户切换配置并拉起桥接（步骤 11）
├── .gitignore             忽略 **/key.txt 等红线文件
├── bills/                 月结对账单输出（默认不入库）
└── clients/
    └── <客户ID>/
        ├── config.json    该客户的桥接配置（模板只放占位符；填真值后只存本机）
        ├── key.txt        该客户自己的 DeepSeek Key（只存本机，禁入任何仓库；仓库里只有 key.txt.example）
        ├── persona.md     人设落位说明（人设 JSON 本体按说明放桥接 personas/ 或粘进 config 兜底字段）
        ├── product.json   产品资料（结构与 product-template.json 对齐，是话术唯一口径）
        └── ledger.jsonl   该客户的场次台账（只追加，一行一场；由 ledger.py 生成）
```

已预置两个演示客户：

- `clients/demo-a/`：演示客户 A，product.json 是**明确标注的演示产品**（演示保温杯，价格参数均为虚构）。
- `clients/demo-b/`：演示客户 B，product.json 是**虚拟产品**（虚构空气炸锅，不存在实物），
  只用于验证隔离与计量（验收 A10），不开播。

新增客户：复制任一 demo 目录改名，把 config 占位符、product、persona 换成该客户自己的即可。

## 密钥隔离红线（硬性）

1. 每个客户的 Vidu Key / DeepSeek Key **只存该客户目录下的本机文件**（config.json / key.txt）。
2. **填了真实密钥的 config.json / key.txt 禁止进入任何仓库**（含演示仓库），推送前逐项核对；
   本目录 `.gitignore` 已忽略 `**/key.txt`，config.json 入库前必须确认仍是占位符版本。
3. 每个客户用**自己的** Key，禁止多客户共用——共用会导致用量串账、月结算不清。
4. 密钥不进聊天、不进对账单、不进台账；台账只记用量数字，不记任何凭据。

## 三个脚本的用法

### 1) launch_client.py —— 按客户启动桥接（步骤 11）

```bash
python launch_client.py demo-a --check          # 只做启动前检查（配置/密钥文件/占位符）
python launch_client.py demo-a --dry-run        # 打印将执行的命令，不真启动
python launch_client.py demo-a                  # 设置 VIDU_CONF=clients/demo-a/config.json 并拉起桥接
python launch_client.py demo-a --bridge-dir D:\xiaoya-digital-human   # 指定桥接代码目录
```

原理：小雅 `src/config.py` 读环境变量 `VIDU_CONF` 选配置文件，本脚本把它指向所选客户的
config.json，再以 `python -m uvicorn src.bridge:app --host 127.0.0.1 --port 8795` 拉起桥接，
舞台页仍是 http://127.0.0.1:8795/stage 。桥接目录定位顺序：`--bridge-dir` >
环境变量 `XIAOYA_BRIDGE_DIR` > 与 middleware 同级的 `xiaoya-digital-human` / `xiaoya-source`。

**启动脚本选型**：用 Python 版，不用 .bat / PowerShell。原因：① 启动前检查（配置合法性、
key.txt 是否存在、占位符未替换提醒）用 Python 一处实现，演示机和开发机行为一致；
② .bat/PowerShell 只能设环境变量+起进程，做不了校验，容易带着占位符配置白烧一场连线费；
③ 后续台账/导出都是 Python，运维只维护一种脚本语言。等价的 .bat 只有两行
（`set VIDU_CONF=...` + 启动命令），如将来要给客户机打包再补。

### 2) ledger.py —— 场次台账（步骤 12）

每场结束追加一条（只追加、永不改旧行）到 `clients/<客户ID>/ledger.jsonl`：

```bash
python ledger.py add --client demo-a --session-id live_xxx \
  --start 2026-11-30T20:00:00+08:00 --end 2026-11-30T21:00:00+08:00 \
  --billed-seconds 3590 --credits 3590 \
  --in-tokens 81234 --out-tokens 12345 \
  --danmaku 320 --qa 41 --planned-seconds 3600
```

固定字段与来源口径：

| 台账字段 | 来源 |
|---|---|
| client_id / session_id | 客户目录名 / Vidu 会话 live_id（engine 的 live_id） |
| start_time / end_time | 开播/结束时间（ISO 8601 带时区） |
| vidu_billed_seconds | Vidu 会话查询值：engine.finalize 的 `ended.billed_seconds` |
| vidu_credits | 舞台统计面板口径：状态接口 `stats.credits.spent` |
| deepseek_input_tokens / deepseek_output_tokens | llm.py 的 `usage["prompt"]` / `usage["completion"]` |
| danmaku_count / qa_count | 本场弹幕条数 / 答疑条数（见下方「与小雅现有统计的对不上之处」） |
| planned_seconds / flags | 预计时长；billed_seconds 超预计 20% 时 flags 打 `SECONDS_OVER_PLAN` |

也可被代码 import：`from ledger import record_session; record_session(client_id=..., ...)`。

### 3) monthly_export.py —— 月结导出（步骤 13）

```bash
python monthly_export.py --client demo-a --month 2026-11
python monthly_export.py --client demo-a --month 2026-11 --out bills/demo-a-2026-11.md
```

输出一页 Markdown 对账单：场次列表（逐场明细+异常标记）、场次总数、总时长、
渲染总秒数、积分总量、DeepSeek token 总量（输入/输出分列）、弹幕/答疑总数。
拿它与 Vidu 控制台账单、DeepSeek 用量页人工核对，误差应 < 2%（验收 A9）。

## 与小雅现有统计字段对不上的地方（集成时注意）

1. **弹幕条数 / 答疑条数小雅没有现成统计字段**：舞台统计面板只有 Token / 积分 / 钻石 / 记忆轮数四项，
   `dm_router` 只提供指令流水（cmd_feed），没有「本场弹幕总数 / 答疑总数」的累计计数。
   台账的 `danmaku_count` / `qa_count` 目前靠外部传入（自测用模拟值）；正式集成时需要在桥接侧
   给 dm_router 或 engine 加两个计数器再喂给 ledger，这是中间层与主链路唯一的待接点。
2. **积分有两个口径，别混**：舞台面板的积分是桥接按余额轮询推算的 `stats.credits.spent`
   （bridge.py 的 `_credits_state`，开播时基线重置）；engine 会话结束事件里的 `credits_cost`
   是 Vidu 会话查询的返回值。PLAN 2.3 定的台账口径是「舞台面板积分」，本实现按此执行；
   对账时若两口径不一致，以 Vidu 控制台账单为准并在复盘里记录差值。
3. **token 统计只统计到带 usage 的调用**：llm.py 仅在流式响应返回 usage 时累加
   （`stream_options.include_usage`），且 `usage["calls"]`（调用次数）不在台账固定字段内，
   台账只取 prompt/completion 两项；fallback 模型切换时的用量同样计入同一 usage 字典，不区分模型。

## 客户收费系统（在台账之上的升级）

台账只记用量；收费系统把「钱」补齐：费率集中管理、客户预存账户、收款订单、
场次实时扣费与停播信号、与 Vidu 官方账单对账、老板看板。模块清单：

```
rates.json / rates.py   唯一费率来源（改价只改 rates.json）
accounts.py             客户账户流水 clients/<id>/account.jsonl（整数分记账）
payments.py             收款订单（建单→已付→入账→退款；网关回调已预留接口）
billing.py              计费引擎（扣费/余额不足停播信号/低余额报警 alerts.jsonl）
reconcile.py            官方账单 vs 台账逐场对账
dashboard.py            老板看板（余额/本月用量/本月应收/累计毛利）
selftest_billing.py     收费系统全流程自测（沙箱造数）
```

用法、部署当天接桥下播事件的方法、收款通道（manual 过渡 → 商户号自动回调）
与巡检报警方案，统一见 [BILLING.md](BILLING.md)；自测结果见
[SELFTEST-BILLING.md](SELFTEST-BILLING.md)。

## 自测

模拟数据自测（A/B 各 2 场、汇总核对、隔离验证、启动脚本 dry-run）已跑通，
过程与结果见 [SELFTEST.md](SELFTEST.md)。台账里的 4 条记录与 `bills/` 下两份对账单
均为**模拟数据**，正式使用前可删除 `clients/*/ledger.jsonl` 与 `bills/` 重新开始。
