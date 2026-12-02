#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
收费系统回归测试（2026-12-01 两轮评审问题的修复验证，沙箱内运行）

覆盖 REVIEW-ELEPHANT.md 第 1–11 条、REVIEW-GOLDFISH.md 第 3 条纠正与 N1–N5：
    场次扣费幂等、订单入账/退款崩溃自愈、入参校验、并发双扣、搭建费防重、
    月费余额不足报警、账本坏行隔离与链自检、零元场次、路径校验、费率类型、
    未知事件、order_no 唯一、台账防重、对账秒数严格解析、topup 幂等键。

用法：python test_regression.py [--keep]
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

# 与 selftest_billing.py 同口径：回归验证的是逻辑，钉住测试费率与生产定价解耦
# （生产 rates.json 2026-12-01 已切包月，金额断言仍按按秒口径验逻辑）。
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

T = "2026-12-01T10:00:00+08:00"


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


def expect_raise(name: str, fn, exc=(ValueError, TypeError)) -> None:
    try:
        fn()
    except exc as e:
        check(name, True, f"{type(e).__name__}: {str(e)[:60]}")
    except Exception as e:  # noqa: BLE001
        check(name, False, f"抛了意料外的异常 {type(e).__name__}: {e}")
    else:
        check(name, False, "未抛错（应被拒绝）")


