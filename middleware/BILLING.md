# 客户收费系统说明（中间层账本升级版）

在原有「场次台账 ledger.py + 月结导出 monthly_export.py」之上扩展的完整收费系统：
**费率集中管理 → 客户预存账户 → 付款收款订单 → 场次实时扣费 → 对账 → 老板看板**。
全部 Python 标准库实现，零第三方依赖；金额一律整数「分」记账（Decimal 测算），禁止 float 记账。
所有流水文件均为 append-only（只追加、永不改旧行），可逐行审计。

费率与收费结构依据：`~/workspace/digital-human-suite/ops/PRICING.md`（2026-11-30 建议稿）。
自测过程与结果见 [SELFTEST-BILLING.md](SELFTEST-BILLING.md)，运行 `python selftest_billing.py` 可复现。

## 文件地图

| 文件 | 作用 |
|---|---|
| `rates.json` | **唯一费率来源**：渲染客户价/成本、超额价、Token 客户价/成本、月服务费、搭建费三档、低余额阈值。改价只改这里 |
| `rates.py` | 费率加载与金额测算（Decimal → 整数分，ROUND_HALF_UP） |
| `accounts.py` | 客户账户：预存余额、搭建费/月服务费收取、退款，流水 `clients/<id>/account.jsonl` |
| `payments.py` | 收款订单：建单 → 标记已付 → 自动入账 → 退款，流水 `clients/<id>/payments.jsonl`；含支付网关回调预留接口 |
| `billing.py` | 计费引擎：下播后按秒数+Token 扣费；余额不足给停播信号并写报警 `clients/<id>/alerts.jsonl` |
| `reconcile.py` | 对账：Vidu 官方账单（JSON/CSV）与本地台账逐场比对，出差异报告 |
| `dashboard.py` | 老板看板：跨客户余额/本月用量/本月应收/累计毛利的 Markdown 总览 |
| `ledger.py` | （原有）场次用量台账，格式未动，收费系统在其之上运行 |
| `monthly_export.py` | （原有，已扩展）客户月结用量明细单；新增 `--fees` 附费用测算与余额 |
| `selftest_billing.py` | 全流程自测（沙箱造数，不污染真实客户目录） |

## 每个模块怎么用

### 费率（rates.json / rates.py）

改价流程：编辑 `rates.json` → 重启相关进程即可，无其他文件要动。
注意：费率变更只影响**之后**的测算与扣费，已落账流水不回溯。

### 客户账户（accounts.py）

```bash
python accounts.py balance --client demo-a            # 查余额（分 + 元）
python accounts.py flows --client demo-a              # 全部资金流水
python accounts.py topup --client demo-a --amount-yuan 2000 --ref PAYxxxx --note 人工充值
python accounts.py setup-fee --client demo-a --tier basic        # 搭建费：basic/standard/flagship
python accounts.py service-fee --client demo-a --month 2026-12   # 月服务费（同月重复收取会被拒绝）
```

流水类型：`topup` 充值入账 / `setup_fee` 搭建费 / `service_fee` 月服务费 /
`session_charge` 场次扣费（billing 写）/ `refund` 退款 / `adjustment` 人工调整。
余额永远由流水折算，不单独存数，删改任何一行都会在对账时暴露。

### 收款订单（payments.py）

```bash
python payments.py create --client demo-a --amount-yuan 2000 --channel manual   # 建单（pending）
python payments.py mark-paid --client demo-a --payment-id PAYxxxx               # 确认到账（paid）
python payments.py credit --client demo-a --payment-id PAYxxxx                  # 入账余额（credited）
python payments.py refund --client demo-a --payment-id PAYxxxx --note 客户取消  # 退款（已入账自动扣回）
python payments.py list --client demo-a
```

状态机 `pending → paid → credited → refunded`，每步校验前置状态，
重复入账会被拒绝（防双记）。渠道：`wechat / alipay / bank / manual`。

### 计费引擎（billing.py）

```bash
python billing.py charge --client demo-a --session-id live_xxx \
    --billed-seconds 3600 --in-tokens 80000 --out-tokens 12000
# 退出码：0 已扣费；3 余额不足（应停播，stderr 给出缺口）；扣后低于阈值时 stderr 给低余额提醒
python billing.py alerts --client demo-a   # 看报警记录
```

