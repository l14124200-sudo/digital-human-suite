# 收费系统评审问题修复记录（FIXLOG）

- 日期：2026-12-01
- 范围：`~/workspace/middleware/`（accounts / billing / payments / rates / ledger / reconcile），已同步至 `~/workspace/digital-human-suite/middleware/`
- 依据：`REVIEW-ELEPHANT.md`（11 条）+ `REVIEW-GOLDFISH.md`（10 条成立、1 条部分成立、新增 N1–N5）
- 结果：两份报告全部问题已修复；原自测 `selftest_billing.py` **31/31 通过**；新增回归测试 `test_regression.py` **39/39 通过**
- 未改动：费率数值（rates.json 一字未动）、各 CLI 的正常用法与参数

## 基础设施（多条修复共用）

- **每客户文件锁**（accounts.py 新增 `client_lock` / `file_lock`）：锁文件为 `clients/<id>/.lock`，POSIX 用 `fcntl.flock`、Windows 用 `msvcrt.locking`，跨进程有效；同一线程内可重入（持锁的 billing/payments 调用 accounts 落账函数不自锁）。所有「检查 + 落账」路径（场次扣费、订单入账/退款、月费、搭建费、topup/退款幂等）整体进临界区。
- **fsync 落盘**：accounts / payments / billing / ledger 四处 append 在 `flush()` 后补 `os.fsync`，断电/崩溃不丢已落账行。

## 逐条修复

### 大象第 1 条场次扣费无幂等
- **修复**：`billing.charge_session` 在客户锁内先查账本是否已有 `kind=session_charge 且 ref="session:{session_id}"` 的流水，有则直接返回既有结果（`status="already_charged"`，金额/余额取原流水），绝不二次扣费。
- **回归测试**：`1 场次重复扣费被幂等拦截`、`4 并发同 session 只落一条扣费`

### 大象第 2 条订单入账两步非原子（崩溃窗口双倍入账）
- **修复**：跨文件两步写无法做成真原子，改为**幂等 + 自愈**：`accounts.topup` 新增 `idempotency_key` 参数，`payments.credit_order` 以 `idempotency_key=payment_id` 入账并全程持客户锁。若上次在「钱已落账、credited 事件未写」时崩溃，订单仍是 paid，重跑时 topup 命中既有流水不再加钱，只补写 credited 事件。
- **回归测试**：`2 入账崩溃后重跑不双倍入账`（monkeypatch 模拟 credited 事件写入前崩溃）、`2b topup 同幂等键只入账一次`

### 大象第 3 条用量参数无下限校验
- **修复**：`rates.py` 新增 `validate_session_usage`：billed_seconds / input_tokens / output_tokens / overage_seconds 必须是非负整数（拒绝 bool、小数、负数），且 `overage_seconds <= billed_seconds`，违例抛 TypeError/ValueError 不落账；`session_charge_yuan`、`session_cost_yuan` 与 `billing.charge_session` 入口三处都校验。
- **按金鱼纠正口径**：负 billed_seconds 实测被 `max(...,0)` 钳为 0（后果是零元场次，归第 8 条），真正的造钱通道是负 token 与大幅负 overage——校验对四参数一视同仁全部拦截，两个通道都堵死。
- **回归测试**：`3 负 input_tokens 被拒`、`3 负 overage 被拒`、`3 overage > billed 被拒`、`3 负 billed_seconds 被拒`、`3 小数 billed_seconds 被拒`、`3 rates 层负 token 被拒`、`3 非法入参一律不落账`

### 大象第 4 条全系统无锁「查—改—写」
- **修复**：见上方「每客户文件锁」。`append_flow` 内部的「读余额 → 算新余额 → 追加」也在同一把锁内；场次扣费、月费/搭建费防重检查、订单状态检查全部与落账同临界区。
- **回归测试**：`4 并发两场只扣一场、不穿负`（两个子进程同时扣 60 元、余额只够一场：恰一场成功、一场 insufficient、余额不穿负、链自检通过）、`4 并发同 session 只落一条扣费`

### 大象第 5 条退款非原子 + 不查余额
- **修复**：与第 2 条同构处理——`accounts.refund` 新增 `idempotency_key`，`payments.refund_order` 以 payment_id 为键、持锁执行，崩溃后重跑只补 refunded 事件不二次扣回；`refund` 落账前校验余额，退款额超过当前余额直接拒绝，绝不退成负数。
- **回归测试**：`5 退款崩溃后重跑不二次扣回`、`5 退款额超过余额被拒`、`5 超额退款被拒后账面不变`

### 大象第 6 条搭建费无防重、无余额校验
- **修复**：`accounts.charge_setup_fee` 持锁后：先查同客户同档位 `ref="setup:{tier}"` 是否已有流水（有则拒绝），再查余额（不足抛错并给出缺口），标准与月费对齐。
- **回归测试**：`6 余额不足收搭建费被拒`、`6 搭建费重复收取被拒`、`6 搭建费只扣一次`

