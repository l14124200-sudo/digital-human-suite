#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
对账模块（客户收费系统）

把 Vidu 官方账单（会话秒数清单）与本地台账 ledger.jsonl 逐场比对，输出差异报告。
官方账单支持两种格式（按文件扩展名识别）：
    JSON：列表 [{"session_id": "...", "billed_seconds": 3600}, ...]
          或 {"sessions": [...]}；字段别名 session_id/live_id、billed_seconds/seconds 均可。
    CSV ：表头含 session_id（或 live_id）与 billed_seconds（或 seconds）两列。

差异分类（以官方为准）：
    ok                秒数一致
    seconds_mismatch  两边都有但秒数不同；delta = 官方 − 本地，
                      delta > 0 为「少扣」（本地记少了），delta < 0 为「多扣」
    missing_local     官方有、本地台账缺失（漏记场次）
    missing_official  本地有、官方账单缺失（需人工核查，可能跨账期或记错 session_id）
金额影响按 rates.json 渲染客户价估算（仅渲染部分，不含 Token）。

用法：
    python reconcile.py --client demo-a --official vidu-bill-2026-11.json
    python reconcile.py --client demo-a --official vidu-bill.csv --month 2026-11 --out reconcile/demo-a.md
退出码：0 = 无差异；4 = 存在差异（便于脚本判断）。
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from ledger import BASE_DIR, read_records
from rates import fen_to_yuan_str, load_rates, yuan_to_fen

_ID_KEYS = ("session_id", "live_id")
_SEC_KEYS = ("billed_seconds", "seconds")


def _pick(row: dict, keys: tuple[str, ...]):
    for k in keys:
        if k in row and row[k] not in (None, ""):
            return row[k]
    return None


def _parse_official_seconds(value, lineno: int) -> int:
    """官方账单秒数严格解析：必须是非负整数。

    带小数（如 3590.9）拒绝并报错定位到行——静默截断会让对账口径失真；
    负数同样拒绝。对账是抓计费错误的最后防线，口径本身必须严谨。
    """
    if isinstance(value, bool):
        raise ValueError(f"官方账单第 {lineno} 行 billed_seconds 非法: {value!r}")
    try:
        as_float = float(value)
    except (TypeError, ValueError) as e:
        raise ValueError(f"官方账单第 {lineno} 行 billed_seconds 不是数字: {value!r}") from e
    if as_float < 0:
        raise ValueError(f"官方账单第 {lineno} 行 billed_seconds 为负数: {value!r}")
    if as_float != int(as_float):
        raise ValueError(
            f"官方账单第 {lineno} 行 billed_seconds 不是整数: {value!r}（拒绝静默截断，请核对官方账单口径）")
    return int(as_float)


def load_official(path: Path) -> dict[str, int]:
    """读官方账单，返回 {session_id: billed_seconds}。同 session 多行时累加。"""
    out: dict[str, int] = {}
    suffix = path.suffix.lower()
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = data["sessions"] if isinstance(data, dict) else data
    elif suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
    else:
        raise ValueError(f"官方账单只支持 .json / .csv，得到 {path.name}")
    for i, row in enumerate(rows, 1):
        sid = _pick(row, _ID_KEYS)
        secs = _pick(row, _SEC_KEYS)
        if sid is None or secs is None:
            raise ValueError(f"官方账单第 {i} 行缺 session_id / billed_seconds: {row!r}")
        out[str(sid)] = out.get(str(sid), 0) + _parse_official_seconds(secs, i)
    return out


