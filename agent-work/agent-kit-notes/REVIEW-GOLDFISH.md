# 金鱼评审：对《大象评审报告》的独立复核

- 日期：2026-12-01
- 评审者：金鱼（无项目背景、无先前讨论，只看报告 + 代码挑刺）
- 材料：`~/workspace/agent-kit/REVIEW-ELEPHANT.md`（声称 11 条问题）+ `~/workspace/middleware/` 全部代码逐行核对，关键计费路径用 `rates.py` 实测验证
- 方法：每条问题打开对应文件行号核对，并对涉及金额的论断实际运行费率函数验证；未修改任何代码与原报告

---

## 一、逐条判定表

| # | 报告问题（摘要） | 判定 | 核对依据 |
|---|---|---|---|
| 1 | 场次扣费无幂等，同 session 可重复扣费 | **成立** | `billing.py:72` 起 `charge_session` 全函数确实从不读流水核对，落账在 `billing.py:139-147`、ref=`session:{session_id}` 只写不查；对照 `accounts.py:172-175` 月费确有 ref 防重。报告称函数范围 72-155 略有出入（实际更长），不影响结论。 |
| 2 | 订单入账两步非原子，崩溃后可重复入账 | **成立** | `payments.py:195` 先 `accounts.topup`、`payments.py:200-204` 后写 credited 事件；崩溃后订单仍为 paid，重跑 credit 时 `_require(..., "paid")`（`payments.py:194`）照常放行。docstring「靠状态机防双记」确实防不住崩溃窗口。 |
| 3 | 用量参数无下限校验：负数可反向充值、超额秒数可多收 | **部分成立**（核心成立，但招牌例子错误、程度需修正） | 无校验属实，且实测：输入 token 传 -10,000,000 → 应收 **-4000 分**，`charge_session` 会以 `amount_fen=+4000` 落一笔正入账，反向造钱成立；`billed=100, overage=200` → 应收 1000 分（合法上限应为 500 分），多收成立。**但报告的第一个例子错了**：`billed_seconds=-3600, tokens=0` 时应收是 **0 分而非负数**——`rates.py:69` 的 `max(billed-overage, 0)` 把常规秒数钳到了 0，后果是走第 8 条的零元崩溃，不是反向充值。另：负 overage 的净效果也不只是「放大常规秒数」，实测 `billed=3600, overage=-3600` 应收 10800 分，是**少收** 3600 分；只有 overage 负得超过 billed 的 4 倍时才会变负应收。真正的造钱通道是负 token 与大幅负 overage，不是负 billed_seconds。 |
| 4 | 全系统无锁「查—改—写」，并发下链断裂/双扣/穿负 | **成立** | 全仓 grep 无任何 flock/锁/fsync/链校验。月费防重检查（`accounts.py:173-175`）与落账（`accounts.py:176-179`）是分离的两步，并发双跑可双扣；`billing.py:93` 读余额判断与 `billing.py:139` 落账之间间隔整个算价过程，两场并发下播可双双通过余额检查再双双落账穿负。小注：`append_flow` 内部「读余额（`accounts.py:123`）→写行（`accounts.py:134-137`）」窗口比报告暗示的要窄，链断裂需恰好在此交错；但报告的其余并发场景不依赖这个窄窗口，结论成立。 |
| 5 | 退款非原子 + 不查余额，可重复退款或退成负余额 | **成立** | `payments.py:220` 先 `accounts.refund`、后写 refunded 事件（`payments.py:223-227`），崩溃后状态仍 credited 可再退；`accounts.py:182-189` 的 `refund` 只校验金额为正、不查余额，穿负且无报警（low_balance 报警只在 `billing.py` 场次路径）均属实。 |
| 6 | 搭建费无防重、无余额校验 | **成立** | `accounts.py:159-166`：ref 虽写成 `setup:{tier}` 却从不回查，重复执行即双扣（标准档 6999 元）；不查余额、静默穿负，均属实。 |
| 7 | 账本只 flush 不 fsync、坏一行全瘫、余额只信尾行无链校验 | **成立** | `accounts.py:137` 只有 `flush()`；`read_flows` 对任一行解析失败即抛 ValueError（`accounts.py:90-95`）；`get_balance` 直接取尾行 `balance_after_fen`（`accounts.py:97-101`）；全仓没有任何链重算/自检函数。补充：只 flush 的写法在 `payments.py:97`、`billing.py:58`、`ledger.py:148` 同样存在，报告只点了 accounts，范围其实更大。 |
| 8 | 零元场次让计费进程崩溃且不留痕 | **成立** | `billed_seconds=0` 且 token 费四舍五入不足 0.5 分时（如输入 token 100 个 → 0.04 分 → 0 分）`charge_fen=0`，余额非负时通过 `billing.py:117` 的不足判断，随后 `accounts.append_flow` 在 `accounts.py:121-122` 对 0 金额抛 ValueError，该场不落任何记录。已用费率函数核对取整口径。 |
| 9 | payments 读取路径未做 client_id 路径校验 | **成立** | `payments.py:100-115` 的 `read_events` 直接拼路径，无 `_validate_client_id`；写路径 `_append_event`（`payments.py:86`）和 accounts 读路径（`accounts.py:80`）都有，唯独这里漏了。 |
| 10 | 费率加载不校验类型，JSON 数字引入 Decimal(浮点) 尾巴 | **成立** | `rates.py:44-57` 对每个字段直接 `Decimal(raw[...])`；实测 `Decimal(0.04)`（float）= 0.040000000000000000832…；`rates.json` 头注释明确要求金额写字符串，但加载器不强制，改价误写数字不报错。当前 rates.json 全部为字符串，属未雨绸缪型问题，低危定级恰当。 |
| 11 | 订单状态折算对未知事件类型直接 KeyError | **成立** | `payments.py:126` `EVENT_STATUS[events[-1]["event"]]`，payments.jsonl 尾行 event 不在四种之内即裸 KeyError，`status/list` 整体不可用。 |

