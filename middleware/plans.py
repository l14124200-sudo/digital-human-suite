#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
客户包月套餐分配（2026-12-01 包月制）。

套餐定义（月费/含时长）在 rates.json 的 subscription_plans；哪个客户订哪个
套餐记在本文件同目录的 plans.json：{"clients": {"<client_id>": "<plan>"}}。
没有分配记录 = 未订包月：场次不做套餐超额切分，月费走全局月服务费兜底。
"""

from __future__ import annotations

import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PLANS_PATH = BASE_DIR / "plans.json"


def load_assignments(path: Path | None = None) -> dict[str, str]:
    target = path or PLANS_PATH
    if not target.exists():
        return {}
    with target.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    clients = raw.get("clients") or {}
    return {str(k): str(v) for k, v in clients.items()}


def client_plan(client_id: str, path: Path | None = None) -> str | None:
    """客户当前订的套餐名；没订返回 None。"""
    return load_assignments(path).get(client_id)


def set_client_plan(client_id: str, plan: str | None, path: Path | None = None) -> None:
    """给客户分配/取消套餐（plan=None 为取消）。临时文件 + 原子替换落盘。"""
    target = path or PLANS_PATH
    clients = load_assignments(target)
    if plan is None:
        clients.pop(client_id, None)
    else:
        clients[client_id] = plan
    payload = {
        "_comment": "客户包月套餐分配：client_id -> rates.json subscription_plans 的套餐名；删除某行即取消该客户的包月。",
        "clients": dict(sorted(clients.items())),
    }
    tmp = target.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp.replace(target)


if __name__ == "__main__":
    print("当前套餐分配：", load_assignments() or "（无）")
