#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
收费系统全流程自测（模拟数据，沙箱内运行，不污染真实客户目录）

把收费系统全部模块复制到临时目录，在沙箱里用 demo-a / demo-b 造数据跑通：
    充值订单（manual）→ 标记已付 → 自动入账 → 搭建费 → 场次扣费
    → 低余额提醒 → 余额不足停播信号 → 补缴后扣费成功 → 退款扣回
    → 对账（一致一例 / 差异一例）→ 月结导出 --fees → 老板看板
每步用断言核对金额（整数分），全部通过才算成功。结果见 SELFTEST-BILLING.md。

用法：python selftest_billing.py [--keep]   （--keep 保留沙箱目录便于排查）
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SRC = Path(__file__).resolve().parent
MODULES = [
    "ledger.py", "monthly_export.py", "rates.py", "rates.json",
    "accounts.py", "billing.py", "payments.py", "reconcile.py", "dashboard.py",
    "plans.py",
]

# 逻辑自测钉住的测试费率（按秒计费口径）：与生产定价解耦，
# 生产 rates.json 改价（2026-12-01 已切包月）不影响本自测的金额断言。
TEST_RATES = {
    "version": "test-pinned",
    "currency": "CNY",
    "render_charge_per_second": "0.04",
    "render_cost_per_second": "0.021875",
    "render_overage_charge_per_second": "0.05",
    "token_input_charge_per_million": "4",
    "token_output_charge_per_million": "16",
    "token_input_cost_per_million": "2",
    "token_output_cost_per_million": "8",
    "monthly_service_fee_yuan": "999",
    "setup_fees_yuan": {"basic": "3999", "standard": "6999", "flagship": "12999"},
    "low_balance_alert_yuan": "200",
}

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


def run_cli(sandbox: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, *args], cwd=sandbox, capture_output=True, text=True
    )


