#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
场次台账模块（自研中间层 MVP · 步骤 12）

每场直播结束追加一条 JSONL 记录到该客户自己的台账文件：
    clients/<客户ID>/ledger.jsonl
只追加、永不修改已有行（append-only），一行一场，方便事后审计与月结汇总。

固定字段（顺序固定，勿改名——月结导出与对账口径依赖它们）：
    client_id               客户 ID（= clients/ 下目录名）
    session_id              Vidu 会话 live_id（小雅 engine 的 live_id）
    start_time              开播时间，ISO 8601（含时区，如 2026-11-30T20:00:00+08:00）
    end_time                结束时间，ISO 8601
    vidu_billed_seconds     Vidu 会话查询值 billed_seconds（engine.finalize 的 ended 字段）
    vidu_credits            积分消耗（舞台统计面板口径：stats.credits.spent）
    deepseek_input_tokens   DeepSeek 输入 token（llm.py usage["prompt"]）
    deepseek_output_tokens  DeepSeek 输出 token（llm.py usage["completion"]）
    danmaku_count           本场采集到的弹幕条数
    qa_count                本场弹幕答疑条数
附加字段：
    planned_seconds         本场预计时长（秒），用于异常告警；可为 null
    flags                   告警标记列表；billed_seconds 超预计时长 20% 时打 "SECONDS_OVER_PLAN"

用法（命令行）：
    python ledger.py add --client demo-a --session-id live_xxx \
        --start 2026-11-30T20:00:00+08:00 --end 2026-11-30T21:00:00+08:00 \
        --billed-seconds 3590 --credits 3590 \
        --in-tokens 81234 --out-tokens 12345 \
        --danmaku 320 --qa 41 --planned-seconds 3600

也可被桥接侧代码 import：
    from ledger import record_session
    record_session(client_id="demo-a", session_id=..., ...)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import warnings
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CLIENTS_DIR = BASE_DIR / "clients"

# 固定字段顺序（写入 JSON 时按此顺序排列，便于人工肉眼核对）
FIXED_FIELDS = [
    "client_id",
    "session_id",
    "start_time",
    "end_time",
    "vidu_billed_seconds",
    "vidu_credits",
    "deepseek_input_tokens",
    "deepseek_output_tokens",
    "danmaku_count",
    "qa_count",
    "planned_seconds",
    "flags",
]

OVER_PLAN_RATIO = 1.20  # billed_seconds 超过预计时长 20% 即告警
FLAG_SECONDS_OVER_PLAN = "SECONDS_OVER_PLAN"


def ledger_path(client_id: str) -> Path:
    """某客户的台账文件路径：clients/<客户ID>/ledger.jsonl"""
    return CLIENTS_DIR / client_id / "ledger.jsonl"


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        raise ValueError(f"时间必须带时区: {ts!r}")
    return dt


def build_record(
    *,
    client_id: str,
    session_id: str,
    start_time: str,
    end_time: str,
    vidu_billed_seconds: int,
    vidu_credits,
    deepseek_input_tokens: int,
    deepseek_output_tokens: int,
    danmaku_count: int,
    qa_count: int,
    planned_seconds: int | None = None,
) -> dict:
    """组装一条台账记录并做基本校验，返回按固定字段排序的 dict。"""
    if not client_id or "/" in client_id or "\\" in client_id or client_id in (".", ".."):
        raise ValueError(f"非法 client_id: {client_id!r}")
    start = _parse_iso(start_time)
    end = _parse_iso(end_time)
    if end < start:
        raise ValueError("end_time 早于 start_time")

    numeric = {
        "vidu_billed_seconds": vidu_billed_seconds,
        "vidu_credits": vidu_credits,
        "deepseek_input_tokens": deepseek_input_tokens,
        "deepseek_output_tokens": deepseek_output_tokens,
        "danmaku_count": danmaku_count,
        "qa_count": qa_count,
    }
    for name, value in numeric.items():
        if value is None or float(value) < 0:
            raise ValueError(f"{name} 必须是非负数，得到 {value!r}")
    if planned_seconds is not None and planned_seconds <= 0:
        raise ValueError("planned_seconds 必须为正数或不填")

    flags: list[str] = []
    if planned_seconds is not None and vidu_billed_seconds > planned_seconds * OVER_PLAN_RATIO:
        flags.append(FLAG_SECONDS_OVER_PLAN)

    record = {
        "client_id": client_id,
        "session_id": session_id,
        "start_time": start_time,
        "end_time": end_time,
        "vidu_billed_seconds": int(vidu_billed_seconds),
        "vidu_credits": vidu_credits,
        "deepseek_input_tokens": int(deepseek_input_tokens),
        "deepseek_output_tokens": int(deepseek_output_tokens),
        "danmaku_count": int(danmaku_count),
        "qa_count": int(qa_count),
        "planned_seconds": planned_seconds,
        "flags": flags,
    }
    return record


