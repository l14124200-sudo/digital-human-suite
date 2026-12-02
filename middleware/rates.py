#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
费率加载与金额计算（客户收费系统 · 公共基础）

全系统唯一的费率来源是同目录的 rates.json，任何业务模块不得硬编码费率，
改价只改 rates.json。金额计算全程用 Decimal，落账单位为整数「分」，
换算时 ROUND_HALF_UP 到分，禁止用 float 记账。

费率依据：ops/PRICING.md（2026-12-01 包月版）：
    2026-12-01 起渲染改自建（LiveTalking），收费切包月订阅：
    套餐内时长不按秒收费（render_charge=0、Token 客户价=0，全包），
    超出套餐含量的秒数按超额价 0.01 元/秒（36 元/小时）；
    套餐定义在 rates.json 的 subscription_plans，客户分配在 plans.json；
    渲染成本按自建口径 0.001 元/秒（约 3.6 元/小时）记内部成本；
    无套餐客户月费走全局月服务费 999 元（兜底）；搭建费三档不变；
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


def _rate_decimal(value, field: str) -> Decimal:
    """费率字段严格转 Decimal：只接受字符串 / 整数 / Decimal。

    rates.json 注释要求金额写字符串防浮点误差，这里强制执行：
    若误写成 JSON 数字（float），Decimal(0.04) 会带上二进制浮点尾巴
    （0.040000000000000000832…），在恰界金额上可能翻转 1 分——直接拒绝加载。
    """
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise ValueError(f"费率字段 {field} 不得为布尔值: {value!r}")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, str):
        return Decimal(value)
    raise ValueError(
        f"费率字段 {field} 必须是字符串（防浮点误差），得到 {type(value).__name__}: {value!r}"
    )


def validate_session_usage(
    billed_seconds,
    input_tokens,
    output_tokens,
    overage_seconds=0,
) -> None:
    """场次用量入参校验：四参数必须是非负整数，且 overage_seconds <= billed_seconds。

    负 token / 大幅负 overage 会让应收变负、计费反向给客户加钱；
    overage 超过 billed 会按超额价多收。违例直接抛错、绝不落账。
    """
    fields = {
        "billed_seconds": billed_seconds,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "overage_seconds": overage_seconds,
    }
    for name, value in fields.items():
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} 必须是非负整数，得到 {value!r}")
        if value < 0:
            raise ValueError(f"{name} 必须是非负整数，得到 {value}")
    if overage_seconds > billed_seconds:
        raise ValueError(
            f"overage_seconds（{overage_seconds}）不得大于 billed_seconds（{billed_seconds}）"
        )


class Rates:
    """rates.json 解析后的费率集合（金额字段均为 Decimal，单位见属性名）。"""

    def __init__(self, raw: dict):
        self.version = str(raw.get("version", ""))
        self.render_charge_per_second = _rate_decimal(
            raw["render_charge_per_second"], "render_charge_per_second")
        self.render_cost_per_second = _rate_decimal(
            raw["render_cost_per_second"], "render_cost_per_second")
        self.render_overage_charge_per_second = _rate_decimal(
            raw["render_overage_charge_per_second"], "render_overage_charge_per_second")
        self.token_input_charge_per_million = _rate_decimal(
            raw["token_input_charge_per_million"], "token_input_charge_per_million")
        self.token_output_charge_per_million = _rate_decimal(
            raw["token_output_charge_per_million"], "token_output_charge_per_million")
        self.token_input_cost_per_million = _rate_decimal(
            raw["token_input_cost_per_million"], "token_input_cost_per_million")
        self.token_output_cost_per_million = _rate_decimal(
            raw["token_output_cost_per_million"], "token_output_cost_per_million")
        self.monthly_service_fee_yuan = _rate_decimal(
            raw["monthly_service_fee_yuan"], "monthly_service_fee_yuan")
        self.setup_fees_yuan = {
            k: _rate_decimal(v, f"setup_fees_yuan.{k}")
            for k, v in raw.get("setup_fees_yuan", {}).items()
        }
        self.low_balance_alert_yuan = _rate_decimal(
            raw["low_balance_alert_yuan"], "low_balance_alert_yuan")
        # 包月套餐（2026-12-01）：{name: {"monthly_fee_yuan": ..., "included_seconds": int}}
        self.subscription_plans: dict[str, dict] = {}
        for pname, spec in (raw.get("subscription_plans") or {}).items():
            if not isinstance(spec, dict):
                raise ValueError(f"subscription_plans.{pname} 必须是对象")
            secs = spec.get("included_seconds")
            if isinstance(secs, bool) or not isinstance(secs, int) or secs < 0:
                raise ValueError(
                    f"subscription_plans.{pname}.included_seconds 必须是非负整数")
            self.subscription_plans[str(pname)] = {
                "monthly_fee_yuan": _rate_decimal(
                    spec["monthly_fee_yuan"],
                    f"subscription_plans.{pname}.monthly_fee_yuan"),
                "included_seconds": secs,
            }

    # ---------- 单场金额测算（纯计算，不落账） ----------

    def session_charge_yuan(
        self,
        billed_seconds: int,
        input_tokens: int,
        output_tokens: int,
        overage_seconds: int = 0,
    ) -> Decimal:
        """一场会话应收（元，Decimal 未取整）：封顶内秒数按常规价、超额秒数按超额价，另加 Token 费。"""
        validate_session_usage(billed_seconds, input_tokens, output_tokens, overage_seconds)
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
        validate_session_usage(billed_seconds, input_tokens, output_tokens, 0)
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

    # ---------- 包月套餐 ----------

    def plan_names(self) -> list[str]:
        return sorted(self.subscription_plans)

    def _plan(self, plan: str) -> dict:
        if plan not in self.subscription_plans:
            raise ValueError(f"未知包月套餐: {plan!r}（可选: {self.plan_names()}）")
        return self.subscription_plans[plan]

    def plan_monthly_fee_fen(self, plan: str) -> int:
        return yuan_to_fen(self._plan(plan)["monthly_fee_yuan"])

    def plan_included_seconds(self, plan: str) -> int:
        return int(self._plan(plan)["included_seconds"])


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
