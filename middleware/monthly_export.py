#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
月结导出脚本（自研中间层 MVP · 步骤 13）

按「客户 ID + 月份」汇总该客户的 JSONL 场次台账，输出一页 Markdown 对账单：
场次列表、场次总数、总时长、渲染总秒数、总积分、DeepSeek token 总量。
对账单供人工与 Vidu 控制台账单、DeepSeek 用量页交叉核对（验收 A9）。

用法：
    python monthly_export.py --client demo-a --month 2026-11
    python monthly_export.py --client demo-a --month 2026-11 --out bills/demo-a-2026-11.md
    python monthly_export.py --client demo-a --month 2026-11 --fees   # 附收费系统费用汇总

与收费系统的关系：本脚本出「用量明细单」（给客户核对场次与用量）；
金额扣费以 accounts/billing 的流水为准，老板跨客户总览见 dashboard.py。
--fees 时按当前 rates.json 费率测算本月用量费并附当前余额，仅供参考，
实际已扣金额以 accounts.py flows 为准。详见 BILLING.md。

月份口径：按记录 start_time 的本地年月（记录里的时间带时区，按字面年月归属）。
"""

from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from ledger import BASE_DIR, read_records


def _duration_seconds(record: dict) -> int:
    start = datetime.fromisoformat(record["start_time"])
    end = datetime.fromisoformat(record["end_time"])
    return int((end - start).total_seconds())


def _fmt_duration(seconds: int) -> str:
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h} 小时 {m} 分 {s} 秒"
    if m:
        return f"{m} 分 {s} 秒"
    return f"{s} 秒"


def filter_month(records: list[dict], month: str) -> list[dict]:
    """筛出 start_time 属于指定月份（YYYY-MM）的记录，按开播时间排序。"""
    picked = [r for r in records if str(r.get("start_time", "")).startswith(month)]
    picked.sort(key=lambda r: r["start_time"])
    return picked


def summarize(records: list[dict]) -> dict:
    return {
        "sessions": len(records),
        "duration_seconds": sum(_duration_seconds(r) for r in records),
        "billed_seconds": sum(int(r["vidu_billed_seconds"]) for r in records),
        "credits": sum(float(r["vidu_credits"]) for r in records),
        "in_tokens": sum(int(r["deepseek_input_tokens"]) for r in records),
        "out_tokens": sum(int(r["deepseek_output_tokens"]) for r in records),
        "danmaku": sum(int(r["danmaku_count"]) for r in records),
        "qa": sum(int(r["qa_count"]) for r in records),
    }


def _num(x: float):
    return int(x) if float(x).is_integer() else x


def render_markdown(client_id: str, month: str, records: list[dict]) -> str:
    totals = summarize(records)
    lines: list[str] = []
    lines.append(f"# 月结对账单 · 客户 {client_id} · {month}")
    lines.append("")
    lines.append("> 数据来源：本客户台账 `ledger.jsonl`（只追加）。请人工与 Vidu 控制台账单、DeepSeek 用量页交叉核对，误差应 < 2%。")
    lines.append("")
    lines.append("## 场次列表")
    lines.append("")
    if records:
        lines.append("| # | session_id | 开播时间 | 结束时间 | 时长 | 渲染秒数 billed_seconds | 积分 | 输入 token | 输出 token | 弹幕 | 答疑 | 标记 |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for i, r in enumerate(records, 1):
            flags = "、".join(r.get("flags") or []) or "—"
            lines.append(
                f"| {i} | {r['session_id']} | {r['start_time']} | {r['end_time']} "
                f"| {_fmt_duration(_duration_seconds(r))} | {int(r['vidu_billed_seconds'])} "
                f"| {_num(float(r['vidu_credits']))} | {int(r['deepseek_input_tokens'])} "
                f"| {int(r['deepseek_output_tokens'])} | {int(r['danmaku_count'])} "
                f"| {int(r['qa_count'])} | {flags} |"
            )
    else:
        lines.append("（本月无场次记录）")
    lines.append("")
    lines.append("## 汇总")
    lines.append("")
    lines.append(f"- 场次总数：{totals['sessions']} 场")
    lines.append(f"- 总时长（开播→结束）：{totals['duration_seconds']} 秒（{_fmt_duration(totals['duration_seconds'])}）")
    lines.append(f"- 渲染总秒数（Vidu billed_seconds 合计）：{totals['billed_seconds']} 秒")
    lines.append(f"- 积分总消耗（舞台面板口径）：{_num(totals['credits'])}")
    lines.append(f"- DeepSeek 输入 token：{totals['in_tokens']}")
    lines.append(f"- DeepSeek 输出 token：{totals['out_tokens']}")
    lines.append(f"- DeepSeek token 总量：{totals['in_tokens'] + totals['out_tokens']}")
    lines.append(f"- 弹幕总数：{totals['danmaku']} 条；答疑总数：{totals['qa']} 条")
    flagged = [r for r in records if r.get("flags")]
    if flagged:
        lines.append("")
        lines.append("## ⚠️ 异常标记场次（需人工复核）")
        lines.append("")
        for r in flagged:
            lines.append(
                f"- {r['session_id']}（{r['start_time']}）：标记 {'、'.join(r['flags'])}；"
                f"渲染秒数 {int(r['vidu_billed_seconds'])}，预计时长 {r.get('planned_seconds')} 秒"
            )
    lines.append("")
    return "\n".join(lines)


def render_fees_section(client_id: str, records: list[dict]) -> str:
    """按当前费率测算本月用量费（参考值；实际扣费以 accounts 流水为准）。"""
    from rates import fen_to_yuan_str, load_rates

    rates = load_rates()
    total_fen = 0
    lines = ["## 费用汇总（收费系统口径 · 按当前费率测算）", ""]
    for r in records:
        fen = rates.session_charge_fen(
            int(r["vidu_billed_seconds"]),
            int(r["deepseek_input_tokens"]),
            int(r["deepseek_output_tokens"]),
        )
        total_fen += fen
        lines.append(f"- {r['session_id']}：{fen_to_yuan_str(fen)} 元")
    lines.append(f"- **本月用量费测算合计：{fen_to_yuan_str(total_fen)} 元**")
    try:
        import accounts

        bal = accounts.get_balance(client_id)
        lines.append(f"- 当前账户余额：{fen_to_yuan_str(bal)} 元（实际已扣以 accounts 流水为准）")
    except Exception:
        pass
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按客户 + 月份导出 Markdown 月结对账单")
    parser.add_argument("--client", required=True, help="客户 ID，如 demo-a")
    parser.add_argument("--month", required=True, help="月份 YYYY-MM，如 2026-11")
    parser.add_argument("--out", default=None, help="输出文件路径（不填则只打印到终端）")
    parser.add_argument("--fees", action="store_true",
                        help="附收费系统费用汇总（按当前费率测算，参考值）")
    args = parser.parse_args(argv)

    if len(args.month) != 7 or args.month[4] != "-":
        parser.error("--month 格式应为 YYYY-MM")

    records = filter_month(read_records(args.client), args.month)
    md = render_markdown(args.client, args.month, records)
    if args.fees:
        md += "\n" + render_fees_section(args.client, records)
    print(md)
    if args.out:
        out_path = Path(args.out)
        if not out_path.is_absolute():
            out_path = BASE_DIR / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        print(f"已写入 {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
