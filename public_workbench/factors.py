"""Daily cross-sectional diagnostics using the verified factor engine."""
from __future__ import annotations

import pandas as pd
from portfolio_app.factor_compute import BASIC_FACTOR_SPECS, compute_basic_factors
from portfolio_app.factor_contracts import LabelSpec
from portfolio_app.factor_labels import build_forward_labels
from portfolio_app.factor_analysis import compute_ic_series
from portfolio_app.factor_group_analysis import build_quantile_groups
from .data import project_market_frame

FACTORS = {spec.factor_id.removeprefix("basic."): spec.name for spec in BASIC_FACTOR_SPECS}


def factor_observations(frame: pd.DataFrame, factor: str, horizon: int = 5) -> pd.DataFrame:
    if factor not in FACTORS or type(horizon) is not int or horizon not in {1, 5, 20}:
        raise ValueError("unknown public factor or horizon")
    data = project_market_frame(frame)
    computed = compute_basic_factors(data, factor_ids={"basic." + factor})
    spec = LabelSpec("forward-demo", "1.0.0", "forward_return", horizon,
                     "observation_close", "close_to_close", "preserve_missing", horizon > 1,
                     "future_session_close")
    labels = build_forward_labels(data, spec).data
    output = computed[["symbol", "trade_date", factor]].rename(columns={factor: "factor"})
    return output.merge(labels[["symbol", "trade_date", "forward_label"]],
                        on=["symbol", "trade_date"], how="left", validate="one_to_one")


def run_factor_demo(frame: pd.DataFrame, factor: str = "return_20d", *, horizon: int = 5) -> dict[str, object]:
    data = project_market_frame(frame)
    observations = factor_observations(data, factor, horizon)
    daily = compute_ic_series(observations, method="spearman", min_observations=3).data
    mean_ic = daily["ic"].mean()
    groups = build_quantile_groups(observations, quantiles=2, min_assets_per_group=1).data
    valid = groups.dropna(subset=["factor_quantile", "forward_label"])
    daily_group = valid.groupby(["trade_date", "factor_quantile"], as_index=False)["forward_label"].mean()
    summary = daily_group.groupby("factor_quantile", as_index=False)["forward_label"].mean()
    summary = summary.rename(columns={"factor_quantile": "quantile", "forward_label": "mean_forward_return"})
    if data["symbol"].nunique() < 3:
        summary = summary.iloc[:0]
    return {"mode": data.attrs["public_mode"], "factor": factor, "rows": len(observations),
            "ic": None if pd.isna(mean_ic) else float(mean_ic), "groups": summary.to_dict("records"),
            "ic_series": daily.to_dict("records"),
            "limitations": [f"未来 {horizon} 个交易日收盘收益；按交易日计算横截面 Rank IC，至少 3 个有效标的。",
                            "演示样本小；合成数据不证明预测能力。单标的不计算横截面 IC 或分组。",
                            "预热和不完整尾部保留缺失；多日标签重叠，分组均值不代表可交易净值或显著性。"]}
