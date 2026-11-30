# 中间层 MVP 自测报告

- 日期：2026-11-30
- 范围：步骤 11（客户配置隔离 + 启动脚本）、步骤 12（场次台账）、步骤 13（月结导出）
- 数据：全部为**自造模拟数据**，不含任何真实密钥、真实会话与真实账单。
- 结论：**全部通过**（明细见下）。

## 1. 模拟数据设计

用 `ledger.py add` 给 demo-a / demo-b 各写入 2 场记录到各自 `clients/<id>/ledger.jsonl`：

| 客户 | session_id | 时段（+08:00） | 时长 | billed_seconds | 积分 | 输入/输出 token | 弹幕/答疑 | planned_seconds |
|---|---|---|---|---|---|---|---|---|
| demo-a | live_DEMO_A_001 | 11-28 20:00–21:00 | 3600s | 3580 | 3580 | 80000 / 12000 | 300 / 40 | 3600 |
| demo-a | live_DEMO_A_002 | 11-29 20:00–21:10 | 4200s | 5000 | 5000 | 95000 / 15500 | 420 / 55 | 3600 |
| demo-b | live_DEMO_B_001 | 11-28 19:00–19:30 | 1800s | 1790 | 1790 | 30000 / 5000 | 100 / 10 | 1800 |
| demo-b | live_DEMO_B_002 | 11-30 19:00–19:45 | 2700s | 2680 | 2680 | 42000 / 7300 | 150 / 18 | 2700 |

设计意图：A 第 2 场 billed_seconds=5000 > 3600×1.2=4320，专门用来触发超预计 20% 告警；
其余三场均在阈值内，应无标记。A 的两场积分与 token 故意取整千整万，方便人工心算核对。

## 2. 核对结果（独立脚本逐项断言，非肉眼）

运行 `monthly_export.py` 导出 `bills/demo-a-2026-11.md`、`bills/demo-b-2026-11.md` 后，
另写断言脚本把台账汇总与手工期望值逐项比对，19 项全部 OK：

- demo-a：场次 2、总时长 7800s、渲染总秒数 8580、积分 8580、输入 token 175000、
  输出 token 27500（总量 202500）、弹幕 720、答疑 95 —— 全部与期望一致。
- demo-b：场次 2、总时长 4500s、渲染总秒数 4470、积分 4470、输入 token 72000、
  输出 token 12300（总量 84300）、弹幕 250、答疑 28 —— 全部与期望一致。

## 3. 隔离验证（对应验收 A10 的台账侧）

- 每条记录的 client_id 与所在客户目录一致，A 台账无 B 的 session_id、B 台账无 A 的，
  两边 session_id 集合交集为空 —— **数据互不串扰**。
- 月份过滤单独验证：查 2026-10（无数据月份）返回 0 场，不会把别的月份算进对账单。
- 配置侧隔离靠目录规范 + `launch_client.py` 按客户切 VIDU_CONF（见第 4 项）；
  人设/产品串扰的真机验证（A/B 各启动一次看舞台页）属阶段 B 联调范围，本自测未覆盖。

## 4. 告警与启动脚本验证

- 告警：仅 live_DEMO_A_002 带 `flags: ["SECONDS_OVER_PLAN"]`，其余三场 flags 为空；
  对账单末尾有「异常标记场次」专节列出该场，符合预期。
- 启动脚本：临时放入占位 key.txt 后——
  - `launch_client.py demo-a --check` 退出码 0，仅提示 vidu.api_key / avatar_id 仍为占位符
    （演示预置阶段的预期提示，非错误）；
  - `launch_client.py demo-b --dry-run` 正确打印 VIDU_CONF 指向 demo-b 的 config.json、
    桥接目录定位到同级 xiaoya-source、启动命令为 uvicorn 拉起 src.bridge:app:8795。
  - 验证后已删除临时 key.txt（clients 目录下只剩 key.txt.example），未留任何假密钥文件。
  - 注：本机（Linux VM）定位到的桥接目录是 xiaoya-source；用户 Windows 演示机上应放
    已交付的 xiaoya-digital-human 目录或用 --bridge-dir 指定，脚本逻辑相同。

## 5. 未覆盖 / 待集成项（如实记录）

1. 未真机启动桥接做 A/B 舞台页串扰验证（属步骤 8/11 的联调，需用户电脑与真实 Key）。
2. 台账目前靠命令行/函数手动喂数；「停播自动封存」需在阶段 B 联调时把
   engine.finalize 的 ended 字段与 llm usage 接到 `record_session()`，本 MVP 已预留该入口。
3. danmaku_count / qa_count 在小雅侧无现成计数（见 README「对不上的地方」第 1 条），
   正式集成时需在桥接侧补计数器。
