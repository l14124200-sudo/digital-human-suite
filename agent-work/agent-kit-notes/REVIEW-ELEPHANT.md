# 大象评审：middleware 收费系统工程评审报告

- 日期：2026-12-01
- 评审者：大象（带全量上下文的方案者角色，elephant-goldfish-model 工作流的第一程）
- 范围：`~/workspace/middleware/` 的 `billing.py`、`accounts.py`、`payments.py`、`rates.py`（含 `rates.json`），逐行通读
- 方法：只报能指出**具体文件行号 + 触发场景**的问题，不报泛泛建议；未修改任何代码
- 结论概览：共 **11 条**问题——严重 2、高 3、中高 2、中 1、低 3。核心风险集中在一件事：**防重复与原子性只做了一半**——月服务费有防重、订单状态机有防重，但最要命的场次扣费没有幂等、跨文件两步写没有原子性、全系统没有锁。

---

## 严重

### 1. 场次扣费无幂等：同一 session 可被重复扣费
- **位置**：`billing.py:72-155`（`charge_session` 全函数；落账在 `billing.py:139-146`，`ref=f"session:{session_id}"`）
- **问题**：`charge_session` 从头到尾不查账本里是否已存在 `ref == "session:<session_id>"` 的流水，拿到参数就算钱、扣钱。对照组就在隔壁：`accounts.charge_service_fee`（`accounts.py:168-175`）对月服务费做了 ref 防重检查，场次扣费却没有——而场次扣费恰是金额最大、调用最频繁的一条。
- **触发场景**：桥的下播事件是典型的 at-least-once 投递：桥调 `charge_session` 后若超时/进程重启重发 finalize 事件，或部署联调时运维对同一 session 手工补跑一次 `billing.py charge --session-id live_xxx`，客户即被双扣一场（按 3600 秒场次约 144 元/次），账本里两条流水 ref 相同但都「合法」，事后只能靠人工翻账发现。
- **严重程度**：严重（直接多收客户钱，伤信任与合同）
- **修复建议**：落账前先查 `accounts.read_flows(client_id)` 是否已有 `kind == session_charge and ref == f"session:{session_id}"` 的流水，有则直接返回既有结果（status 标 `already_charged`）；把这条检查与第 4 条的文件锁放在同一临界区内。

### 2. 订单入账两步非原子：崩溃窗口导致重复入账
- **位置**：`payments.py:192-210`（`credit_order`：先 `accounts.topup` 于 `payments.py:195`，后 `_append_event("credited")` 于 `payments.py:200-204`）
- **问题**：入账跨两个文件两步写：钱先落进 `account.jsonl`，订单事件后落进 `payments.jsonl`。两步之间进程崩溃（断电、被杀、磁盘满抛错），钱已到账但订单状态仍停在 `paid`；之后任何人再执行一次 credit，`_require(..., "paid")` 照常放行 → **同一笔付款入账两次**。模块 docstring 声称「靠状态机防双记」，状态机只能防顺序重复调用，防不住这个崩溃窗口。
- **触发场景**：云主机部署日，人工执行 `payments.py credit` 时机器重启/SSH 断开误杀进程；恢复后看到订单还是 paid，自然再 credit 一次，客户余额凭空多出一笔充值（2000 元级）。
- **严重程度**：严重（直接多给客户钱）
- **修复建议**：调换顺序也只是把窗口换个方向，治本二选一：① 入账前先查 accounts 流水是否已有 `ref == payment_id` 的 topup，有则只补写 credited 事件（对账式自愈）；② `credit_order` 入口先做上述检查再决定是否 topup。建议同时在 `accounts.topup` 的调用方层面以 payment_id 做幂等键。

---

## 高

### 3. 用量参数无下限校验：负数可反向给客户「充值」，超额秒数可多收
- **位置**：`rates.py:61-83`（`session_charge_yuan`，`normal_seconds` 在 `rates.py:69`）、`billing.py:87-94`（算价与读余额处均无校验）
- **问题**：`charge_session` 对 `billed_seconds / input_tokens / output_tokens / overage_seconds` 不做任何非负与相互关系校验。`billed_seconds=-3600, tokens=0` 时应收为负数，`balance_before < charge_fen` 恒为假（余额不会小于负数），随后 `append_flow(amount_fen=-charge_fen)` 变成一笔**正数入账**——计费函数反过来给客户加钱。`overage_seconds > billed_seconds` 时 `normal_seconds` 被钳到 0、按超额价计费的秒数超过实际秒数，多收；`overage_seconds` 为负时又会把常规秒数放大到超过 `billed_seconds`。
- **触发场景**：桥侧统计 bug 传负值、联调时 CLI 误传 `--billed-seconds=-3600`（或 import 调用方单位换算出错传了负的 overage），轻则多收客户、重则凭空造钱，且账面流水一切「正常」难以察觉。
- **严重程度**：高
- **修复建议**：在 `charge_session` 入口与 `Rates.session_charge_yuan` 双层校验：四参数必须 ≥ 0、`overage_seconds <= billed_seconds`，违例直接抛 ValueError 不落账。

