#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
老板看板（客户收费系统）

命令行运行后生成一份 Markdown 总览（默认写 dashboard-<月份>.md 并打印）：
每个客户一行——当前余额、本月用量（场次/渲染秒数/积分/Token）、本月已扣费用
（用量费+服务费+搭建费）、本月毛利与累计毛利。
毛利口径：收入 = accounts 流水中的收费项（session_charge + service_fee + setup_fee）绝对值；
         成本 = 台账场次按 rates.json 成本费率测算（渲染成本 + Token 成本）；
         充值（topup）是预收款、不是收入，不计入毛利。

用法：
    python dashboard.py                      # 全部客户，本月
    python dashboard.py --month 2026-11
    python dashboard.py --client demo-a --out dashboard.md

与 monthly_export.py 的关系：monthly_export 是「给客户看的逐场用量明细单」，
dashboard 是「老板自己看的跨客户金额总览」，两者数据源相同（台账+账户流水），互补不替代。
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

import accounts
from ledger import BASE_DIR, CLIENTS_DIR, read_records
from monthly_export import filter_month, summarize
from rates import fen_to_yuan_str, load_rates

CHARGE_KINDS = (accounts.KIND_SESSION_CHARGE, accounts.KIND_SERVICE_FEE, accounts.KIND_SETUP_FEE)


def _client_ids(only: str | None) -> list[str]:
    if only:
        return [only]
    if not CLIENTS_DIR.exists():
        return []
    return sorted(
        d.name for d in CLIENTS_DIR.iterdir()
        if d.is_dir() and (d / "config.json").exists()
    )


def _charges_fen(flows: list[dict], month: str | None) -> int:
    """收费项收入（分，正数）：指定月份或累计。"""
    total = 0
    for f in flows:
        if f["kind"] in CHARGE_KINDS and (month is None or str(f["ts"]).startswith(month)):
            total += abs(int(f["amount_fen"]))
    return total


def _cost_fen(records: list[dict], rates) -> int:
    total = 0
    for r in records:
        total += rates.session_cost_fen(
            int(r["vidu_billed_seconds"]),
            int(r["deepseek_input_tokens"]),
            int(r["deepseek_output_tokens"]),
        )
    return total


def collect(client_id: str, month: str) -> dict:
    rates = load_rates()
    records = read_records(client_id)
    month_records = filter_month(records, month)
    usage = summarize(month_records)
    flows = accounts.read_flows(client_id)
    month_revenue = _charges_fen(flows, month)
    month_cost = _cost_fen(month_records, rates)
    total_revenue = _charges_fen(flows, None)
    total_cost = _cost_fen(records, rates)
    return {
        "client_id": client_id,
        "balance_fen": accounts.get_balance(client_id),
        "usage": usage,
        "month_revenue_fen": month_revenue,
        "month_cost_fen": month_cost,
        "month_profit_fen": month_revenue - month_cost,
        "total_revenue_fen": total_revenue,
        "total_cost_fen": total_cost,
        "total_profit_fen": total_revenue - total_cost,
        "topup_fen": sum(int(f["amount_fen"]) for f in flows if f["kind"] == accounts.KIND_TOPUP),
    }


def render_markdown(rows: list[dict], month: str) -> str:
    def y(fen: int) -> str:
        return fen_to_yuan_str(fen)

    lines = [
        f"# 老板看板 · {month}",
        "",
        "> 收入 = 已扣收费项（用量费+月服务费+搭建费）；成本 = 按成本费率测算的渲染+Token；"
        "充值是预收款不算收入。金额单位：元。",
        "",
        "| 客户 | 余额 | 本月场次 | 本月渲染秒数 | 本月积分 | 本月 Token（入/出） | 本月已扣 | 本月成本 | 本月毛利 | 累计毛利 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        u = r["usage"]
        lines.append(
            f"| {r['client_id']} | {y(r['balance_fen'])} | {u['sessions']} "
            f"| {u['billed_seconds']} | {int(u['credits']) if float(u['credits']).is_integer() else u['credits']} "
            f"| {u['in_tokens']} / {u['out_tokens']} "
            f"| {y(r['month_revenue_fen'])} | {y(r['month_cost_fen'])} "
            f"| {y(r['month_profit_fen'])} | {y(r['total_profit_fen'])} |"
        )
    tot = {
        k: sum(r[k] for r in rows)
        for k in ("balance_fen", "month_revenue_fen", "month_cost_fen",
                  "month_profit_fen", "total_profit_fen")
    }
    lines.append(
        f"| **合计** | **{y(tot['balance_fen'])}** | **{sum(r['usage']['sessions'] for r in rows)}** "
        f"| **{sum(r['usage']['billed_seconds'] for r in rows)}** | — | — "
        f"| **{y(tot['month_revenue_fen'])}** | **{y(tot['month_cost_fen'])}** "
        f"| **{y(tot['month_profit_fen'])}** | **{y(tot['total_profit_fen'])}** |"
    )
    lines += ["", "## 各客户备注", ""]
    for r in rows:
        lines.append(
            f"- {r['client_id']}：累计充值 {y(r['topup_fen'])} 元，"
            f"累计已扣 {y(r['total_revenue_fen'])} 元，累计成本 {y(r['total_cost_fen'])} 元，"
            f"当前余额 {y(r['balance_fen'])} 元。"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="老板看板：跨客户金额与用量总览（Markdown）")
    parser.add_argument("--month", default=datetime.now().strftime("%Y-%m"),
                        help="月份 YYYY-MM，默认本月")
    parser.add_argument("--client", default=None, help="只看某个客户，默认全部")
    parser.add_argument("--out", default=None,
                        help="输出路径，默认 dashboard-<月份>.md")
    args = parser.parse_args(argv)

    rows = [collect(cid, args.month) for cid in _client_ids(args.client)]
    md = render_markdown(rows, args.month)
    print(md)
    out_path = Path(args.out) if args.out else BASE_DIR / f"dashboard-{args.month}.md"
    if not out_path.is_absolute():
        out_path = BASE_DIR / out_path
    out_path.write_text(md, encoding="utf-8")
    print(f"已写入 {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