def compare(client_id: str, official: dict[str, int], month: str | None = None) -> dict:
    """逐场比对，返回报告 dict（含明细列表与汇总）。"""
    local: dict[str, int] = {}
    for r in read_records(client_id):
        if month and not str(r.get("start_time", "")).startswith(month):
            continue
        sid = str(r["session_id"])
        local[sid] = local.get(sid, 0) + int(r["vidu_billed_seconds"])

    rates = load_rates()
    items: list[dict] = []
    for sid in sorted(set(local) | set(official)):
        lsec = local.get(sid)
        osec = official.get(sid)
        if lsec is None:
            kind, delta = "missing_local", osec
        elif osec is None:
            kind, delta = "missing_official", -lsec
        elif lsec == osec:
            kind, delta = "ok", 0
        else:
            kind, delta = "seconds_mismatch", osec - lsec
        impact_fen = yuan_to_fen(rates.render_charge_per_second * delta) if delta else 0
        items.append({
            "session_id": sid, "kind": kind,
            "local_seconds": lsec, "official_seconds": osec,
            "delta_seconds": delta, "impact_fen": impact_fen,
        })
    diffs = [i for i in items if i["kind"] != "ok"]
    return {
        "client_id": client_id,
        "month": month,
        "items": items,
        "diffs": diffs,
        "summary": {
            "ok": sum(1 for i in items if i["kind"] == "ok"),
            "seconds_mismatch": sum(1 for i in items if i["kind"] == "seconds_mismatch"),
            "missing_local": sum(1 for i in items if i["kind"] == "missing_local"),
            "missing_official": sum(1 for i in items if i["kind"] == "missing_official"),
            "local_total_seconds": sum(local.values()),
            "official_total_seconds": sum(official.values()),
            "net_delta_seconds": sum(official.values()) - sum(local.values()),
            "net_impact_fen": sum(i["impact_fen"] for i in items),
        },
    }


_KIND_LABEL = {
    "seconds_mismatch": "秒数不一致",
    "missing_local": "本地缺失（官方有）",
    "missing_official": "官方缺失（本地有）",
}


def render_markdown(report: dict) -> str:
    s = report["summary"]
    lines = [
        f"# 对账报告 · 客户 {report['client_id']}"
        + (f" · {report['month']}" if report["month"] else ""),
        "",
        "> 口径：以 Vidu 官方账单为准；金额影响按渲染客户价估算（不含 Token）。"
        "delta = 官方 − 本地，正数 = 少扣，负数 = 多扣。",
        "",
        "## 汇总",
        "",
        f"- 一致场次：{s['ok']} 场",
        f"- 差异场次：{len(report['diffs'])} 场"
        f"（秒数不一致 {s['seconds_mismatch']}、本地缺失 {s['missing_local']}、"
        f"官方缺失 {s['missing_official']}）",
        f"- 本地总秒数：{s['local_total_seconds']}；官方总秒数：{s['official_total_seconds']}；"
        f"净差：{s['net_delta_seconds']} 秒",
        f"- 净金额影响：{s['net_impact_fen']} 分（{fen_to_yuan_str(s['net_impact_fen'])} 元）"
        "（正数 = 应向客户补收，负数 = 应退客户）",
        "",
    ]
    if report["diffs"]:
        lines += [
            "## 差异明细",
            "",
            "| session_id | 类型 | 本地秒数 | 官方秒数 | 差（秒） | 金额影响（元） |",
            "|---|---|---|---|---|---|",
        ]
        for i in report["diffs"]:
            lines.append(
                f"| {i['session_id']} | {_KIND_LABEL[i['kind']]} "
                f"| {i['local_seconds'] if i['local_seconds'] is not None else '—'} "
                f"| {i['official_seconds'] if i['official_seconds'] is not None else '—'} "
                f"| {i['delta_seconds']} | {fen_to_yuan_str(i['impact_fen'])} |"
            )
        lines.append("")
    else:
        lines += ["## 差异明细", "", "（无差异，账实相符 ✅）", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="对账：Vidu 官方账单 vs 本地台账逐场比对")
    parser.add_argument("--client", required=True)
    parser.add_argument("--official", required=True, help="官方账单文件（.json / .csv）")
    parser.add_argument("--month", default=None, help="只比对该月台账（YYYY-MM），默认全部")
    parser.add_argument("--out", default=None, help="报告输出路径（不填只打印）")
    args = parser.parse_args(argv)

    official = load_official(Path(args.official))
    report = compare(args.client, official, args.month)
    md = render_markdown(report)
    print(md)
    if args.out:
        out_path = Path(args.out)
        if not out_path.is_absolute():
            out_path = BASE_DIR / out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md, encoding="utf-8")
        print(f"已写入 {out_path}")
    return 4 if report["diffs"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
