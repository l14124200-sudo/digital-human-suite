#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
客户付款收款模块（客户收费系统）

把「客户付款」做成可审计的订单流水：clients/<客户ID>/payments.jsonl，只追加事件行，
订单当前状态由事件折算（created→pending、paid→paid、credited→credited、refunded→refunded）。

标准链路：create_order（建充值订单，状态 pending）
        → mark_paid（确认收到款，状态 paid）
        → credit_order（自动入账到 accounts 余额，状态 credited；重复入账会被拒绝）
        → refund_order（退款：状态 refunded；若已入账，同步从 accounts 扣回）

渠道 channel：wechat / alipay / bank / manual。
未接真实支付网关前用 manual 跑通全流程：人工确认收款后 mark_paid + credit_order。
微信支付 / 支付宝的异步回调入口已预留函数签名（见文末 notify handler），
验签与商户配置位置留 TODO，不含任何真实商户密钥、不调真实网关；
切换步骤见 BILLING.md「收款通道」一节。

事件字段（顺序固定）：
    payment_id   订单流水号（本系统生成，全局唯一）
    client_id    客户 ID
    ts           事件时间，ISO 8601（含时区）
    event        created / paid / credited / refunded
    channel      wechat / alipay / bank / manual
    amount_fen   金额（分，整数）
    order_no     外部订单号（微信/支付宝交易号或人工单号；创建时可自动生成）
    note         备注

用法（命令行）：
    python payments.py create --client demo-a --amount-yuan 2000 --channel manual
    python payments.py mark-paid --client demo-a --payment-id PAYxxxx
    python payments.py credit --client demo-a --payment-id PAYxxxx
    python payments.py refund --client demo-a --payment-id PAYxxxx --note 客户取消
    python payments.py list --client demo-a
    python payments.py status --client demo-a --payment-id PAYxxxx

也可被代码 import：
    from payments import create_order, mark_paid, credit_order