def main() -> int:
    keep = "--keep" in sys.argv
    sandbox = Path(tempfile.mkdtemp(prefix="billing-regression-"))
    print(f"沙箱目录：{sandbox}")
    for name in MODULES:
        shutil.copy2(SRC / name, sandbox / name)
    (sandbox / "rates.json").write_text(
        json.dumps(TEST_RATES, ensure_ascii=False, indent=2), encoding="utf-8")

    accounts = load_mod(sandbox, "accounts")
    billing = load_mod(sandbox, "billing")
    payments = load_mod(sandbox, "payments")
    ledger = load_mod(sandbox, "ledger")
    reconcile = load_mod(sandbox, "reconcile")
    rates_mod = load_mod(sandbox, "rates")

    def client(cid: str) -> str:
        (sandbox / "clients" / cid).mkdir(parents=True, exist_ok=True)
        return cid

    # ---------- 第 1 条：场次扣费幂等 ----------
    c = client("fix-a")
    accounts.topup(c, 100_000, ref="seed", ts=T)
    r1 = billing.charge_session(client_id=c, session_id="s1", billed_seconds=3600,
                                input_tokens=80000, output_tokens=12000, ts=T)
    r2 = billing.charge_session(client_id=c, session_id="s1", billed_seconds=3600,
                                input_tokens=80000, output_tokens=12000, ts=T)
    flows = [f for f in accounts.read_flows(c)
             if f["kind"] == "session_charge" and f.get("ref") == "session:s1"]
    check("1 场次重复扣费被幂等拦截", r1["status"] == "charged"
          and r2["status"] == "already_charged" and len(flows) == 1
          and accounts.get_balance(c) == 100_000 - 14_451,
          f"r2={r2['status']} flows={len(flows)} bal={accounts.get_balance(c)}")

    # ---------- 第 2 条：订单入账崩溃窗口自愈 ----------
    c = client("fix-b")
    order = payments.create_order(c, 200_000, channel="manual", ts=T)
    payments.mark_paid(c, order["payment_id"], ts=T)
    orig_append = payments._append_event

    def crash_on_credited(**kwargs):
        if kwargs.get("event") == "credited":
            raise RuntimeError("模拟崩溃：credited 事件写入前进程中断")
        return orig_append(**kwargs)

    payments._append_event = crash_on_credited
    try:
        payments.credit_order(c, order["payment_id"], ts=T)
        crashed = False
    except RuntimeError:
        crashed = True
    finally:
        payments._append_event = orig_append
    mid_balance = accounts.get_balance(c)
    mid_status = payments.get_payment(c, order["payment_id"])["status"]
    credited = payments.credit_order(c, order["payment_id"], ts=T)
    topups = [f for f in accounts.read_flows(c)
              if f["kind"] == "topup" and f.get("ref") == order["payment_id"]]
    check("2 入账崩溃后重跑不双倍入账", crashed and mid_balance == 200_000
          and mid_status == "paid" and credited["status"] == "credited"
          and accounts.get_balance(c) == 200_000 and len(topups) == 1,
          f"mid_bal={mid_balance} topups={len(topups)} bal={accounts.get_balance(c)}")

    # ---------- 第 2 条（accounts 层）：topup 幂等键 ----------
    c = client("fix-b2")
    f1 = accounts.topup(c, 5_000, ref="PAYKEY1", idempotency_key="PAYKEY1", ts=T)
    f2 = accounts.topup(c, 5_000, ref="PAYKEY1", idempotency_key="PAYKEY1", ts=T)
    check("2b topup 同幂等键只入账一次", f1["flow_id"] == f2["flow_id"]
          and accounts.get_balance(c) == 5_000)

    # ---------- 第 3 条：入参校验（金鱼纠正口径） ----------
    c = client("fix-c")
    accounts.topup(c, 100_000, ref="seed", ts=T)
    base = dict(client_id=c, session_id="bad", billed_seconds=3600,
                input_tokens=0, output_tokens=0, ts=T)
    expect_raise("3 负 input_tokens 被拒",
                 lambda: billing.charge_session(**{**base, "input_tokens": -10_000_000}))
    expect_raise("3 负 overage 被拒",
                 lambda: billing.charge_session(**{**base, "overage_seconds": -3600}))
    expect_raise("3 overage > billed 被拒",
                 lambda: billing.charge_session(**{**base, "billed_seconds": 100,
                                                   "overage_seconds": 200}))
    expect_raise("3 负 billed_seconds 被拒",
                 lambda: billing.charge_session(**{**base, "billed_seconds": -3600}))
    expect_raise("3 小数 billed_seconds 被拒",
                 lambda: billing.charge_session(**{**base, "billed_seconds": 3600.5}))
    expect_raise("3 rates 层负 token 被拒",
                 lambda: rates_mod.load_rates().session_charge_fen(3600, -1, 0))
    check("3 非法入参一律不落账", accounts.get_balance(c) == 100_000
          and not [f for f in accounts.read_flows(c) if f["kind"] == "session_charge"])

    # ---------- 第 4 条：并发双扣（子进程真并发） ----------
    worker = sandbox / "worker_charge.py"
    worker.write_text(
        "import os, sys, time\n"
        "sandbox, go, client, sid, secs = sys.argv[1:6]\n"
        "sys.path.insert(0, sandbox)\n"
        "deadline = time.time() + 30\n"
        "while not os.path.exists(go):\n"
        "    if time.time() > deadline: sys.exit(2)\n"
        "    time.sleep(0.005)\n"
        "import billing\n"
        "try:\n"
        "    r = billing.charge_session(client_id=client, session_id=sid,\n"
        "                               billed_seconds=int(secs), input_tokens=0,\n"
        "                               output_tokens=0)\n"
        "    print(r['status'])\n"
        "except Exception as e:\n"
        "    print(f'error:{type(e).__name__}:{e}')\n",
        encoding="utf-8")

    def run_pair(cid: str, sid_a: str, sid_b: str) -> list[str]:
        go = sandbox / f"go-{cid}"
        procs = [
            subprocess.Popen([sys.executable, str(worker), str(sandbox), str(go),
                              cid, sid, "1500"], stdout=subprocess.PIPE, text=True)
            for sid in (sid_a, sid_b)
        ]
        go.touch()
        return sorted(p.communicate()[0].strip() for p in procs)

    c = client("fix-d")
    accounts.topup(c, 10_000, ref="seed", ts=T)  # 100 元，只够一场 60 元
    statuses = run_pair(c, "conc-1", "conc-2")
    chain = accounts.verify_chain(c)
    check("4 并发两场只扣一场、不穿负", statuses == ["charged", "insufficient"]
          and accounts.get_balance(c) == 4_000 and chain["ok"],
          f"statuses={statuses} bal={accounts.get_balance(c)} chain={chain['ok']}")

    c = client("fix-d2")
    accounts.topup(c, 10_000, ref="seed", ts=T)
    statuses = run_pair(c, "conc-same", "conc-same")
    flows = [f for f in accounts.read_flows(c) if f["kind"] == "session_charge"]
    check("4 并发同 session 只落一条扣费", statuses == ["already_charged", "charged"]
          and len(flows) == 1 and accounts.get_balance(c) == 4_000,
          f"statuses={statuses} flows={len(flows)} bal={accounts.get_balance(c)}")

    # ---------- 第 5 条：退款崩溃自愈 + 超余额退款被拒 ----------
    c = client("fix-e")
    order = payments.create_order(c, 50_000, channel="manual", ts=T)
    payments.mark_paid(c, order["payment_id"], ts=T)
    payments.credit_order(c, order["payment_id"], ts=T)

    def crash_on_refunded(**kwargs):
        if kwargs.get("event") == "refunded":
            raise RuntimeError("模拟崩溃：refunded 事件写入前进程中断")
        return orig_append(**kwargs)

    payments._append_event = crash_on_refunded
    try:
        payments.refund_order(c, order["payment_id"], ts=T)
        crashed = False
    except RuntimeError:
        crashed = True
    finally:
        payments._append_event = orig_append
    mid_balance = accounts.get_balance(c)
    refunded = payments.refund_order(c, order["payment_id"], ts=T)
    refund_flows = [f for f in accounts.read_flows(c) if f["kind"] == "refund"]
    check("5 退款崩溃后重跑不二次扣回", crashed and mid_balance == 0
          and refunded["status"] == "refunded" and len(refund_flows) == 1
          and accounts.get_balance(c) == 0,
          f"mid_bal={mid_balance} refund_flows={len(refund_flows)}")

    c = client("fix-e2")
    order = payments.create_order(c, 10_000, channel="manual", ts=T)
    payments.mark_paid(c, order["payment_id"], ts=T)
    payments.credit_order(c, order["payment_id"], ts=T)
    billing.charge_session(client_id=c, session_id="spend", billed_seconds=2000,
                           input_tokens=0, output_tokens=0, ts=T)  # 花掉 80 元，余 20 元
    expect_raise("5 退款额超过余额被拒",
                 lambda: payments.refund_order(c, order["payment_id"], ts=T))
    check("5 超额退款被拒后账面不变", accounts.get_balance(c) == 2_000
          and payments.get_payment(c, order["payment_id"])["status"] == "credited")

    # ---------- 第 6 条：搭建费防重 + 余额校验 ----------
    c = client("fix-f")
    accounts.topup(c, 100_000, ref="seed", ts=T)  # 1000 元 < 基础版 3999 元
    expect_raise("6 余额不足收搭建费被拒",
                 lambda: accounts.charge_setup_fee(c, "basic", ts=T))
    accounts.topup(c, 400_000, ref="seed2", ts=T)
    accounts.charge_setup_fee(c, "basic", ts=T)
    expect_raise("6 搭建费重复收取被拒",
                 lambda: accounts.charge_setup_fee(c, "basic", ts=T))
    check("6 搭建费只扣一次", accounts.get_balance(c) == 500_000 - 399_900)

    # ---------- N2：月费余额不足 → 报警 + 抛错 + 不穿负 ----------
    c = client("fix-g")
    accounts.topup(c, 50_000, ref="seed", ts=T)  # 500 元 < 月费 999 元
    expect_raise("N2 月费余额不足被拒",
                 lambda: accounts.charge_service_fee(c, "2026-12", ts=T))
    alerts = billing.read_alerts(c)
    check("N2 月费不足已写报警且未穿负",
          accounts.get_balance(c) == 50_000
          and any(a["kind"] == "insufficient_balance" and a.get("shortfall_fen") == 49_900
                  for a in alerts),
          f"alerts={len(alerts)}")
    accounts.topup(c, 100_000, ref="seed2", ts=T)
    accounts.charge_service_fee(c, "2026-12", ts=T)
    expect_raise("N2 月费重复收取被拒",
                 lambda: accounts.charge_service_fee(c, "2026-12", ts=T))

    # ---------- 第 7 条：坏行隔离 + 链自检 ----------
    c = client("fix-h")
    accounts.topup(c, 30_000, ref="seed", ts=T)
    acct_file = sandbox / "clients" / c / "account.jsonl"
    with acct_file.open("a", encoding="utf-8") as f:
        f.write('{"client_id": "fix-h", "flow_id": "FBAD", "kind": "topup", "amou\n')  # 半行
        f.write("这不是 JSON\n")
    check("7 坏行不瘫痪余额读取", accounts.get_balance(c) == 30_000
          and len(accounts.read_flows(c)) == 1)
    check("7 完好账本链自检通过", accounts.verify_chain(c)["ok"])
    with acct_file.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"client_id": c, "flow_id": "FTAMPER", "ts": T,
                            "kind": "topup", "amount_fen": 100,
                            "balance_after_fen": 999_999, "ref": "", "note": "篡改行"},
                           ensure_ascii=False) + "\n")
    verdict = accounts.verify_chain(c)
    check("7 篡改行被链自检检出", not verdict["ok"] and len(verdict["errors"]) >= 1)

    # ---------- 第 8 条：零元场次 ----------
    c = client("fix-i")
    r = billing.charge_session(client_id=c, session_id="tiny", billed_seconds=0,
                               input_tokens=100, output_tokens=0, ts=T)
    r2 = billing.charge_session(client_id=c, session_id="tiny", billed_seconds=0,
                                input_tokens=100, output_tokens=0, ts=T)
    flows = [f for f in accounts.read_flows(c) if f["kind"] == "session_charge"]
    check("8 零元场次正常记录不崩溃", r["status"] == "free" and r["charge_fen"] == 0
          and len(flows) == 1 and flows[0]["amount_fen"] == 0
          and r2["status"] == "already_charged"
          and accounts.get_balance(c) == 0,
          f"r={r['status']} r2={r2['status']} flows={len(flows)}")

    # ---------- 第 9 条 + N3：路径校验 ----------
    expect_raise("9 payments.read_events 路径穿越被拒",
                 lambda: payments.read_events("../../tmp"))
    expect_raise("N3 billing.read_alerts 路径穿越被拒",
                 lambda: billing.read_alerts("../evil"))
    expect_raise("N3 billing.append_alert 路径穿越被拒",
                 lambda: billing.append_alert("../evil", {"kind": "x"}))

    # ---------- 第 10 条：费率类型严格 ----------
    raw = json.loads((sandbox / "rates.json").read_text(encoding="utf-8"))
    raw_bad = dict(raw)
    raw_bad["render_charge_per_second"] = 0.04  # JSON 数字（float），应被拒绝
    expect_raise("10 费率写成 float 被拒", lambda: rates_mod.Rates(raw_bad))
    check("10 字符串费率正常加载", rates_mod.Rates(raw).render_charge_per_second
          == rates_mod.Decimal("0.04"))

    # ---------- 第 11 条：未知事件类型明确报错 ----------
    c = client("fix-j")
    pay_file = sandbox / "clients" / c / "payments.jsonl"
    pay_file.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {"payment_id": "PAYX1", "client_id": c, "ts": T, "event": "created",
         "channel": "manual", "amount_fen": 1000, "order_no": "O1", "note": ""},
        {"payment_id": "PAYX1", "client_id": c, "ts": T, "event": "partial_refunded",
         "channel": "manual", "amount_fen": 1000, "order_no": "O1", "note": ""},
    ]
    pay_file.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                        encoding="utf-8")
    expect_raise("11 未知事件类型抛 ValueError（非 KeyError）",
                 lambda: payments.get_payment(c, "PAYX1"), exc=(ValueError,))

    # ---------- N1：(channel, order_no) 唯一性 ----------
    c = client("fix-k")
    o1 = payments.create_order(c, 1_000, channel="wechat", order_no="WX-TXN-1", ts=T)
    expect_raise("N1 同渠道同 order_no 重复建单被拒",
                 lambda: payments.create_order(c, 1_000, channel="wechat",
                                               order_no="WX-TXN-1", ts=T))
    o_diff = payments.create_order(c, 1_000, channel="bank", order_no="WX-TXN-1", ts=T)
    check("N1 不同渠道同 order_no 可建单", o_diff["status"] == "pending")
    payments.mark_paid(c, o1["payment_id"], ts=T)
    payments.credit_order(c, o1["payment_id"], ts=T)
    payments.refund_order(c, o1["payment_id"], ts=T)
    o2 = payments.create_order(c, 1_000, channel="wechat", order_no="WX-TXN-1", ts=T)
    check("N1 原单退款后可再用同一 order_no", o2["status"] == "pending"
          and o2["payment_id"] != o1["payment_id"])

    # ---------- N4：台账 session 防重 ----------
    c = client("fix-l")
    kwargs = dict(client_id=c, session_id="led-1",
                  start_time="2026-12-01T10:00:00+08:00",
                  end_time="2026-12-01T11:00:00+08:00",
                  vidu_billed_seconds=3600, vidu_credits=3600,
                  deepseek_input_tokens=100, deepseek_output_tokens=10,
                  danmaku_count=1, qa_count=1)
    ledger.record_session(**kwargs)
    expect_raise("N4 台账同 session 重复记账被拒", lambda: ledger.record_session(**kwargs))
    check("N4 台账只记一条", len(ledger.read_records(c)) == 1)

    # ---------- N5：对账官方秒数严格解析 ----------
    bill = sandbox / "bill-decimal.json"
    bill.write_text(json.dumps([{"session_id": "s1", "billed_seconds": 3590.9}]),
                    encoding="utf-8")
    expect_raise("N5 官方秒数带小数被拒", lambda: reconcile.load_official(bill))
    bill.write_text(json.dumps([{"session_id": "s1", "billed_seconds": -5}]),
                    encoding="utf-8")
    expect_raise("N5 官方秒数为负被拒", lambda: reconcile.load_official(bill))
    bill.write_text(json.dumps([{"session_id": "s1", "billed_seconds": 3600}]),
                    encoding="utf-8")
    check("N5 官方秒数正常值可解析", reconcile.load_official(bill) == {"s1": 3600})

    print(f"\n回归测试结果：通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        print("失败项：")
        for name in FAIL:
            print(f"  - {name}")
    if not keep:
        shutil.rmtree(sandbox, ignore_errors=True)
    else:
        print(f"沙箱已保留：{sandbox}")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
