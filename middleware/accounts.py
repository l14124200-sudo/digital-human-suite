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
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from rates import fen_to_yuan_str, load_rates, yuan_to_fen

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


def read_flows(client_id: str, path: Path | None = None) -> list[dict]:
    """读取某客户全部资金流水（只读）。文件不存在时返回空列表。"""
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
                flows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(f"{target} 第 {lineno} 行不是合法 JSON: {e}") from e
    return flows


def get_balance(client_id: str, path: Path | None = None) -> int:
    """当前余额（分）。由流水折算：取最后一行 balance_after_fen，无流水为 0。"""
    flows = read_flows(client_id, path)
    if not flows:
        return 0
    return int(flows[-1]["balance_after_fen"])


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
    """追加一条资金流水并落账余额，返回写入的流水 dict。amount_fen 带符号（分）。"""
    _validate_client_id(client_id)
    if kind not in ALL_KINDS:
        raise ValueError(f"未知流水类型: {kind!r}")
    if not isinstance(amount_fen, int) or isinstance(amount_fen, bool):
        raise TypeError(f"amount_fen 必须是整数分，得到 {amount_fen!r}（禁止 float 记账）")
    if amount_fen == 0:
        raise ValueError("amount_fen 不能为 0")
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
    target = path or account_path(client_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(flow, ensure_ascii=False) + "\n")
        f.flush()
    return flow


def topup(
    client_id: str,
    amount_fen: int,
    *,
    ref: str = "",
    note: str = "",
    ts: str | None = None,
) -> dict:
    """预存充值入账（正数分）。payments.py 的订单入账最终也走这里（ref=payment_id）。"""
    if amount_fen <= 0:
        raise ValueError("充值金额必须为正")
    return append_flow(
        client_id=client_id, kind=KIND_TOPUP, amount_fen=amount_fen,
        ref=ref, note=note, ts=ts,
    )


def charge_setup_fee(client_id: str, tier: str, *, ts: str | None = None, note: str = "") -> dict:
    """收取一次性搭建费（从余额扣，费率取 rates.json 的 setup_fees_yuan[tier]）。"""
    fee = load_rates().setup_fee_fen(tier)
    return append_flow(
        client_id=client_id, kind=KIND_SETUP_FEE, amount_fen=-fee,
        ref=f"setup:{tier}", note=note or f"一次性搭建费（{tier}）", ts=ts,
    )


def charge_service_fee(client_id: str, month: str, *, ts: str | None = None, note: str = "") -> dict:
    """收取月服务费（从余额扣，费率取 rates.json；month 形如 2026-12，防重复收取靠 ref 核对）。"""
    if len(month) != 7 or month[4] != "-":
        raise ValueError("month 格式应为 YYYY-MM")
    for flow in read_flows(client_id):
        if flow["kind"] == KIND_SERVICE_FEE and flow.get("ref") == f"service:{month}":
            raise ValueError(f"客户 {client_id} 的 {month} 月服务费已收取（ref=service:{month}），拒绝重复扣费")
    fee = load_rates().monthly_service_fee_fen()
    return append_flow(
        client_id=client_id, kind=KIND_SERVICE_FEE, amount_fen=-fee,
        ref=f"service:{month}", note=note or f"{month} 月服务费", ts=ts,
    )


def refund(client_id: str, amount_fen: int, *, ref: str = "", note: str = "", ts: str | None = None) -> dict:
    """退款出账（负数落账）。payments.py 退款已入账订单时调用。"""
    if amount_fen <= 0:
        raise ValueError("退款金额必须为正")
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

    p_svc = sub.add_parser("service-fee", help="收月服务费")
    p_svc.add_argument("--client", required=True)
    p_svc.add_argument("--month", required=True, help="YYYY-MM")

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
        flow = charge_service_fee(args.client, args.month)
        print(f"已收月服务费：{flow['flow_id']}，扣 {abs(flow['amount_fen'])} 分，"
              f"余额 {flow['balance_after_fen']} 分")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
