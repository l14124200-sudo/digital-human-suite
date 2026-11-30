#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
费率加载与金额计算（客户收费系统 · 公共基础）

全系统唯一的费率来源是同目录的 rates.json，任何业务模块不得硬编码费率，
改价只改 rates.json。金额计算全程用 Decimal，落账单位为整数「分」，
换算时 ROUND_HALF_UP 到分，禁止用 float 记账。

费率依据：ops/PRICING.md（2026-11-30 建议稿）：
    渲染客户价 0.04 元/秒，成本 0.021875 元/秒，超额价 0.05 元/秒；
    Token 客户价 输入 4 / 输出 16 元/百万，成本 输入 2 / 输出 8 元/百万；
    月服务费 999 元；搭建费 基础 3999 / 标准 6999 / 旗舰 12999 元；
    低余额提醒阈值默认 200 元。
"""

from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RATES_PATH = BASE_DIR / "rates.json"

_FEN = Decimal("1")  # 量化到整数分


def yuan_to_fen(yuan: Decimal) -> int:
    """元（Decimal）→ 分（int），四舍五入到整数分。"""
    return int((yuan * 100).quantize(_FEN, rounding=ROUND_HALF_UP))


def fen_to_yuan_str(fen: int) -> str:
    """分（int）→ 元字符串（两位小数），仅供展示，不参与记账。"""
    return str((Decimal(fen) / 100).quantize(Decimal("0.01")))


class Rates:
    """rates.json 解析后的费率集合（金额字段均为 Decimal，单位见属性名）。"""

    def __init__(self, raw: dict):
        self.version = str(raw.get("version", ""))
        self.render_charge_per_second = Decimal(raw["render_charge_per_second"])
        self.render_cost_per_second = Decimal(raw["render_cost_per_second"])
        self.render_overage_charge_per_second = Decimal(
            raw["render_overage_charge_per_second"]
        )
        self.token_input_charge_per_million = Decimal(raw["token_input_charge_per_million"])
        self.token_output_charge_per_million = Decimal(raw["token_output_charge_per_million"])
        self.token_input_cost_per_million = Decimal(raw["token_input_cost_per_million"])
        self.token_output_cost_per_million = Decimal(raw["token_output_cost_per_million"])
        self.monthly_service_fee_yuan = Decimal(raw["monthly_service_fee_yuan"])
        self.setup_fees_yuan = {
            k: Decimal(v) for k, v in raw.get("setup_fees_yuan", {}).items()
        }
        self.low_balance_alert_yuan = Decimal(raw["low_balance_alert_yuan"])

    # ---------- 单场金额测算（纯计算，不落账） ----------

    def session_charge_yuan(
        self,
        billed_seconds: int,
        input_tokens: int,
        output_tokens: int,
        overage_seconds: int = 0,
    ) -> Decimal:
        """一场会话应收（元，Decimal 未取整）：封顶内秒数按常规价、超额秒数按超额价，另加 Token 费。"""
        normal_seconds = max(int(billed_seconds) - int(overage_seconds), 0)
        render = (
            Decimal(normal_seconds) * self.render_charge_per_second
            + Decimal(int(overage_seconds)) * self.render_overage_charge_per_second
        )
        token = (
            Decimal(int(input_tokens)) * self.token_input_charge_per_million
            + Decimal(int(output_tokens)) * self.token_output_charge_per_million
        ) / Decimal(1_000_000)
        return render + token

    def session_cost_yuan(
        self, billed_seconds: int, input_tokens: int, output_tokens: int
    ) -> Decimal:
        """一场会话成本（元，Decimal 未取整）：渲染成本 + Token 成本（成本无超额价）。"""
        render = Decimal(int(billed_seconds)) * self.render_cost_per_second
        token = (
            Decimal(int(input_tokens)) * self.token_input_cost_per_million
            + Decimal(int(output_tokens)) * self.token_output_cost_per_million
        ) / Decimal(1_000_000)
        return render + token

    def session_charge_fen(self, *args, **kwargs) -> int:
        return yuan_to_fen(self.session_charge_yuan(*args, **kwargs))

    def session_cost_fen(self, *args, **kwargs) -> int:
        return yuan_to_fen(self.session_cost_yuan(*args, **kwargs))

    # ---------- 固定费用 ----------

    def monthly_service_fee_fen(self) -> int:
        return yuan_to_fen(self.monthly_service_fee_yuan)

    def setup_fee_fen(self, tier: str) -> int:
        if tier not in self.setup_fees_yuan:
            raise ValueError(f"未知搭建费档位: {tier!r}（可选: {sorted(self.setup_fees_yuan)}）")
        return yuan_to_fen(self.setup_fees_yuan[tier])

    def low_balance_alert_fen(self) -> int:
        return yuan_to_fen(self.low_balance_alert_yuan)


def load_rates(path: Path | None = None) -> Rates:
    """从 rates.json 加载费率（默认同目录 rates.json）。"""
    target = path or RATES_PATH
    with target.open("r", encoding="utf-8") as f:
        return Rates(json.load(f))


if __name__ == "__main__":
    r = load_rates()
    print(f"费率版本 {r.version}：渲染客户价 {r.render_charge_per_second} 元/秒，"
          f"低余额阈值 {r.low_balance_alert_yuan} 元，月服务费 {r.monthly_service_fee_yuan} 元")
    demo = r.session_charge_fen(3600, 80000, 12000)
    print(f"示例：一场 3600 秒 + 输入 80000 / 输出 12000 token → 应收 {demo} 分（{fen_to_yuan_str(demo)} 元），"
          f"成本 {r.session_cost_fen(3600, 80000, 12000)} 分")