**统计：成立 10 条，部分成立 1 条（第 3 条），不成立 0 条。无一例误报。**

---

## 二、金鱼新发现（原报告未提）

### N1.同一笔真实付款可建两张订单、重复入账——外部订单号 order_no 全程无唯一性校验
- **位置**：`payments.py:155-179`（`create_order` 只校验渠道与金额为正，不查 order_no 是否已存在）；入账路径 `payments.py:192-210`。
- **问题**：状态机的防重是按本系统生成的 `payment_id` 的，而 `payment_id` 每次建单都新生成。同一笔真实付款（同一个微信交易号 / 银行流水号，即同一个 `order_no`）完全可以建出两张订单，各自 `mark_paid` + `credit_order`，两条 accounts 流水的 ref 是两个不同的 payment_id，事后查 ref 也看不出重复——**一笔钱入账两次**，且账面全程「合法」。
- **触发场景**：manual 模式下运维拿同一张转账截图重复建单（或客户把同一笔转账发了两次截图）；将来接网关后，回调按 order_no 找不到订单时若走「新建订单再入账」分支，同理双记。这与原报告第 2 条（同一订单崩溃重入）是不同的通道：那条是同一个 payment_id，这条是两个 payment_id 共用一张付款凭证。
- **修复建议**：`create_order` 时校验同一客户下 `order_no` 未被任何未退款订单占用；接网关时以外部交易号为幂等键建索引。

### N2.月服务费本身也无余额校验，可静默穿负且无报警
- **位置**：`accounts.py:168-179`（`charge_service_fee` 只做防重，直接落 -999 元）。
- **问题**：原报告第 6 条批评搭建费「与月费标准不一致」，但月费自己也只是防重、不查余额：客户余额 100 元时收月费直接变 -899 元，全程无报警（low_balance 报警只挂在 `billing.py` 的场次扣费路径上）。代搭建模式下客户余额为负意味着我方已垫付在播成本，不应静默发生。
- **修复建议**：与第 5、6 条合并处理：所有扣费型落账统一在落账后（或落账前）做余额下限检查 + 报警。

### N3.billing.py 的 alerts 路径同样未做 client_id 校验（第 9 条的同类漏网）
- **位置**：`billing.py:47-59`（`alerts_path` / `append_alert`）、`billing.py:62-73`（`read_alerts`）。
- **问题**：`billing.py alerts --client../../某目录` 可读 clients/ 之外任意目录的 alerts.jsonl；直接 import 调用 `append_alert` 也可向任意路径写文件。`charge_session` 主路径因先经 `accounts.get_balance` 校验而暴露有限，但 CLI 子命令与库调用是现成口子，与原报告第 9 条属同一类不一致，只是换了个文件。
- **修复建议**：`alerts_path` 入口统一调 `accounts._validate_client_id`，与第 9 条一并修。

### N4.台账 record_session 对同一 session_id 无防重，用量与成本口径可翻倍
- **位置**：`ledger.py:139-143`（`record_session` / `append_record` 只追加不查重复）。
- **问题**：桥的 finalize 事件若重发（正是原报告第 1 条设想的 at-least-once 场景），同一场会在 ledger.jsonl 记两条。accounts 扣费不受影响，但 `monthly_export.py:63-73` 的用量汇总、`dashboard.py:57-66` 的成本测算都会翻倍，老板看板毛利失真；`reconcile.py:64-69` 对本地台账按 session_id **累加**秒数，还会把这种重复记录与官方账单的差异搅在一起，增加排查成本。
- **修复建议**：`record_session` 落账前按 session_id 查已有记录，重复时拒绝或标记；或在 reconcile/monthly_export 汇总时先按 session_id 去重并报告重复条数。

### N5.对账模块静默截断官方秒数、且不校验负数
- **位置**：`reconcile.py:72`（`out[str(sid)] =... + int(float(secs))`）。
- **问题**：官方账单秒数若带小数（如 3590.9）会被静默截断为 3590，不报错；若为负数也会照单全收，产生方向误导的 delta。只影响对账报告口径、不影响落账，故低危；但对账正是用来抓第 1 条这类问题的最后防线，口径本身不严谨会削弱其可信度。
- **修复建议**：秒数解析时断言为非负整数（或显式四舍五入并在报告中注明），异常值直接报错定位到行。

---

## 三、总评

这份评审报告整体可信度高：11 条问题无一误报，行号与触发场景基本准确，唯一实质瑕疵是第 3 条的招牌例子选错了（负 billed_seconds 被钳零、后果归第 8 条），但不影响其核心结论；它最大的盲区是不在四个计费文件之内找问题——外部付款凭证 order_no 无唯一性校验（N1）这条真实存在的重复入账通道被整份报告漏掉了。