代码调用：`billing.charge_session(...)` 返回 dict，关键字段：
`status`（charged/insufficient）、`stop_broadcast`（True = 必须停播）、
`shortfall_fen`（缺口）、`low_balance`（扣后跌破阈值）、`charge_fen` / `cost_fen`。

### 对账（reconcile.py）

先从 Vidu 控制台导出当月会话清单（session_id + billed_seconds），存 JSON 或 CSV：

```bash
python reconcile.py --client demo-a --official vidu-bill-2026-11.json --month 2026-11 --out reconcile/demo-a-2026-11.md
# 退出码：0 无差异；4 有差异
```

差异三类：秒数不一致（delta = 官方 − 本地，正 = 少扣、负 = 多扣）、
本地缺失（官方有我们没记）、官方缺失（我们有官方没有，需人工核查）。
金额影响按渲染客户价估算，报告里给出应补收/应退金额。

### 老板看板（dashboard.py）

```bash
python dashboard.py                    # 全部客户、本月，生成 dashboard-<月份>.md
python dashboard.py --month 2026-11 --client demo-a
```

口径：收入 = 已扣的收费项（用量费+服务费+搭建费）；成本 = 台账按成本费率测算；
**充值是预收款，不算收入**。与 monthly_export 的分工：看板是老板看的跨客户金额总览，
monthly_export 是给客户逐场核对的用量明细单，两者同源互补。

## 部署当天如何接桥的下播事件

桥（小雅 engine）一场会话结束时会走 finalize 流程，已知可拿到：
`live_id`、`ended.billed_seconds`、舞台统计的积分与 `usage["prompt"] / usage["completion"]`
（口径见 README「固定字段与来源口径」表）。在 finalize 之后、会话资源释放之前，
依次调用（伪代码，挂接点即 engine finalize 的 ended 事件回调处）：

```python
from ledger import record_session
from billing import charge_session

# 1) 先记用量台账（原有口径，一行一场）
record_session(
    client_id=CLIENT_ID, session_id=live_id,
    start_time=..., end_time=...,
    vidu_billed_seconds=ended["billed_seconds"],
    vidu_credits=stats_credits_spent,
    deepseek_input_tokens=usage["prompt"],
    deepseek_output_tokens=usage["completion"],
    danmaku_count=..., qa_count=...,          # 计数器待接，见 README 已知缺口
    planned_seconds=...,
)

# 2) 再计费扣款
result = charge_session(
    client_id=CLIENT_ID, session_id=live_id,
    billed_seconds=ended["billed_seconds"],
    input_tokens=usage["prompt"], output_tokens=usage["completion"],
    overage_seconds=...,                       # 超月封顶的秒数，没有则 0
)
if result["stop_broadcast"]:
    # 余额不足：通知场控停播并提示客户充值；本场费用未扣，缺口在 result["shortfall_fen"]
    ...
```

注意事项：
- **顺序不能反**：先台账后扣费，保证任何一场都有用量记录可对账；
  扣费失败（余额不足）不删台账，补缴后用同一 session_id 重跑 charge 即可（自测已覆盖此路径）。
- 开播前建议先查余额：`accounts.get_balance(client_id)` 低于阈值时提醒场控，
  为 0 或负数时拒绝开播（策略在桥侧实现，本系统只提供数据与信号）。
- `danmaku_count / qa_count` 仍依赖桥侧计数器（README 已知缺口 1），未接好前传 0 不影响计费。

## 收款通道

### 现状：manual 人工模式（过渡）

`payments.py` 已按正式订单流设计，但未接支付网关前走 manual：
客户转账（个人收款码/对公转账）→ 人工核对到账 → `mark-paid` → `credit` 入账。
个人收款码过渡方案的局限，必须认清：

- **合规风险**：经营性收款长期走个人码，不符合《支付结算办法》与微信/支付宝商户规则，
  有被限额、冻结、要求补税的风险；金额做大后尤其危险。
