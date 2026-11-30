#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
计费引擎（客户收费系统）

一场会话结束（桥的下播事件）后调用 charge_session：
按 billed_seconds + 输入/输出 Token 依 rates.json 费率测算应收，
余额足够 → 从 accounts 余额扣费并生成 session_charge 流水；
余额不足 → 不扣费，返回明确的「应停播」信号 stop_broadcast=True 与缺口 shortfall_fen，
         同时往 clients/<客户ID>/alerts.jsonl 追加一条报警记录；
扣费后余额低于低余额阈值（rates.json，默认 200 元）→ 追加 low_balance 提醒记录。

报警文件 alerts.jsonl 同样只追加，字段：
    client_id / ts / kind（insufficient_balance | low_balance）
    / session_id / detail（人类可读说明）/ 关键金额（分）

用法（命令行）：
    python billing.py charge --client demo-a --session-id live_xxx \
        --billed-seconds 3600 --in-tokens 80000 --out-tokens 12000
    退出码：0 = 已扣费；3 = 余额不足（应停播）；其余异常为 1。

也可被代码 import：
    from billing import charge_session
    result = charge_session(client_id="demo-a", session_id=..., billed_seconds=...,
                            input_tokens=..., output_tokens=...)
    if result["stop_broadcast"]: ...  # 通知桥停播
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import accounts
from rates import fen_to_yuan_str, load_rates

BASE_DIR = Path(__file__).resolve().parent
CLIENTS_DIR = BASE_DIR / "clients"

ALERT_INSUFFICIENT = "insufficient_balance"
ALERT_LOW_BALANCE = "low_balance"


def alerts_path(client_id: str) -> Path:
    return CLIENTS_DIR / client_id / "alerts.jsonl"


def append_alert(client_id: str, alert: dict) -> Path:
    target = alerts_path(client_id)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(alert, ensure_ascii=False) + "\n")
        f.flush()
    return target


def read_alerts(client_id: str) -> list[dict]:
    target = alerts_path(client_id)
    if not target.exists():
        return []
    out = []
    with target.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def charge_session(
    *,
    client_id: str,
    session_id: str,
    billed_seconds: int,
    input_tokens: int,
    output_tokens: int,
    overage_seconds: int = 0,
    ts: str | None = None,
) -> dict:
    """对一场会话计费。返回结果 dict（字段见模块说明与下方组装处）。

    - 余额 >= 应收：扣费落账，status="charged"。
    - 余额 < 应收：不扣费，status="insufficient"、stop_broadcast=True、
      shortfall_fen=缺口，并写 insufficient_balance 报警。
    - 扣费成功但余额跌破阈值：写 low_balance 提醒，result["low_balance"]=True。
    """
    rates = load_rates()
    charge_fen = rates.session_charge_fen(
        billed_seconds, input_tokens, output_tokens, overage_seconds
    )
    cost_fen = rates.session_cost_fen(billed_seconds, input_tokens, output_tokens)
    balance_before = accounts.get_balance(client_id)
    stamp = ts or accounts.now_iso()

    result = {
        "client_id": client_id,
        "session_id": session_id,
        "billed_seconds": int(billed_seconds),
        "overage_seconds": int(overage_seconds),
        "input_tokens": int(input_tokens),
        "output_tokens": int(output_tokens),
        "charge_fen": charge_fen,
        "charge_yuan": fen_to_yuan_str(charge_fen),
        "cost_fen": cost_fen,
        "balance_before_fen": balance_before,
        "balance_after_fen": balance_before,
        "status": "",
        "stop_broadcast": False,
        "shortfall_fen": 0,
        "low_balance": False,
        "alert": None,
    }

    if balance_before < charge_fen:
        shortfall = charge_fen - balance_before
        alert = {
            "client_id": client_id,
            "ts": stamp,
            "kind": ALERT_INSUFFICIENT,
            "session_id": session_id,
            "detail": (
                f"余额不足，应停播：本场应收 {charge_fen} 分"
                f"（{fen_to_yuan_str(charge_fen)} 元），余额 {balance_before} 分，"
                f"缺口 {shortfall} 分。请先充值再继续开播。"
            ),
            "charge_fen": charge_fen,
            "balance_fen": balance_before,
            "shortfall_fen": shortfall,
        }
        append_alert(client_id, alert)
        result.update(
            status="insufficient", stop_broadcast=True,
            shortfall_fen=shortfall, alert=alert,
        )
        return result

    flow = accounts.append_flow(
        client_id=client_id,
        kind=accounts.KIND_SESSION_CHARGE,
        amount_fen=-charge_fen,
        ref=f"session:{session_id}",
        note=f"场次用量扣费 billed_seconds={billed_seconds} "
             f"in={input_tokens} out={output_tokens} overage={overage_seconds}",
        ts=stamp,
    )
    balance_after = flow["balance_after_fen"]
    result.update(status="charged", balance_after_fen=balance_after)

    threshold = rates.low_balance_alert_fen()
    if balance_after < threshold:
        alert = {
            "client_id": client_id,
            "ts": stamp,
            "kind": ALERT_LOW_BALANCE,
            "session_id": session_id,
            "detail": (
                f"余额偏低提醒：扣费后余额 {balance_after} 分"
                f"（{fen_to_yuan_str(balance_after)} 元），低于阈值 {threshold} 分，"
                f"请提醒客户充值。"
            ),
            "charge_fen": charge_fen,
            "balance_fen": balance_after,
            "threshold_fen": threshold,
        }
        append_alert(client_id, alert)
        result.update(low_balance=True, alert=alert)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="计费引擎：按一场会话从客户余额扣费")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("charge", help="对一场会话扣费（余额不足退出码 3）")
    p.add_argument("--client", required=True)
    p.add_argument("--session-id", required=True)
    p.add_argument("--billed-seconds", required=True, type=int)
    p.add_argument("--in-tokens", required=True, type=int)
    p.add_argument("--out-tokens", required=True, type=int)
    p.add_argument("--overage-seconds", type=int, default=0,
                   help="超出月封顶的秒数（按超额价计费），默认 0")

    p_alerts = sub.add_parser("alerts", help="查看某客户的报警记录")
    p_alerts.add_argument("--client", required=True)

    args = parser.parse_args(argv)
    if args.cmd == "charge":
        result = charge_session(
            client_id=args.client,
            session_id=args.session_id,
            billed_seconds=args.billed_seconds,
            input_tokens=args.in_tokens,
            output_tokens=args.out_tokens,
            overage_seconds=args.overage_seconds,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result["status"] == "insufficient":
            print(f"⛔ 余额不足，应停播：缺口 {result['shortfall_fen']} 分", file=sys.stderr)
            return 3
        if result["low_balance"]:
            print(f"⚠️ 余额偏低：{result['balance_after_fen']} 分，请提醒客户充值", file=sys.stderr)
        return 0
    if args.cmd == "alerts":
        for a in read_alerts(args.client):
            print(f"{a['ts']}  {a['kind']:<20} session={a.get('session_id')}  {a['detail']}")
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
