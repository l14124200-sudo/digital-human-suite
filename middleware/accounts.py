#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
客户账户模块（客户收费系统）

每个客户一份资金流水：clients/<客户ID>/account.jsonl，只追加、永不改旧行。
余额不单独存文件，永远由流水折算（取最后一行的 balance_after_fen），保证可审计。

金额一律整数「分」（fen），禁止 float 记账；元↔分换算走 rates.yuan_to_fen。

流水字段（顺序固定）：
    client_id          客户 ID（= clients/ 下目录名）
    flow_id            流水号（uuid 短码）
    ts                 发生时间，ISO 8601（含时区）
    kind               topup 充值入账 / setup_fee 搭建费 / service_fee 月服务费
                       / session_charge 场次用量扣费（由 billing.py 写）
                       / refund 退款 / adjustment 人工调整
    amount_fen         带符号金额（分）：入账为正，扣费为负
    balance_after_fen  本行落账后的余额（分）
    ref                关联引用：payment_id / session_id / 订单号 / 备注性引用
    note               人工备注

用法（命令行）：
    python accounts.py balance --client demo-a
    python accounts.py flows --client demo-a
    python accounts.py topup --client demo-a --amount-yuan 2000 --ref PAYxxxx --note 微信收款
    python accounts.py setup-fee --client demo-a --tier basic
    python accounts.py service-fee --client demo-a --month 2026-12

也可被代码 import：
    from accounts import get_balance, topup
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import threading
import uuid
import warnings
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from rates import fen_to_yuan_str, load_rates, yuan_to_fen

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
if fcntl is None:
    try:
        import msvcrt
    except ImportError:
        msvcrt = None
else:
    msvcrt = None

BASE_DIR = Path(__file__).resolve().parent
CLIENTS_DIR = BASE_DIR / "clients"
TZ = timezone(timedelta(hours=8))

KIND_TOPUP = "topup"
KIND_SETUP_FEE = "setup_fee"
KIND_SERVICE_FEE = "service_fee"
KIND_SESSION_CHARGE = "session_charge"
KIND_REFUND = "refund"
KIND_ADJUSTMENT = "adjustment"
ALL_KINDS = {
    KIND_TOPUP,
    KIND_SETUP_FEE,
    KIND_SERVICE_FEE,
    KIND_SESSION_CHARGE,
    KIND_REFUND,
    KIND_ADJUSTMENT,
}


def account_path(client_id: str) -> Path:
    return CLIENTS_DIR / client_id / "account.jsonl"


def _validate_client_id(client_id: str) -> None:
    if not client_id or "/" in client_id or "\\" in client_id or client_id in (".", ".."):
        raise ValueError(f"非法 client_id: {client_id!r}")


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")


# ---------------------------------------------------------------------
# 每客户文件锁：把「检查 + 落账」放进同一临界区，防并发双扣/链断裂。
# POSIX 用 fcntl.flock、Windows 用 msvcrt.locking；同一线程内可重入
# （billing/payments 持锁后调用本模块的落账函数不会自锁死）。
# ---------------------------------------------------------------------
_locks_held: dict[tuple[str, int], int] = {}
_locks_guard = threading.Lock()


def _acquire_file_lock(f) -> None:
    if fcntl is not None:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
    elif msvcrt is not None:
        f.seek(0, os.SEEK_END)
        if f.tell() == 0:
            f.write("0")
            f.flush()
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)


def _release_file_lock(f) -> None:
    if fcntl is not None:
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)
    elif msvcrt is not None:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


@contextlib.contextmanager
def file_lock(lock_path: Path):
    """对 lock_path 加独占文件锁（跨进程有效，同线程可重入）。"""
    key = (os.path.abspath(str(lock_path)), threading.get_ident())
    with _locks_guard:
        if _locks_held.get(key, 0) > 0:
            _locks_held[key] += 1
            nested = True
        else:
            nested = False
    if nested:
        try:
            yield
        finally:
            with _locks_guard:
                _locks_held[key] -= 1
                if _locks_held[key] <= 0:
                    del _locks_held[key]
        return
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    f = open(lock_path, "a+", encoding="utf-8")
    try:
        _acquire_file_lock(f)
        with _locks_guard:
            _locks_held[key] = 1
        try:
            yield
        finally:
            with _locks_guard:
                _locks_held.pop(key, None)
            _release_file_lock(f)
    finally:
        f.close()


@contextlib.contextmanager
def client_lock(client_id: str):
    """某客户的全局串行锁：覆盖 account.jsonl / payments.jsonl / alerts.jsonl 的检查+落账。"""
    _validate_client_id(client_id)
    with file_lock(account_path(client_id).parent / ".lock"):
        yield