- **无自动回调**：全靠人工核对，错记漏记只能靠对账兜底；客户体验也差（要截图确认）。
- **开票困难**：个人码收款难以给客户开正规发票，企业客户会卡在财务流程上。
- **风控限额**：个人码单日/单笔限额低，大额搭建费可能收不进来。

结论：个人码只适合**首批客户验证期**，公司一注册下来就切换正式通道。

### 正式路径（公司注册后）

1. 以公司营业执照申请**微信支付商户号**（pay.weixin.qq.com）与**支付宝商户号**（开放平台签约当面付/电脑网站支付或 APP 支付），结算到**对公银行账户**。
2. 费率约 **0.6%**（行业标准费率，具体以签约类目为准），T+1 结算。
3. 商户号、API 证书、APIv3 密钥等凭据**只存部署机本机**（环境变量或密钥文件），
   禁止写入代码与任何仓库——沿用本项目密钥隔离红线。

### 商户号下来后的切换步骤（manual → 自动回调入账）

1. 在部署机配置商户凭据（环境变量），实现 `payments.py` 文末两个预留函数：
   `wechat_notify_handler(headers, body)` / `alipay_notify_handler(form)`——
   函数内按 TODO 完成验签（微信 APIv3 平台证书验签+解密 / 支付宝公钥验签）。
2. 回调逻辑统一为：验签通过 → 按商户订单号找到本地订单 → 核对金额一致 →
   `mark_paid()` → `credit_order()` 自动入账 → 按网关要求返回成功应答。
   状态机已保证幂等：重复通知不会重复入账。
3. 下单侧：`create_order(channel="wechat"/"alipay", order_no=<商户订单号>)`，
   其余流程与 manual 完全一致，accounts/billing/对账/看板**零改动**。
4. 切换后保留 manual 渠道给对公转账大额订单（搭建费等）人工确认使用。

## 巡检 / 报警方案（只写方案，未建定时任务）

将来用 cron（或 Windows 任务计划）在部署机上定时跑，所有数据源本系统都已备好：

| 巡检项 | 频率 | 数据源 | 动作 |
|---|---|---|---|
| 余额巡检 | 每小时 | `accounts.get_balance` 对照 `rates.json` 阈值 | 低于阈值 → 推送提醒老板给客户催缴 |
| 报警转发 | 每 15 分钟 | 各客户 `alerts.jsonl` 新增行（记录已读行号） | insufficient/low_balance 报警实时转推 |
| 每日对账 | 每日凌晨 | `reconcile.py` 对前一日官方清单（官方 API 可拉时） | 有差异 → 生成报告待人工处理 |
| 月结出账 | 每月 1 日 | `monthly_export.py` + `dashboard.py` | 生成客户明细单与老板总览，人工复核后发出 |
| 余额为零拦截 | 开播前 | 桥侧调 `accounts.get_balance` | ≤0 拒绝开播（部署当天在桥侧落地） |

报警推送渠道（企业微信机器人/邮件/短信）届时再选，巡检脚本只负责
「读数据 → 判定 → 调推送」，不与收费逻辑耦合。

---

## 包月口径（2026-12-01 起）

收费已切包月订阅（定价见 digital-human-suite/ops/PRICING.md 包月版）：

- 套餐定义在 `rates.json` 的 `subscription_plans`（月费 + 含时长秒数）；客户订哪个套餐记在 `plans.json`（`plans.set_client_plan` 维护）。
- 月费：`accounts.charge_service_fee` 自动按客户套餐收（显式 `--plan` 优先，其次 plans.json 分配，都没有走全局月服务费 999 元兜底）；ref 仍为 `service:<month>`，同月防重不变。
- 场次：`billing.charge_session` 在调用方未指定 overage 时，按台账当月已记时长（排除本场）自动切分超额秒数，超额按 0.01 元/秒；套餐内秒数与 Token 客户价均为 0（全包），成本侧仍按自建口径记账。
- finalize 顺序无要求：超额计算按 session_id 排除本场台账记录，先记账后扣费、先扣费后记账结果一致。
- 测试：`test_subscription.py`（包月专项 14 项）；原自测/回归已改钉测试费率，与生产定价解耦，改价不再影响逻辑测试。