### 大象第 7 条账本只 flush 不 fsync、坏一行全瘫、无链校验
- **修复**：① 四处 append 全部 fsync（见基础设施）；② `read_flows`（及 payments.read_events、ledger.read_records、billing.read_alerts）改为**坏行隔离**：解析失败/非对象行跳过并 `warnings` 告警，余额取最后一条完好流水；③ accounts 新增 `verify_chain(client_id)` 逐行重算余额与每行 `balance_after_fen` 比对，并加 CLI 子命令 `accounts.py verify --client X` 供巡检调用。
- **回归测试**：`7 坏行不瘫痪余额读取`、`7 完好账本链自检通过`、`7 篡改行被链自检检出`

### 大象第 8 条零元场次崩溃且不留痕
- **修复**：`billing.charge_session` 对 `charge_fen == 0` 短路：落一条金额为 0 的 session_charge 流水留痕（`append_flow` 仅对 session_charge 放行 0 金额，其余类型仍禁止），返回 `status="free"`；重试时由第 1 条幂等返回 `already_charged`。
- **回归测试**：`8 零元场次正常记录不崩溃`

### 大象第 9 条payments 读取路径未做 client_id 校验
- **修复**：`payments.read_events` 开头补 `accounts._validate_client_id(client_id)`，与 accounts 对齐。
- **回归测试**：`9 payments.read_events 路径穿越被拒`

### 大象第 10 条费率加载不校验类型（Decimal 浮点尾巴）
- **修复**：`rates.Rates.__init__` 全部费率字段改走 `_rate_decimal` 严格转换：只接受字符串/整数/Decimal，误写成 JSON 数字（float）或布尔直接抛 ValueError 并指明字段。
- **回归测试**：`10 费率写成 float 被拒`、`10 字符串费率正常加载`

### 大象第 11 条订单状态折算对未知事件 KeyError
- **修复**：`payments.get_payment` 对未知事件类型抛带订单号与事件值的明确 ValueError，提示核对 payments.jsonl，不再裸 KeyError。
- **回归测试**：`11 未知事件类型抛 ValueError（非 KeyError）`

### 金鱼 N1 同一笔真实付款可建两张订单重复入账（order_no 无唯一性）
- **修复**：`payments.create_order` 在客户锁内校验：同客户已有 `(channel, order_no)` 相同且状态非 refunded 的订单时拒绝建单；原订单退款后可再用同一 order_no（不同渠道同号互不影响）。
- **回归测试**：`N1 同渠道同 order_no 重复建单被拒`、`N1 不同渠道同 order_no 可建单`、`N1 原单退款后可再用同一 order_no`

### 金鱼 N2 月服务费无余额校验，可静默穿负且无报警
- **修复**：`accounts.charge_service_fee` 持锁校验余额：不足时先往 `alerts.jsonl` 写一条 `insufficient_balance` 报警（含应收/余额/缺口，与场次扣费同格式同通道，巡检可读），再抛错拒绝落账，绝不穿负。
- **回归测试**：`N2 月费余额不足被拒`、`N2 月费不足已写报警且未穿负`、`N2 月费重复收取被拒`

### 金鱼 N3 billing alerts 路径未做 client_id 校验
- **修复**：`billing.alerts_path` 入口统一调 `accounts._validate_client_id`，`append_alert` / `read_alerts` 都经此路径，一并堵住。
- **回归测试**：`N3 billing.read_alerts 路径穿越被拒`、`N3 billing.append_alert 路径穿越被拒`

### 金鱼 N4 台账 record_session 对 session_id 无防重
- **修复**：`ledger.record_session` 落账前按 session_id 查已有记录，重复直接拒绝；CLI `ledger.py add` 改走 `record_session`，命令行同样防重。用量/成本口径不再因 finalize 重发翻倍。
- **回归测试**：`N4 台账同 session 重复记账被拒`、`N4 台账只记一条`

### 金鱼 N5 对账模块静默截断官方秒数、不校验负数
- **修复**：`reconcile.load_official` 新增 `_parse_official_seconds` 严格解析：非数字、负数、带小数一律抛 ValueError 并定位到账单行号，拒绝静默截断。
- **回归测试**：`N5 官方秒数带小数被拒`、`N5 官方秒数为负被拒`、`N5 官方秒数正常值可解析`

## 测试结果

| 测试 | 命令 | 结果 |
|---|---|---|
| 原有自测（基线 31 条） | `python selftest_billing.py` | ✅ 通过 31 项，失败 0 项 |
| 新增回归测试 | `python test_regression.py` | ✅ 通过 39 项，失败 0 项 |

两套测试均连跑两遍结果一致（并发用例稳定）。改后文件已同步复制到 `~/workspace/digital-human-suite/middleware/` 并逐文件 cmp 校验一致；未做 git push、未动 GitHub 远程。