def _lock_for_account_file(target: Path):
    """与 account 文件同目录的锁（append_flow 内部用，与 client_lock 是同一把）。"""
    return file_lock(target.parent / ".lock")


def read_flows(client_id: str, path: Path | None = None) -> list[dict]:
    """读取某客户全部资金流水（只读）。文件不存在时返回空列表。

    坏行隔离：解析失败的行（断电/崩溃留下的半行等）跳过并 warnings 告警，
    不让一行坏数据瘫痪该客户的全部资金操作；余额以最后一条完好流水为准。
    """
    _validate_client_id(client_id)
    target = path or account_path(client_id)
    if not target.exists():
        return []
    flows = []
    with target.open("r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as e:
                warnings.warn(f"{target} 第 {lineno} 行不是合法 JSON，已跳过: {e}")
                continue
            if not isinstance(row, dict):
                warnings.warn(f"{target} 第 {lineno} 行不是 JSON 对象，已跳过")
                continue
            flows.append(row)
    return flows


def get_balance(client_id: str, path: Path | None = None) -> int:
    """当前余额（分）。由流水折算：取最后一条带 balance_after_fen 的流水，无流水为 0。"""
    flows = read_flows(client_id, path)
    for flow in reversed(flows):
        if "balance_after_fen" in flow:
            return int(flow["balance_after_fen"])
    return sum(int(f.get("amount_fen", 0)) for f in flows)


def verify_chain(client_id: str, path: Path | None = None) -> dict:
    """账本链自检：逐行重算余额，与每行 balance_after_fen 比对。

    返回 {"ok": bool, "checked": 条数, "errors": [问题描述...]}。
    供巡检定期调用，人工误改/并发写坏可被发现。
    """
    flows = read_flows(client_id, path)
    errors: list[str] = []
    running = 0
    for i, flow in enumerate(flows, 1):
        amount = flow.get("amount_fen")
        if not isinstance(amount, int) or isinstance(amount, bool):
            errors.append(f"第 {i} 行 amount_fen 非整数: {amount!r}")
            continue
        running += amount
        recorded = flow.get("balance_after_fen")
        if recorded != running:
            errors.append(
                f"第 {i} 行（flow_id={flow.get('flow_id')}）balance_after_fen={recorded}，"
                f"逐行重算应为 {running}"
            )
    return {"ok": not errors, "checked": len(flows), "errors": errors}


def append_flow(
    *,
    client_id: str,
    kind: str,
    amount_fen: int,
    ref: str = "",
    note: str = "",
    ts: str | None = None,
    path: Path | None = None,
) -> dict:
    """追加一条资金流水并落账余额，返回写入的流水 dict。amount_fen 带符号（分）。

    全程在客户锁内「读余额 → 算新余额 → 追加」，写后 fsync 落盘；
    仅 session_charge 允许 amount_fen == 0（零元小场次也要留审计记录），其余类型仍禁止 0。
    """
    _validate_client_id(client_id)
    if kind not in ALL_KINDS:
        raise ValueError(f"未知流水类型: {kind!r}")
    if not isinstance(amount_fen, int) or isinstance(amount_fen, bool):
        raise TypeError(f"amount_fen 必须是整数分，得到 {amount_fen!r}（禁止 float 记账）")
    if amount_fen == 0 and kind != KIND_SESSION_CHARGE:
        raise ValueError("amount_fen 不能为 0")
    target = path or account_path(client_id)
    with _lock_for_account_file(target):
        balance_after = get_balance(client_id, path) + amount_fen
        flow = {
            "client_id": client_id,
            "flow_id": "F" + uuid.uuid4().hex[:12],
            "ts": ts or now_iso(),
            "kind": kind,
            "amount_fen": amount_fen,
            "balance_after_fen": balance_after,
            "ref": ref,
            "note": note,
        }
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as f:
            f.write(json.dumps(flow, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
    return flow


def _write_alert(client_id: str, alert: dict) -> None:
    """往 clients/<id>/alerts.jsonl 追加一条报警（文件与字段格式由 billing.py 定义，
    这里供月费余额不足等 accounts 内部场景复用同一报警通道，巡检统一读这个文件）。"""
    _validate_client_id(client_id)
    target = CLIENTS_DIR / client_id / "alerts.jsonl"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(alert, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())


def topup(
    client_id: str,
    amount_fen: int,
    *,
    ref: str = "",
    note: str = "",
    ts: str | None = None,
    idempotency_key: str | None = None,
) -> dict:
    """预存充值入账（正数分）。payments.py 的订单入账最终也走这里（ref=payment_id）。

    传 idempotency_key（= payment_id）时幂等：账本里已有同 key 的 topup 流水
    就直接返回那条、不再重复入账——订单入账在「钱已落账、订单事件未写」时
    崩溃后重跑 credit，靠这条自愈，不会双倍入账。
    """
    if amount_fen <= 0:
        raise ValueError("充值金额必须为正")
    if idempotency_key is None:
        return append_flow(
            client_id=client_id, kind=KIND_TOPUP, amount_fen=amount_fen,
            ref=ref, note=note, ts=ts,
        )
    with client_lock(client_id):
        for flow in read_flows(client_id):
            if flow["kind"] == KIND_TOPUP and flow.get("ref") == idempotency_key:
                return flow
        return append_flow(
            client_id=client_id, kind=KIND_TOPUP, amount_fen=amount_fen,
            ref=ref, note=note, ts=ts,
        )


def charge_setup_fee(client_id: str, tier: str, *, ts: str | None = None, note: str = "") -> dict:
    """收取一次性搭建费（从余额扣，费率取 rates.json 的 setup_fees_yuan[tier]）。

    防重：同一客户同一档位只许一条 setup 流水，重复执行直接拒绝；
    余额校验：余额不足抛错，不静默扣成负数。
    """
    fee = load_rates().setup_fee_fen(tier)
    with client_lock(client_id):
        for flow in read_flows(client_id):
            if flow["kind"] == KIND_SETUP_FEE and flow.get("ref") == f"setup:{tier}":
                raise ValueError(
                    f"客户 {client_id} 的 {tier} 档搭建费已收取（ref=setup:{tier}），拒绝重复扣费")
        balance = get_balance(client_id)
        if balance < fee:
            raise ValueError(
                f"客户 {client_id} 余额 {balance} 分不足以支付搭建费 {fee} 分"
                f"（缺口 {fee - balance} 分），请先充值")
        return append_flow(
            client_id=client_id, kind=KIND_SETUP_FEE, amount_fen=-fee,
            ref=f"setup:{tier}", note=note or f"一次性搭建费（{tier}）", ts=ts,
        )


def charge_service_fee(client_id: str, month: str, *, ts: str | None = None, note: str = "",
                       plan: str | None = None) -> dict:
    """收取月服务费/包月订阅费（从余额扣，费率取 rates.json；month 形如 2026-12，防重复收取靠 ref 核对）。

    2026-12-01 包月制：plan 显式传套餐名则按套餐月费收；没传则查 plans.json
    的客户分配；都没有才走全局月服务费（兜底）。流水 ref 仍是 service:<month>，
    同月重复收取一律拒绝（换套餐请先人工处理旧流水）。
    余额不足时不静默穿负：写一条 insufficient_balance 报警（与场次扣费同通道）后抛错，
    由巡检/人工先催充值再重跑。
    """
    if len(month) != 7 or month[4] != "-":
        raise ValueError("month 格式应为 YYYY-MM")
    rates = load_rates()
    plan_name = plan
    if plan_name is None:
        import plans as _plans
        plan_name = _plans.client_plan(client_id)
    fee = (rates.plan_monthly_fee_fen(plan_name) if plan_name
           else rates.monthly_service_fee_fen())
    with client_lock(client_id):
        for flow in read_flows(client_id):
            if flow["kind"] == KIND_SERVICE_FEE and flow.get("ref") == f"service:{month}":
                raise ValueError(f"客户 {client_id} 的 {month} 月服务费已收取（ref=service:{month}），拒绝重复扣费")
        balance = get_balance(client_id)
        if balance < fee:
            stamp = ts or now_iso()
            _write_alert(client_id, {
                "client_id": client_id,
                "ts": stamp,
                "kind": "insufficient_balance",
                "session_id": None,
                "detail": (
                    f"月服务费余额不足：{month} 月服务费应收 {fee} 分"
                    f"（{fen_to_yuan_str(fee)} 元），余额 {balance} 分，"
                    f"缺口 {fee - balance} 分。请先充值再收取月服务费。"
                ),
                "charge_fen": fee,
                "balance_fen": balance,
                "shortfall_fen": fee - balance,
            })
            raise ValueError(
                f"客户 {client_id} 余额 {balance} 分不足以支付 {month} 月服务费 {fee} 分"
                f"（缺口 {fee - balance} 分），已写报警，请先充值")
        return append_flow(
            client_id=client_id, kind=KIND_SERVICE_FEE, amount_fen=-fee,
            ref=f"service:{month}",
            note=note or (f"{month} 包月订阅（{plan_name}）" if plan_name
                          else f"{month} 月服务费"),
            ts=ts,
        )


def refund(
    client_id: str,
    amount_fen: int,
    *,
    ref: str = "",
    note: str = "",
    ts: str | None = None,
    idempotency_key: str | None = None,
) -> dict:
    """退款出账（负数落账）。payments.py 退款已入账订单时调用。

    余额校验：退款额不得超过当前余额，绝不把余额退成负数；
    传 idempotency_key（= payment_id）时幂等：已有同 key 的 refund 流水直接返回，
    供订单退款在崩溃后重跑时自愈，不会二次扣回。
    """
    if amount_fen <= 0:
        raise ValueError("退款金额必须为正")
    with client_lock(client_id):
        if idempotency_key is not None:
            for flow in read_flows(client_id):
                if flow["kind"] == KIND_REFUND and flow.get("ref") == idempotency_key:
                    return flow
        balance = get_balance(client_id)
        if amount_fen > balance:
            raise ValueError(
                f"退款金额 {amount_fen} 分超过客户 {client_id} 当前余额 {balance} 分，"
                f"拒绝退款（不得把余额退成负数）")
        return append_flow(
            client_id=client_id, kind=KIND_REFUND, amount_fen=-amount_fen,
            ref=ref, note=note, ts=ts,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="客户账户：余额与资金流水（金额单位：分，展示为元）")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_bal = sub.add_parser("balance", help="查余额")
    p_bal.add_argument("--client", required=True)
    p_bal.add_argument("--json", action="store_true", help="以 JSON 输出")

    p_flows = sub.add_parser("flows", help="列全部流水")
    p_flows.add_argument("--client", required=True)
    p_flows.add_argument("--json", action="store_true")

    p_top = sub.add_parser("topup", help="充值入账")
    p_top.add_argument("--client", required=True)
    p_top.add_argument("--amount-yuan", required=True, help="金额（元），如 2000 或 2000.50")
    p_top.add_argument("--ref", default="")
    p_top.add_argument("--note", default="")

    p_setup = sub.add_parser("setup-fee", help="收搭建费（档位取 rates.json）")
    p_setup.add_argument("--client", required=True)
    p_setup.add_argument("--tier", required=True, choices=["basic", "standard", "flagship"])

    p_svc = sub.add_parser("service-fee", help="收月服务费/包月订阅费")
    p_svc.add_argument("--client", required=True)
    p_svc.add_argument("--month", required=True, help="YYYY-MM")
    p_svc.add_argument("--plan", default="", help="包月套餐名（不填则查 plans.json 分配）")

    p_verify = sub.add_parser("verify", help="账本链自检（逐行重算余额比对）")
    p_verify.add_argument("--client", required=True)

    args = parser.parse_args(argv)

    if args.cmd == "balance":
        bal = get_balance(args.client)
        if args.json:
            print(json.dumps({"client_id": args.client, "balance_fen": bal,
                              "balance_yuan": fen_to_yuan_str(bal)}, ensure_ascii=False))
        else:
            print(f"客户 {args.client} 当前余额：{bal} 分（{fen_to_yuan_str(bal)} 元）")
    elif args.cmd == "flows":
        flows = read_flows(args.client)
        if args.json:
            print(json.dumps(flows, ensure_ascii=False, indent=2))
        else:
            for fl in flows:
                print(f"{fl['ts']}  {fl['kind']:<14} {fl['amount_fen']:>10} 分  "
                      f"余额 {fl['balance_after_fen']:>10} 分  ref={fl['ref']}  {fl['note']}")
            print(f"共 {len(flows)} 条，当前余额 {get_balance(args.client)} 分")
    elif args.cmd == "topup":
        flow = topup(args.client, yuan_to_fen(Decimal(args.amount_yuan)),
                     ref=args.ref, note=args.note)
        print(f"已入账：{flow['flow_id']}，余额 {flow['balance_after_fen']} 分"
              f"（{fen_to_yuan_str(flow['balance_after_fen'])} 元）")
    elif args.cmd == "setup-fee":
        flow = charge_setup_fee(args.client, args.tier)
        print(f"已收搭建费：{flow['flow_id']}，扣 {abs(flow['amount_fen'])} 分，"
              f"余额 {flow['balance_after_fen']} 分")
    elif args.cmd == "service-fee":
        flow = charge_service_fee(args.client, args.month, plan=args.plan or None)
        print(f"已收月服务费：{flow['flow_id']}，扣 {abs(flow['amount_fen'])} 分，"
              f"余额 {flow['balance_after_fen']} 分")
    elif args.cmd == "verify":
        result = verify_chain(args.client)
        if result["ok"]:
            print(f"✅ 客户 {args.client} 账本链自检通过：共 {result['checked']} 条流水，余额链一致")
        else:
            print(f"❌ 客户 {args.client} 账本链自检发现 {len(result['errors'])} 处不一致：")
            for err in result["errors"]:
                print(f"  - {err}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