"""

from __future__ import annotations

import argparse
import json
import os
import uuid
import warnings
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import accounts
from rates import fen_to_yuan_str, yuan_to_fen

BASE_DIR = Path(__file__).resolve().parent
CLIENTS_DIR = BASE_DIR / "clients"

CHANNELS = {"wechat", "alipay", "bank", "manual"}
EVENT_STATUS = {
    "created": "pending",
    "paid": "paid",
    "credited": "credited",
    "refunded": "refunded",
}


def payments_path(client_id: str) -> Path:
    return CLIENTS_DIR / client_id / "payments.jsonl"


def _append_event(
    *,
    client_id: str,
    payment_id: str,
    event: str,
    channel: str,
    amount_fen: int,
    order_no: str,
    note: str = "",
    ts: str | None = None,
) -> dict:
    accounts._validate_client_id(client_id)
    row = {
        "payment_id": payment_id,
        "client_id": client_id,
        "ts": ts or accounts.now_iso(),
        "event": event,
        "channel": channel,
        "amount_fen": int(amount_fen),
        "order_no": order_no,
        "note": note,
    }
    target = payments_path(client_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return row


def read_events(client_id: str) -> list[dict]:
    accounts._validate_client_id(client_id)
    target = payments_path(client_id)
    if not target.exists():
        return []
    out = []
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
            if isinstance(row, dict):
                out.append(row)
    return out


def get_payment(client_id: str, payment_id: str) -> dict | None:
    """折算某订单当前状态。返回 {payment_id, client_id, status, channel, amount_fen, order_no, events}，不存在返回 None。"""
    events = [e for e in read_events(client_id) if e["payment_id"] == payment_id]
    if not events:
        return None
    first = events[0]
    last_event = events[-1]["event"]
    if last_event not in EVENT_STATUS:
        raise ValueError(
            f"订单 {payment_id} 出现未知事件类型: {last_event!r}"
            f"（payments.jsonl 可能被人工补记或版本不一致，请先核对该客户的订单事件文件）")
    return {
        "payment_id": payment_id,
        "client_id": client_id,
        "status": EVENT_STATUS[last_event],
        "channel": first["channel"],
        "amount_fen": int(first["amount_fen"]),
        "order_no": first["order_no"],
        "events": events,
    }


def list_payments(client_id: str) -> list[dict]:
    ids: list[str] = []
    for e in read_events(client_id):
        if e["payment_id"] not in ids:
            ids.append(e["payment_id"])
    return [get_payment(client_id, pid) for pid in ids]  # type: ignore[return-value]


def _require(client_id: str, payment_id: str, want_status: str) -> dict:
    p = get_payment(client_id, payment_id)
    if p is None:
        raise ValueError(f"订单不存在: {payment_id}（客户 {client_id}）")
    if p["status"] != want_status:
        raise ValueError(
            f"订单 {payment_id} 当前状态为 {p['status']}，本操作要求 {want_status}"
        )
    return p


def create_order(
    client_id: str,
    amount_fen: int,
    *,
    channel: str = "manual",
    order_no: str | None = None,
    note: str = "",
    ts: str | None = None,
) -> dict:
    """创建充值订单（状态 pending）。amount_fen 为整数分。

    唯一性：同一客户下 (channel, order_no) 不得被两张未退款订单占用——
    同一笔真实付款（同一微信交易号/银行流水号）重复建单会造成一笔钱入账两次，
    建单时直接拒绝；原订单已退款后才可再用同一 order_no 建单。
    """
    if channel not in CHANNELS:
        raise ValueError(f"未知渠道: {channel!r}（可选: {sorted(CHANNELS)}）")
    if amount_fen <= 0:
        raise ValueError("订单金额必须为正")
    accounts._validate_client_id(client_id)
    payment_id = "PAY" + uuid.uuid4().hex[:12].upper()
    stamp = ts or accounts.now_iso()
    if not order_no:
        order_no = "ORD" + datetime.fromisoformat(stamp).strftime("%Y%m%d%H%M%S") \
            + uuid.uuid4().hex[:4].upper()
    with accounts.client_lock(client_id):
        for existing in list_payments(client_id):
            if existing["channel"] == channel and existing["order_no"] == order_no \
                    and existing["status"] != "refunded":
                raise ValueError(
                    f"外部订单号重复：客户 {client_id} 已有订单 {existing['payment_id']}"
                    f"（channel={channel}, order_no={order_no}, 状态 {existing['status']}），"
                    f"拒绝重复建单")
        _append_event(
            client_id=client_id, payment_id=payment_id, event="created",
            channel=channel, amount_fen=amount_fen, order_no=order_no,
            note=note, ts=stamp,
        )
    return get_payment(client_id, payment_id)  # type: ignore[return-value]


def mark_paid(client_id: str, payment_id: str, *, note: str = "", ts: str | None = None) -> dict:
    """确认已收到款（pending → paid）。manual 模式下由人工核对到账后调用；
    接网关后由 notify 回调在验签通过后调用。"""
    with accounts.client_lock(client_id):
        p = _require(client_id, payment_id, "pending")
        _append_event(
            client_id=client_id, payment_id=payment_id, event="paid",
            channel=p["channel"], amount_fen=p["amount_fen"],
            order_no=p["order_no"], note=note, ts=ts,
        )
    return get_payment(client_id, payment_id)  # type: ignore[return-value]


def credit_order(client_id: str, payment_id: str, *, note: str = "", ts: str | None = None) -> dict:
    """把已支付订单入账到 accounts 余额（paid → credited）。

    防双记有两层：状态机拒绝顺序重复调用；入账走 accounts.topup 的
    idempotency_key=payment_id——若上次入账在「钱已落账、credited 事件未写」
    时崩溃，订单仍是 paid，重跑本函数时 topup 会命中既有流水不再重复加钱，
    只补写 credited 事件自愈。全程在客户锁内串行。
    """
    with accounts.client_lock(client_id):
        p = _require(client_id, payment_id, "paid")
        flow = accounts.topup(
            client_id, p["amount_fen"],
            ref=payment_id,
            note=note or f"订单入账 channel={p['channel']} order_no={p['order_no']}",
            ts=ts,
            idempotency_key=payment_id,
        )
        _append_event(
            client_id=client_id, payment_id=payment_id, event="credited",
            channel=p["channel"], amount_fen=p["amount_fen"],
            order_no=p["order_no"], note=f"account_flow={flow['flow_id']}", ts=ts,
        )
    out = get_payment(client_id, payment_id)
    out["account_flow_id"] = flow["flow_id"]  # type: ignore[index]
    out["balance_after_fen"] = flow["balance_after_fen"]  # type: ignore[index]
    return out  # type: ignore[return-value]


def refund_order(client_id: str, payment_id: str, *, note: str = "", ts: str | None = None) -> dict:
    """退款（paid/credited → refunded）。已入账的订单同步从 accounts 扣回一笔 refund 流水。

    扣回走 accounts.refund 的 idempotency_key=payment_id：上次退款在
    「钱已扣回、refunded 事件未写」时崩溃，重跑不会二次扣回，只补写事件；
    且 refund 本身校验余额，退款额超过当前余额会被拒绝，绝不退成负数。
    """
    with accounts.client_lock(client_id):
        p = get_payment(client_id, payment_id)
        if p is None:
            raise ValueError(f"订单不存在: {payment_id}（客户 {client_id}）")
        if p["status"] not in ("paid", "credited"):
            raise ValueError(f"订单 {payment_id} 状态为 {p['status']}，不可退款")
        if p["status"] == "credited":
            accounts.refund(client_id, p["amount_fen"], ref=payment_id,
                            note=note or "订单退款扣回", ts=ts,
                            idempotency_key=payment_id)
        _append_event(
            client_id=client_id, payment_id=payment_id, event="refunded",
            channel=p["channel"], amount_fen=p["amount_fen"],
            order_no=p["order_no"], note=note, ts=ts,
        )
    return get_payment(client_id, payment_id)  # type: ignore[return-value]


# =====================================================================
# 支付网关异步回调（预留接口形状 · 尚未接真实网关）
# ---------------------------------------------------------------------
# 商户号申请与切换步骤见 BILLING.md「收款通道」。接入时：
#   1) 商户密钥/API 证书只放服务器本机环境变量或密钥文件，禁止写进代码与仓库；
#   2) 回调先验签，验签不过直接拒绝，绝不入账；
#   3) 验签通过且金额与订单一致后，依次调 mark_paid + credit_order 完成自动入账；
#   4) 回调必须幂等：同一交易号重复通知时，靠状态机（paid/credited 后拒绝重复流转）
#      + 建单时 (channel, order_no) 唯一性校验 + topup 的 payment_id 幂等键三层防双记。
# =====================================================================

def wechat_notify_handler(headers: dict, body: bytes) -> dict:
    """微信支付 APIv3 异步回调入口（预留）。

    TODO: 用微信支付平台证书验签（headers 中的 Wechatpay-Signature 等），
          解密 body 的 resource 密文，取出 out_trade_no / transaction_id / amount，
          与本地订单核对金额后 mark_paid + credit_order，
          返回 {"code": "SUCCESS", "message": "成功"} 应答。
    """
    raise NotImplementedError("微信支付回调未接入：当前用 manual 模式人工确认收款")


def alipay_notify_handler(form: dict) -> str:
    """支付宝异步通知入口（预留）。

    TODO: 用支付宝公钥对 form 参数验签（剔除 sign/sign_type 后按规则拼串），
          核对 out_trade_no / trade_no / total_amount 与本地订单一致后
          mark_paid + credit_order，成功返回纯文本 "success"。
    """
    raise NotImplementedError("支付宝回调未接入：当前用 manual 模式人工确认收款")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="客户付款订单：创建 → 标记已付 → 入账 → （退款）")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_create = sub.add_parser("create", help="创建充值订单（pending）")
    p_create.add_argument("--client", required=True)
    p_create.add_argument("--amount-yuan", required=True, help="金额（元）")
    p_create.add_argument("--channel", default="manual", choices=sorted(CHANNELS))
    p_create.add_argument("--order-no", default=None)
    p_create.add_argument("--note", default="")

    for name, help_text in [
        ("mark-paid", "确认已收款（pending → paid）"),
        ("credit", "入账到余额（paid → credited）"),
        ("refund", "退款（paid/credited → refunded）"),
        ("status", "查订单状态"),
    ]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--client", required=True)
        p.add_argument("--payment-id", required=True)
        if name == "refund":
            p.add_argument("--note", default="")

    p_list = sub.add_parser("list", help="列某客户全部订单")
    p_list.add_argument("--client", required=True)

    args = parser.parse_args(argv)
    if args.cmd == "create":
        p = create_order(args.client, yuan_to_fen(Decimal(args.amount_yuan)),
                         channel=args.channel, order_no=args.order_no, note=args.note)
        print(json.dumps(p, ensure_ascii=False, indent=2, default=str))
    elif args.cmd == "mark-paid":
        print(json.dumps(mark_paid(args.client, args.payment_id),
                         ensure_ascii=False, indent=2, default=str))
    elif args.cmd == "credit":
        p = credit_order(args.client, args.payment_id)
        print(json.dumps(p, ensure_ascii=False, indent=2, default=str))
        print(f"已入账，余额 {p['balance_after_fen']} 分"
              f"（{fen_to_yuan_str(p['balance_after_fen'])} 元）")
    elif args.cmd == "refund":
        print(json.dumps(refund_order(args.client, args.payment_id, note=args.note),
                         ensure_ascii=False, indent=2, default=str))
    elif args.cmd == "status":
        p = get_payment(args.client, args.payment_id)
        if p is None:
            print(f"订单不存在: {args.payment_id}")
            return 1
        print(json.dumps(p, ensure_ascii=False, indent=2, default=str))
    elif args.cmd == "list":
        for p in list_payments(args.client):
            print(f"{p['payment_id']}  {p['status']:<9} {p['channel']:<7} "
                  f"{p['amount_fen']:>10} 分  order_no={p['order_no']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