### 4. 全系统无锁的「查—改—写」：并发下余额链断裂、月费双扣、余额穿负
- **位置**：`accounts.py:123`（`balance_after = get_balance(...) + amount_fen` 后再 append，`accounts.py:110-140`）、`billing.py:94` 读余额 → `billing.py:139` 落账、`accounts.py:173-175` 月费防重检查 → `accounts.py:178` 落账、`payments.py:194-195` 状态检查 → topup
- **问题**：所有余额变更都是「读最后一行余额 → 加减 → 追加新行」，没有任何文件锁或进程级串行化。两个进程同时操作同一客户时，两边读到同一个旧余额、各自算出同一个 `balance_after_fen` 追加下去——其中一笔的金额从余额链上凭空消失，账实不符且无法自检（系统没有链校验，见第 7 条）。同型竞态下：两个场次同时结束各扣一次可把余额扣穿成负数（各自检查时余额都够）；月费防重检查（先查后写）可被并发双跑绕过、双扣 999 元；`credit_order` 的状态检查同样可被并发双跑绕过、双倍入账。
- **触发场景**：这正是我们的目标运行形态——桥在客户下播时自动调计费，同时 Muse 的 24 小时巡检/人工 CLI 在给同客户充值或收月费；或同一客户两路直播（主号+子号）同分钟下播。
- **严重程度**：高（部署形态下不是理论风险，是迟早发生）
- **修复建议**：给每个客户的账本加一把文件锁（如 `clients/<id>/.lock` 上 `fcntl.flock` / Windows 用 `msvcrt.locking`，或统一走一个串行化的本地小服务）；`charge_session`、`credit_order`、`charge_service_fee` 的「检查+落账」必须整体进临界区。

### 5. 退款链路同型缺陷：非原子 + 不查余额，可重复退款或退成负余额
- **位置**：`payments.py:212-230`（`refund_order`：先 `accounts.refund` 于 `payments.py:220`，后写 refunded 事件）、`accounts.py:182-189`（`refund` 只校验金额为正，不查余额）
- **问题**：与第 2 条同构：已入账订单退款时先从 accounts 扣回、后写 refunded 事件，中途崩溃则订单仍是 credited，可再次退款、二次扣回。另有一条独立问题：`refund` 不校验当前余额，客户把充值花完后退一笔已入账订单，余额直接变负数且不触发任何报警（billing 的 low_balance 报警只在场次扣费路径上）。
- **触发场景**：客户充值 2000 元、播掉 1900 元后要求退掉当初那笔订单 → 余额变 -1900 元挂账，无提醒；或退款执行中进程中断后重试 → 双倍扣回，客户余额被多扣一笔订单额。
- **严重程度**：高
- **修复建议**：`refund_order` 先查 accounts 是否已有 `ref == payment_id` 的 refund 流水再决定是否扣回（幂等）；`accounts.refund` 增加余额校验，余额不足时拒绝或落账同时写一条欠款报警，不要静默穿负。

---

## 中高

### 6. 搭建费收取无防重、无余额校验，与月费标准不一致
- **位置**：`accounts.py:159-166`（`charge_setup_fee`）
- **问题**：月服务费有 ref 防重（`accounts.py:173-175`），搭建费却什么都没有：重复执行 `accounts.py setup-fee --client X --tier standard` 即双扣 6999 元；且不查余额，余额不足时静默扣成大额负数。搭建费是代搭建生意的第一笔钱、部署日由人工/脚本执行，最容易发生「脚本超时重试、两人各跑一次」。
- **触发场景**：给客户开通当天，部署脚本跑 setup-fee 超时未回，运维手工再跑一次 → 客户被双扣搭建费，开局即纠纷。
- **严重程度**：中高
- **修复建议**：照月费的样子给搭建费加 `ref=f"setup:{tier}"` 防重检查（同一客户同档位只许一条）；落账前查余额，不足时抛错而不是穿负。

### 7. 账本尾行完整性：只 flush 不 fsync、坏一行全客户瘫痪、余额只信尾行无链校验
- **位置**：`accounts.py:136-138`（写流水只有 `f.flush()`，无 `os.fsync`）、`accounts.py:78-95`（`read_flows` 遇非法 JSON 行直接抛 ValueError）、`accounts.py:97-101`（`get_balance` 取最后一行 `balance_after_fen` 即为余额）
- **问题**：三件事叠在一起：① 落账只 flush 到 OS 缓冲，断电/系统崩溃可能丢行或留半行；② 半行一旦存在，`read_flows` 对**每一行**严格解析并抛错，该客户的查余额、充值、扣费、收月费全部瘫痪，直到人工修文件；③ 余额完全信任最后一行的 `balance_after_fen`，全系统没有任何地方校验「逐行金额累加 == 尾行余额」，人工误改、并发写坏（第 4 条）都无从发现。
- **触发场景**：部署机（Windows 云主机）夜间自动更新重启恰逢一场下播落账，account.jsonl 尾部留下半行；第二天客户开播扣费直接抛错，且没人知道账坏了。
- **严重程度**：中高
- **修复建议**：写入后加 `os.fsync`；`read_flows` 对**最后一行**解析失败时容忍（视为未落账的残行并告警）而非全量抛错；新增一个 `verify_chain(client_id)` 自检函数（逐行重算余额与每行 `balance_after_fen` 比对），挂到巡检里定期跑。

