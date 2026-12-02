#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
包月制专项自测（2026-12-01）：套餐月费、套餐内时长免费、超额自动切分、
无套餐兜底、幂等。沙箱内运行，使用生产 rates.json（包月口径）。

用法：python test_subscription.py [--keep]
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
import tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parent
MODULES = [
    "ledger.py", "rates.py", "rates.json",
    "accounts.py", "billing.py", "payments.py", "plans.py",
]

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    (PASS if cond else FAIL).append(name)
    print(f"{'✅' if cond else '❌'} {name}" + (f" — {detail}" if detail else ""))


def load_mod(sandbox: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, sandbox / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(sandbox))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    return mod


def main() -> int:
    keep = "--keep" in sys.argv
    sandbox = Path(tempfile.mkdtemp(prefix="billing-subtest-"))
    print(f"沙箱目录：{sandbox}")
    for name in MODULES:
        shutil.copy2(SRC / name, sandbox / name)
    for cid in ("sub-std", "sub-lite", "plain"):
        (sandbox / "clients" / cid).mkdir(parents=True)
        (sandbox / "clients" / cid / "config.json").write_text("{}", encoding="utf-8")

    sys.path.insert(0, str(sandbox))
    accounts = load_mod(sandbox, "accounts")
    billing = load_mod(sandbox, "billing")
    payments = load_mod(sandbox, "payments")
    ledger = load_mod(sandbox, "ledger")
    plans = load_mod(sandbox, "plans")
    rates_mod = load_mod(sandbox, "rates")

    T = "2026-12-05T20:00:00+08:00"

    # ---------- 费率层 ----------
    r = rates_mod.load_rates()
    check("套餐 lite 月费 1999 元", r.plan_monthly_fee_fen("lite") == 199_900)
    check("套餐 standard 含 120 小时", r.plan_included_seconds("standard") == 432_000)
    check("渲染常规价已归零（包月全包）", r.session_charge_fen(3600, 80000, 12000) == 0)
    try:
        r.plan_monthly_fee_fen("nope")
        check("未知套餐报错", False)
    except ValueError:
        check("未知套餐报错", True)

    def topup(cid, yuan_fen):
        o = payments.create_order(cid, yuan_fen, channel="manual", ts=T)
        payments.mark_paid(cid, o["payment_id"], ts=T)
        payments.credit_order(cid, o["payment_id"], ts=T)

    def session(cid, sid, day, secs, itok=50000, otok=8000):
        ledger.record_session(
            client_id=cid, session_id=sid,
            start_time=f"2026-12-{day}T20:00:00+08:00",
            end_time=f"2026-12-{day}T21:00:00+08:00",
            vidu_billed_seconds=secs, vidu_credits=0,
            deepseek_input_tokens=itok, deepseek_output_tokens=otok,
            danmaku_count=100, qa_count=10, planned_seconds=None,
        )
        return billing.charge_session(
            client_id=cid, session_id=sid, billed_seconds=secs,
            input_tokens=itok, output_tokens=otok, ts=T)

    # ---------- sub-std：套餐月费 ----------
    plans.set_client_plan("sub-std", "standard")
    topup("sub-std", 500_000)
    fee = accounts.charge_service_fee("sub-std", "2026-12", ts=T)
    check("standard 套餐月费扣 2999 元", fee["amount_fen"] == -299_900,
          f"实际 {fee['amount_fen']} 分")
    check("月费流水注明包月订阅", "包月订阅" in (fee.get("note") or ""))
    try:
        accounts.charge_service_fee("sub-std", "2026-12", ts=T)
        check("同月重复收月费被拒绝", False)
    except ValueError:
        check("同月重复收月费被拒绝", True)

    # ---------- sub-lite：套餐内免费 + 超额切分 ----------
    plans.set_client_plan("sub-lite", "lite")   # 含 216000 秒
    topup("sub-lite", 300_000)
    r1 = session("sub-lite", "lt-s1", "03", 200_000)
    check("套餐内大场免费", r1["status"] == "free" and r1["charge_fen"] == 0)
    r2 = session("sub-lite", "lt-s2", "04", 15_000)
    check("累计 215000 秒仍在套餐内", r2["status"] == "free" and r2["charge_fen"] == 0)
    r3 = session("sub-lite", "lt-s3", "05", 3_600)
    check("超额切分 2600 秒", r3["overage_seconds"] == 2600,
          f"实际 {r3['overage_seconds']}")
    check("超额收费 26.00 元", r3["status"] == "charged" and r3["charge_fen"] == 2600,
          f"实际 {r3['charge_fen']} 分")
    r3b = billing.charge_session(
        client_id="sub-lite", session_id="lt-s3", billed_seconds=3600,
        input_tokens=50000, output_tokens=8000, ts=T)
    check("超额场重扣幂等", r3b["status"] == "already_charged"
          and r3b["charge_fen"] == 2600)

    # ---------- plain：无套餐兜底 ----------
    topup("plain", 200_000)
    fee_p = accounts.charge_service_fee("plain", "2026-12", ts=T)
    check("无套餐月费走全局 999 元", fee_p["amount_fen"] == -99_900)
    rp = session("plain", "pl-s1", "05", 3600)
    check("无套餐场次不做超额切分", rp["overage_seconds"] == 0 and rp["charge_fen"] == 0)

    print(f"\n包月自测结果：通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if not keep:
        shutil.rmtree(sandbox, ignore_errors=True)
    else:
        print(f"沙箱已保留：{sandbox}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