def append_record(record: dict, path: Path | None = None) -> Path:
    """把一条记录以 JSONL 形式只追加到台账文件末尾（写后 fsync），返回文件路径。"""
    target = path or ledger_path(record["client_id"])
    target.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False)
    with target.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())
    return target


def record_session(**kwargs) -> dict:
    """桥接侧便捷入口：组装 + 防重 + 追加，返回写入的记录。

    防重：同一客户台账里已存在相同 session_id 时拒绝重复记账——桥的 finalize
    事件重发（at-least-once）不得让用量/成本口径翻倍，月结与对账都以台账为准。
    """
    record = build_record(**kwargs)
    for existing in read_records(record["client_id"]):
        if existing.get("session_id") == record["session_id"]:
            raise ValueError(
                f"台账已存在 session_id={record['session_id']} 的记录"
                f"（客户 {record['client_id']}），拒绝重复记账")
    append_record(record)
    return record


def read_records(client_id: str, path: Path | None = None) -> list[dict]:
    """读取某客户的全部台账记录（只读）。文件不存在时返回空列表。"""
    target = path or ledger_path(client_id)
    if not target.exists():
        return []
    records = []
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
                records.append(row)
    return records


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="场次台账：追加一条记录（只追加不修改）")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="追加一场记录")
    p_add.add_argument("--client", required=True, help="客户 ID，如 demo-a")
    p_add.add_argument("--session-id", required=True, help="Vidu 会话 live_id")
    p_add.add_argument("--start", required=True, help="开播时间 ISO 8601（含时区）")
    p_add.add_argument("--end", required=True, help="结束时间 ISO 8601（含时区）")
    p_add.add_argument("--billed-seconds", required=True, type=int, help="Vidu billed_seconds（会话查询值）")
    p_add.add_argument("--credits", required=True, type=float, help="积分消耗（舞台统计面板口径）")
    p_add.add_argument("--in-tokens", required=True, type=int, help="DeepSeek 输入 token")
    p_add.add_argument("--out-tokens", required=True, type=int, help="DeepSeek 输出 token")
    p_add.add_argument("--danmaku", required=True, type=int, help="本场弹幕条数")
    p_add.add_argument("--qa", required=True, type=int, help="本场答疑条数")
    p_add.add_argument("--planned-seconds", type=int, default=None, help="本场预计时长（秒），用于超 20% 告警")

    args = parser.parse_args(argv)
    if args.cmd == "add":
        credits = int(args.credits) if float(args.credits).is_integer() else args.credits
        record = record_session(
            client_id=args.client,
            session_id=args.session_id,
            start_time=args.start,
            end_time=args.end,
            vidu_billed_seconds=args.billed_seconds,
            vidu_credits=credits,
            deepseek_input_tokens=args.in_tokens,
            deepseek_output_tokens=args.out_tokens,
            danmaku_count=args.danmaku,
            qa_count=args.qa,
            planned_seconds=args.planned_seconds,
        )
        target = ledger_path(args.client)
        print(f"已追加到 {target}")
        print(json.dumps(record, ensure_ascii=False, indent=2))
        if record["flags"]:
            print(f"⚠️ 告警标记: {record['flags']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