---

## 中

### 8. 零元场次让计费进程崩溃且不留痕
- **位置**：`billing.py:139`（调 `accounts.append_flow`）、`accounts.py:121-122`（`amount_fen == 0` 抛 ValueError）
- **问题**：`append_flow` 明令金额不得为 0，但 `charge_session` 在应收恰为 0 分时仍会走到落账：如秒退场 `billed_seconds=0` 且 token 极少、或纯 token 小场次金额四舍五入到 0 分。结果是计费进程抛 ValueError 异常退出，该场次不落任何记录；桥侧若按「失败即重试」处理，还会反复崩。
- **触发场景**：客户试播 10 秒下播、或网络闪断产生空场次，billed_seconds=0、token 几百个，应收 0 分 → 计费崩溃，巡检还会误报系统故障。
- **严重程度**：中
- **修复建议**：`charge_session` 在 `charge_fen == 0` 时短路返回 `status="free"`（可写一条 0 元场次的独立日志或放宽 append_flow 允许 session_charge 为 0），不要让合法的小场次走异常路径。

---

## 低

### 9. payments 的读取路径未做 client_id 路径校验
- **位置**：`payments.py:100-115`（`read_events` 直接拼路径）；对照 `accounts.py:78-80` 的 `read_flows` 有 `_validate_client_id`
- **问题**：`payments.py status/list --client ../../某目录` 可读到 `clients/` 之外的 `payments.jsonl`。同一套系统里 accounts 的读写都校验、payments 只有写路径（经 `_append_event`）校验、读路径漏了，标准不一致。
- **触发场景**：本地工具、仅本机使用，影响有限；但将来若把 status 查询包进任何对外接口，这就是现成的路径穿越。
- **严重程度**：低
- **修复建议**：`read_events` 开头补 `accounts._validate_client_id(client_id)`，与 accounts 对齐。

### 10. 费率加载不校验值类型：JSON 数字会引入 Decimal(浮点) 尾巴
- **位置**：`rates.py:44-57`（`Decimal(raw[...])` 直接构造）；`rates.json` 文件头注释明确要求金额写字符串防浮点误差，但加载器不强制
- **问题**：若改价时把 `"0.04"` 误写成 `0.04`（JSON 数字），`Decimal(0.04)` 得到 0.040000000000000000832… 的二进制浮点展开值。单场误差极小，但在 `ROUND_HALF_UP` 的恰界金额上可能翻转 1 分，且逐场累积后与 Vidu 官方账单对账（reconcile）会出现解释不清的分差。
- **触发场景**：下次改价（PRICING 四项拍板后）编辑 rates.json 时去掉引号，系统不报错、照常运行，月底对账多出零星分差。
- **严重程度**：低
- **修复建议**：`Rates.__init__` 对每个费率字段断言 `isinstance(raw[k], str)`，或统一 `Decimal(str(raw[k]))` 兜底，并在加载时跑一次自检打印。

### 11. 订单状态折算对未知事件类型直接 KeyError
- **位置**：`payments.py:126`（`EVENT_STATUS[events[-1]["event"]]`）
- **问题**：`get_payment` 假设最后一行事件必在 `EVENT_STATUS` 四种之内。payments.jsonl 若被人工补记一行、或将来版本新增事件类型（如 partial_refunded）而旧代码/巡检脚本读到，`get_payment` 抛 KeyError，`list/status` 整体不可用——恰好在最需要查账的时候查不了。
- **触发场景**：版本升级期新旧脚本混跑，或人工修账时手写事件行拼错 event 值。
- **严重程度**：低
- **修复建议**：未知事件时抛带订单号与事件值的明确 ValueError（或降级返回 status="unknown" 并附原始事件），不要裸 KeyError。

---

## 评审边界说明

- 本报告只覆盖四个计费文件；`ledger.py`、`reconcile.py`、`dashboard.py`、`monthly_export.py` 未在本次范围内，其中「与 Vidu 官方账单的 billed_seconds 对账逻辑」建议下一轮由金鱼（无上下文评审者）专程复核 reconcile.py。
- 已确认没问题的部分（避免误伤）：金额全程整数分 + Decimal + ROUND_HALF_UP 的记账纪律（rates.py）是扎实的；月服务费 ref 防重（accounts.py:173-175）思路正确，只是没推广到场次扣费与搭建费；支付回调入口只留桩且明确要求验签后才入账（payments.py 文末），未接网关前不构成风险。