def main() -> int:
    keep = "--keep" in sys.argv
    sandbox = Path(tempfile.mkdtemp(prefix="billing-selftest-"))
    print(f"沙箱目录：{sandbox}")
    for name in MODULES:
        shutil.copy2(SRC / name, sandbox / name)
    (sandbox / "rates.json").write_text(
        json.dumps(TEST_RATES, ensure_ascii=False, indent=2), encoding="utf-8")
    for cid in ("demo-a", "demo-b"):
        (sandbox / "clients" / cid).mkdir(parents=True)
        (sandbox / "clients" / cid / "config.json").write_text("{}", encoding="utf-8")

    sys.path.insert(0, str(sandbox))
    accounts = load_mod(sandbox, "accounts")
    billing = load_mod(sandbox, "billing")
    payments = load_mod(sandbox, "payments")
    ledger = load_mod(sandbox, "ledger")
    reconcile = load_mod(sandbox, "reconcile")

    T = "2026-11-30T20:00:00+08:00"

    # ---------- demo-a：订单入账 → 搭建费 → 两场扣费 ----------
    order = payments.create_order("demo-a", 500_000, channel="manual", ts=T)
    check("A 订单创建为 pending", order["status"] == "pending", order["payment_id"])
    payments.mark_paid("demo-a", order["payment_id"], ts=T)
    credited = payments.credit_order("demo-a", order["payment_id"], ts=T)
    check("A 订单入账后 credited", credited["status"] == "credited")
    check("A 入账后余额 5000.00 元", accounts.get_balance("demo-a") == 500_000,
          f"实际 {accounts.get_balance('demo-a')} 分")
    try:
        payments.credit_order("demo-a", order["payment_id"], ts=T)
        check("A 重复入账被拒绝", False)
    except ValueError:
        check("A 重复入账被拒绝", True)

    fee = accounts.charge_setup_fee("demo-a", "basic", ts=T)
    check("A 搭建费基础版扣 3999 元", fee["amount_fen"] == -399_900
          and accounts.get_balance("demo-a") == 100_100)

    # 台账与计费使用同一批场次（模拟桥下播后依次记账+扣费）
    def session(cid, sid, start, end, secs, credits, itok, otok, planned=None):
        ledger.record_session(
            client_id=cid, session_id=sid, start_time=start, end_time=end,
            vidu_billed_seconds=secs, vidu_credits=credits,
            deepseek_input_tokens=itok, deepseek_output_tokens=otok,
            danmaku_count=100, qa_count=10, planned_seconds=planned,
        )
        return billing.charge_session(
            client_id=cid, session_id=sid, billed_seconds=secs,
            input_tokens=itok, output_tokens=otok, ts=T,
        )

    r1 = session("demo-a", "live_BILL_A_001", "2026-11-28T20:00:00+08:00",
                 "2026-11-28T21:00:00+08:00", 3600, 3600, 80000, 12000, 3600)
    check("A 第 1 场扣费 144.51 元", r1["status"] == "charged" and r1["charge_fen"] == 14_451,
          f"实际 {r1['charge_fen']} 分")
    check("A 第 1 场后余额 856.49 元", accounts.get_balance("demo-a") == 85_649)

    r2 = session("demo-a", "live_BILL_A_002", "2026-11-29T20:00:00+08:00",
                 "2026-11-29T21:23:20+08:00", 5000, 5000, 95000, 15500, 3600)
    check("A 第 2 场扣费 200.63 元", r2["charge_fen"] == 20_063,
          f"实际 {r2['charge_fen']} 分")
    check("A 第 2 场后余额 655.86 元", accounts.get_balance("demo-a") == 65_586)

    # ---------- demo-a：大场余额不足 → 停播信号 → 补缴 → 扣费成功 ----------
    ledger.record_session(
        client_id="demo-a", session_id="live_BILL_A_003",
        start_time="2026-11-30T19:00:00+08:00", end_time="2026-11-30T20:00:00+08:00",
        vidu_billed_seconds=20000, vidu_credits=20000,
        deepseek_input_tokens=300000, deepseek_output_tokens=50000,
        danmaku_count=900, qa_count=120, planned_seconds=None,
    )
    r3 = billing.charge_session(
        client_id="demo-a", session_id="live_BILL_A_003", billed_seconds=20000,
        input_tokens=300000, output_tokens=50000, ts=T,
    )
    check("A 大场余额不足", r3["status"] == "insufficient")
    check("A 停播信号 stop_broadcast=True", r3["stop_broadcast"] is True)
    check("A 缺口 146.14 元", r3["shortfall_fen"] == 14_614, f"实际 {r3['shortfall_fen']} 分")
    check("A 余额不足时未扣费", accounts.get_balance("demo-a") == 65_586)
    alerts_a = billing.read_alerts("demo-a")
    check("A 已写 insufficient_balance 报警",
          any(a["kind"] == "insufficient_balance" for a in alerts_a))

    order2 = payments.create_order("demo-a", 100_000, channel="wechat", ts=T)
    payments.mark_paid("demo-a", order2["payment_id"], ts=T)
    payments.credit_order("demo-a", order2["payment_id"], ts=T)
    check("A 补缴 1000 元后余额 1655.86 元", accounts.get_balance("demo-a") == 165_586)
    r3b = billing.charge_session(
        client_id="demo-a", session_id="live_BILL_A_003", billed_seconds=20000,
        input_tokens=300000, output_tokens=50000, ts=T,
    )
    check("A 补缴后大场扣费成功 802.00 元",
          r3b["status"] == "charged" and r3b["charge_fen"] == 80_200)
    check("A 最终余额 853.86 元", accounts.get_balance("demo-a") == 85_386,
          f"实际 {accounts.get_balance('demo-a')} 分")

    # ---------- demo-b：低余额提醒 + 退款扣回 ----------
    order_b = payments.create_order("demo-b", 30_000, channel="alipay", ts=T)
    payments.mark_paid("demo-b", order_b["payment_id"], ts=T)
    payments.credit_order("demo-b", order_b["payment_id"], ts=T)
    rb1 = session("demo-b", "live_BILL_B_001", "2026-11-28T19:00:00+08:00",
                  "2026-11-28T19:50:00+08:00", 3000, 3000, 30000, 5000, 3000)
    check("B 第 1 场扣费 120.20 元", rb1["charge_fen"] == 12_020,
          f"实际 {rb1['charge_fen']} 分")
    check("B 扣费后触发低余额提醒", rb1["low_balance"] is True
          and any(a["kind"] == "low_balance" for a in billing.read_alerts("demo-b")))
    check("B 余额 179.80 元", accounts.get_balance("demo-b") == 17_980)
    ledger.record_session(
        client_id="demo-b", session_id="live_BILL_B_002",
        start_time="2026-11-29T19:00:00+08:00", end_time="2026-11-29T19:30:00+08:00",
        vidu_billed_seconds=1800, vidu_credits=1800,
        deepseek_input_tokens=20000, deepseek_output_tokens=3000,
        danmaku_count=80, qa_count=8, planned_seconds=1800,
    )  # 只记账不扣费：专供对账差异场景

    order_b2 = payments.create_order("demo-b", 5_000, channel="manual", ts=T)
    payments.mark_paid("demo-b", order_b2["payment_id"], ts=T)
    payments.credit_order("demo-b", order_b2["payment_id"], ts=T)
    refunded = payments.refund_order("demo-b", order_b2["payment_id"], note="自测退款", ts=T)
    check("B 退款后订单 refunded 且余额扣回",
          refunded["status"] == "refunded" and accounts.get_balance("demo-b") == 17_980,
          f"实际余额 {accounts.get_balance('demo-b')} 分")

    # ---------- 回调预留接口 ----------
    try:
        payments.wechat_notify_handler({}, b"{}")
        check("微信回调为未接入占位", False)
    except NotImplementedError:
        check("微信回调为未接入占位（NotImplementedError）", True)
    try:
        payments.alipay_notify_handler({})
        check("支付宝回调为未接入占位", False)
    except NotImplementedError:
        check("支付宝回调为未接入占位（NotImplementedError）", True)

    # ---------- 对账：demo-a 一致 / demo-b 差异 ----------
    bill_a = sandbox / "vidu-bill-a.json"
    bill_a.write_text(json.dumps([
        {"session_id": "live_BILL_A_001", "billed_seconds": 3600},
        {"session_id": "live_BILL_A_002", "billed_seconds": 5000},
        {"session_id": "live_BILL_A_003", "billed_seconds": 20000},
    ]), encoding="utf-8")
    rep_a = reconcile.compare("demo-a", reconcile.load_official(bill_a), "2026-11")
    check("对账 A：零差异", len(rep_a["diffs"]) == 0 and rep_a["summary"]["ok"] == 3,
          f"差异 {len(rep_a['diffs'])} 场")

    bill_b = sandbox / "vidu-bill-b.csv"
    bill_b.write_text("session_id,billed_seconds\n"
                      "live_BILL_B_001,3050\n"
                      "live_BILL_B_003,900\n", encoding="utf-8")
    rep_b = reconcile.compare("demo-b", reconcile.load_official(bill_b), "2026-11")
    kinds = {i["session_id"]: i["kind"] for i in rep_b["diffs"]}
    check("对账 B：检出 3 处差异", len(rep_b["diffs"]) == 3, f"实际 {kinds}")
    check("对账 B：B_001 秒数不一致（少扣 50 秒）",
          kinds.get("live_BILL_B_001") == "seconds_mismatch"
          and rep_b["diffs"][0]["delta_seconds"] == 50)
    check("对账 B：B_002 官方缺失、B_003 本地缺失",
          kinds.get("live_BILL_B_002") == "missing_official"
          and kinds.get("live_BILL_B_003") == "missing_local")

    # ---------- CLI 冒烟：月结导出 --fees / 老板看板 / billing 退出码 ----------
    p = run_cli(sandbox, "monthly_export.py", "--client", "demo-a",
                "--month", "2026-11", "--fees")
    check("月结导出 --fees 正常", p.returncode == 0 and "费用汇总" in p.stdout
          and "853.86" in p.stdout)
    p = run_cli(sandbox, "dashboard.py", "--month", "2026-11")
    check("老板看板生成", p.returncode == 0 and "老板看板" in p.stdout
          and (sandbox / "dashboard-2026-11.md").exists())
    p = run_cli(sandbox, "billing.py", "charge", "--client", "demo-b",
                "--session-id", "live_BILL_B_002", "--billed-seconds", "1800",
                "--in-tokens", "20000", "--out-tokens", "3000")
    # B 余额 179.80 元，本场应收 72.14 元 → 可扣费，退出码 0；再验一笔超大场退出码 3
    check("billing CLI 正常扣费退出码 0", p.returncode == 0, p.stderr.strip()[:80])
    p = run_cli(sandbox, "billing.py", "charge", "--client", "demo-b",
                "--session-id", "live_BILL_B_999", "--billed-seconds", "999999",
                "--in-tokens", "0", "--out-tokens", "0")
    check("billing CLI 余额不足退出码 3", p.returncode == 3, f"实际 {p.returncode}")

    print(f"\n自测结果：通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if not keep:
        shutil.rmtree(sandbox, ignore_errors=True)
    else:
        print(f"沙箱已保留：{sandbox}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
